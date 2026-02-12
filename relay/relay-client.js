require('dotenv').config();
const { Client } = require('discord.js-selfbot-v13');
const axios = require('axios');
const FormData = require('form-data');
const mysql = require('mysql2/promise');
const express = require('express');

// Get relay instance ID from environment
const RELAY_INSTANCE_ID = process.env.RELAY_INSTANCE_ID;
const API_BASE_URL = process.env.API_BASE_URL || 'http://172.17.0.1:8000';
const API_TOKEN = process.env.API_TOKEN;

const STATS_FLUSH_INTERVAL_MS = 60 * 1000;
let pendingMessageCount = 0;
let statsFlushTimer = null;

// Database connection
let dbPool;

async function initDatabase() {
    dbPool = mysql.createPool({
        host: process.env.DB_HOST || '172.17.0.1',
        port: process.env.DB_PORT || 3306,
        user: process.env.DB_USER || 'anime_user',
        password: process.env.DB_PASSWORD || 'anime_password_change_me',
        database: process.env.DB_NAME || 'anime_db',
        waitForConnections: true,
        connectionLimit: 10,
        queueLimit: 0
    });
    
    console.log('Database pool initialized');
}

// Fetch config from API
async function fetchConfig() {
    try {
        const response = await axios.get(
            `${API_BASE_URL}/relay/api/instances/${RELAY_INSTANCE_ID}/config/`,
            {
                headers: {
                    'Content-Type': 'application/json'
                }
            }
        );
        return response.data;
    } catch (error) {
        console.error('Failed to fetch config from API:', error.message);
        throw error;
    }
}

// Update relay stats via API
async function updateStats(data) {
    try {
        await axios.patch(
            `${API_BASE_URL}/relay/api/instances/${RELAY_INSTANCE_ID}/stats/`,
            data,
            {
                headers: {
                    'Content-Type': 'application/json'
                }
            }
        );
    } catch (error) {
        console.error('Failed to update stats:', error.message);
    }
}

async function flushMessageStats() {
    if (pendingMessageCount <= 0) return;
    const count = pendingMessageCount;
    pendingMessageCount = 0;
    await updateStats({ increment_messages: count });
}

function queueMessageStatIncrement() {
    pendingMessageCount += 1;
}

// Log to API
async function logToAPI(level, message, context = {}) {
    try {
        await axios.post(
            `${API_BASE_URL}/relay/api/instances/${RELAY_INSTANCE_ID}/logs/`,
            { level, message, ...context },
            {
                headers: {
                    'Content-Type': 'application/json'
                }
            }
        );
    } catch (error) {
        console.error('Failed to log to API:', error.message);
    }
}

// Sync mapping metadata when channels/guilds change
async function syncMappingMetadata(channel) {
    try {
        if (!channel || !channel.guild) return;

        await axios.patch(
            `${API_BASE_URL}/relay/api/instances/${RELAY_INSTANCE_ID}/mappings/sync/`,
            {
                channel_id: channel.id,
                channel_name: channel.name || '',
                guild_id: channel.guild.id,
                guild_name: channel.guild.name || ''
            },
            {
                headers: {
                    'Content-Type': 'application/json'
                }
            }
        );
    } catch (error) {
        console.error('Failed to sync mapping metadata:', error.message);
    }
}

// Check if guild is being relayed
function isRelayedGuild(guildId, channelWebhookMap, client) {
    return Object.keys(channelWebhookMap).some(channelId => {
        const channel = client.channels.cache.get(channelId);
        return channel && channel.guild.id === guildId;
    });
}

// Save message to MariaDB
async function saveMessageToDB(message, relayInstanceId) {
    if (!message.guild) return;

    const guildName = message.guild.name;
    const channelName = message.channel.name;
    const authorDisplayName = message.member ? message.member.displayName : message.author.username;

    const sql = `
        INSERT INTO relay_messages 
        (relay_instance_id, message_id, channel_id, channel_name, guild_id, guild_name, 
         author_id, author_display_name, content, created_at, updated_at, relayed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, FROM_UNIXTIME(?/1000), FROM_UNIXTIME(?/1000), NOW())
        ON DUPLICATE KEY UPDATE
            content = VALUES(content),
            updated_at = VALUES(updated_at),
            author_display_name = VALUES(author_display_name)
    `;

    const params = [
        relayInstanceId,
        message.id,
        message.channel.id,
        channelName,
        message.guild.id,
        guildName,
        message.author.id,
        authorDisplayName,
        message.content || '',
        message.createdTimestamp,
        message.editedTimestamp || message.createdTimestamp,
    ];

    try {
        await dbPool.execute(sql, params);
        console.log(`Message ${message.id} saved to MariaDB`);
        
        // Update channel mapping stats
        await dbPool.execute(
            `UPDATE relay_channelmapping 
             SET messages_sent = messages_sent + 1, last_message_at = NOW()
             WHERE relay_instance_id = ? AND channel_id = ?`,
            [relayInstanceId, message.channel.id]
        );
    } catch (error) {
        console.error('Error saving message to MariaDB:', {
            message: error.message,
            code: error.code,
            errno: error.errno,
            sqlState: error.sqlState,
            sqlMessage: error.sqlMessage
        });
        await logToAPI('error', 'Failed to save message to database', { 
            error: error.message,
            code: error.code,
            errno: error.errno,
            sqlState: error.sqlState,
            sqlMessage: error.sqlMessage,
            message_id: message.id
        });
    }
}

// Save channel members to MariaDB
async function saveChannelMembersToDB(members, channelId, channelName, guildId, guildName, relayInstanceId) {
    for (const member of members.values()) {
        const roleNames = member.roles.cache
            .filter(role => role.name !== '@everyone')
            .map(role => role.name)
            .join(', ');

        const status = member.presence ? member.presence.status : 'offline';
        const platforms = member.presence?.clientStatus
            ? Object.entries(member.presence.clientStatus)
                  .map(([platform, platformStatus]) => `${platform} (${platformStatus})`)
                  .join(', ')
            : 'No platforms';

        const sql = `
            INSERT INTO relay_channelmember
            (relay_instance_id, channel_id, channel_name, guild_id, guild_name,
             user_id, display_name, roles, status, platforms, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NOW())
            ON DUPLICATE KEY UPDATE
                display_name = VALUES(display_name),
                roles = VALUES(roles),
                status = VALUES(status),
                platforms = VALUES(platforms),
                last_updated = NOW()
        `;

        const params = [
            relayInstanceId,
            channelId,
            channelName,
            guildId,
            guildName,
            member.user.id,
            member.displayName,
            roleNames || 'None',
            status,
            platforms
        ];

        try {
            await dbPool.execute(sql, params);
        } catch (error) {
            console.error(`Error saving member ${member.user.id}:`, error.message);
        }
    }
}

// Sanitize messages
function sanitizeMessage(content) {
    if (!content) return content;

    // Insert zero-width spaces into URLs to break hyperlinks
    content = content.replace(/(https?:\/\/[^\s]+)/g, (url) => {
        return url.split('').join('\u200B');
    });

    // Prevent @everyone and @here mentions
    content = content.replace(/@(everyone|here)/g, '@\u200B$1');

    return content;
}

// Resolve mentions
const resolveMentions = (message) => {
    const userMentionRegex = /<@!?(\d+)>/g;
    let content = message.content.replace(userMentionRegex, (match, userId) => {
        const user = message.guild.members.cache.get(userId);
        return user ? `@${user.displayName || user.user.username}` : match;
    });

    const roleMentionRegex = /<@&(\d+)>/g;
    content = content.replace(roleMentionRegex, (match, roleId) => {
        const role = message.guild.roles.cache.get(roleId);
        return role ? `@${role.name}` : match;
    });

    return content;
};

// Sanitize embeds
function sanitizeEmbeds(embeds) {
    return embeds.map(embed => ({
        title: embed.title,
        description: sanitizeMessage(embed.description),
        fields: embed.fields ? embed.fields.map(field => ({
            name: sanitizeMessage(field.name),
            value: sanitizeMessage(field.value),
            inline: field.inline
        })) : null,
        image: null,
        thumbnail: null,
        footer: embed.footer ? { text: sanitizeMessage(embed.footer.text) } : null,
        timestamp: embed.timestamp || null
    }));
}

// Send to webhook
const sendToWebhook = async (message, channelWebhookMap, messageMappings, isUpdate = false) => {
    const channelId = message.channel.id;
    const webhookUrl = channelWebhookMap[channelId];

    if (!webhookUrl) {
        return;
    }

    const displayName = message.member ? message.member.displayName : message.author.username;
    const sanitizedContent = sanitizeMessage(resolveMentions(message));

    const messageData = {
        username: displayName + " #" + message.channel.name,
        content: sanitizedContent,
        avatar_url: message.author.displayAvatarURL(),
        embeds: sanitizeEmbeds(message.embeds),
    };

    let form = new FormData();
    form.append('payload_json', JSON.stringify(messageData));

    if (message.attachments.size > 0) {
        for (const [key, attachment] of message.attachments) {
            try {
                const response = await axios.get(attachment.url, { responseType: 'stream' });
                form.append(`file${key}`, response.data, {
                    filename: attachment.name,
                    contentType: response.headers['content-type'],
                });
            } catch (error) {
                console.error(`Error fetching attachment: ${error.message}`);
            }
        }
    }

    try {
        let response;
        if (isUpdate && messageMappings[message.id]) {
            const url = `${webhookUrl}/messages/${messageMappings[message.id]}`;
            response = await axios.patch(url, form, {
                headers: { ...form.getHeaders() }
            });
            
            // Notify repeater about edited message too
            const webhookIdMatch = webhookUrl.match(/\/webhooks\/(\d+)\//);
            if (webhookIdMatch) {
                const webhookId = webhookIdMatch[1];
                const apiBaseUrl = process.env.API_BASE_URL || 'http://127.0.0.1:8000';
                
                try {
                    await axios.post(`${apiBaseUrl}/relay/webhook/repeat/`, 
                        {
                            ...messageData,
                            source_webhook_id: webhookId,
                            messageId: messageMappings[message.id],
                            is_edit: true
                        },
                        {
                            headers: { 'Content-Type': 'application/json' },
                            timeout: 5000
                        }
                    );
                    console.log(`Notified repeater about edited message ${messageMappings[message.id]} for webhook ${webhookId}`);
                } catch (repeaterError) {
                    console.log(`Django repeater not available for edit: ${repeaterError.message}`);
                }
            }
        } else if (!isUpdate) {
            const urlWithWait = `${webhookUrl}?wait=true`;
            response = await axios.post(urlWithWait, form, {
                headers: { ...form.getHeaders() }
            });

            if (response.data && response.data.id) {
                messageMappings[message.id] = response.data.id;
                
                // Notify Django repeater that a webhook message was sent
                const webhookIdMatch = webhookUrl.match(/\/webhooks\/(\d+)\//);
                if (webhookIdMatch) {
                    const webhookId = webhookIdMatch[1];
                    const apiBaseUrl = process.env.API_BASE_URL || 'http://127.0.0.1:8000';
                    
                    try {
                        await axios.post(`${apiBaseUrl}/relay/webhook/repeat/`, 
                            {
                                ...messageData,
                                source_webhook_id: webhookId,
                                messageId: response.data.id
                            },
                            {
                                headers: { 'Content-Type': 'application/json' },
                                timeout: 5000
                            }
                        );
                        console.log(`Notified Django repeater for webhook ${webhookId}, message ID: ${response.data.id}`);
                    } catch (repeaterError) {
                        // Don't fail the main relay if repeater is down
                        console.log(`Django repeater not available: ${repeaterError.message}`);
                    }
                }
            }
        }
        
        // Buffer relay instance message count
        queueMessageStatIncrement();
    } catch (error) {
        console.error(`Error sending message to webhook: ${error.message}`);
        await logToAPI('error', 'Failed to send message to webhook', {
            error: error.message,
            channel_id: channelId
        });
    }
};

// Send system notification
const sendSystemNotification = async (guild, title, description, systemHook, fields = []) => {
    const color = {
        "Guild Joined": 894976,
        "Guild Left": 11010048,
        "Channel Updated": 22696,
        "Role Update": 14680319,
    };

    if (!systemHook) {
        return;
    }

    const embed = {
        color: color[title],
        author: { name: guild.name, icon_url: guild.iconURL(false) },
        title: title,
        description: description,
        fields: fields,
        timestamp: new Date().toISOString(),
    };

    try {
        await axios.post(systemHook, {
            embeds: [embed]
        });
        console.log('System notification sent:', title);
    } catch (error) {
        console.error('Error sending system notification:', error.message);
    }
};

// Send event notification
const sendEventNotification = async (guild, action, description, eventHook) => {
    const color = {
        "Event Created": 14075136,
        "Event Deleted": 12483072,
        "Event Updated": 14075136,
    };

    if (!eventHook) {
        return;
    }

    const embed = {
        color: color[action],
        author: { name: guild.name, icon_url: guild.iconURL(false) },
        title: action,
        description: description,
        timestamp: new Date().toISOString(),
    };

    try {
        await axios.post(eventHook, {
            embeds: [embed]
        });
        console.log('Event notification sent:', action);
    } catch (error) {
        console.error('Error sending event notification:', error.message);
    }
};

// Fetch and save channel members
async function fetchAndSaveChannelMembers(channelId, client, relayInstanceId) {
    const channel = client.channels.cache.get(channelId);

    if (!channel || (channel.type !== 'GUILD_TEXT' && channel.type !== 'GUILD_NEWS')) {
        console.error(`Channel ${channelId} is not a valid text-based channel.`);
        return;
    }

    const guild = channel.guild;

    try {
        const members = await guild.members.fetch();
        await saveChannelMembersToDB(members, channelId, channel.name, guild.id, guild.name, relayInstanceId);
        console.log(`Saved ${members.size} members for channel ${channel.name}`);
    } catch (error) {
        console.error(`Error fetching members for channel ${channel.name}:`, error.message);
    }
}

// Main bot function
async function startBot() {
    try {
        // Initialize database
        await initDatabase();
        
        // Fetch config from API
        const config = await fetchConfig();
        
        console.log(`Starting relay instance: ${config.name}`);
        await logToAPI('info', `Starting relay instance: ${config.name}`);
        
        // Initialize Discord client
        const client = new Client({
            checkUpdate: false,
            ws: { properties: { browser: "Discord Client", os: "Windows", device: "desktop" } }
        });
        
        // Map channel IDs to webhook URLs
        const channelWebhookMap = {};
        config.channelMappings.forEach(mapping => {
            channelWebhookMap[mapping.channelId] = mapping.webhookUrl;
        });
        
        // Store message mappings
        const messageMappings = {};
        
        // Event handlers
        client.on('messageCreate', async (message) => {
            if (message.flags && message.flags.has('EPHEMERAL')) {
                return;
            }
            
            await sendToWebhook(message, channelWebhookMap, messageMappings);
            console.log(`Message relayed from channel: ${message.channel.id}`);
            
            if (message.guild) {
                await saveMessageToDB(message, RELAY_INSTANCE_ID);
            }
        });
        
        client.on('messageUpdate', async (oldMessage, newMessage) => {
            if (messageMappings[oldMessage.id]) {
                await sendToWebhook(newMessage, channelWebhookMap, messageMappings, true);
                console.log(`Updated message relayed from channel: ${oldMessage.channel.id}`);
            }
            
            if (newMessage.guild) {
                await saveMessageToDB(newMessage, RELAY_INSTANCE_ID);
            }
        });
        
        client.on('guildCreate', async (guild) => {
            if (!isRelayedGuild(guild.id, channelWebhookMap, client)) return;
            await sendSystemNotification(
                guild,
                'Guild Joined',
                `Bot joined guild **${guild.name}**`,
                config.systemHook
            );
        });
        
        client.on('guildDelete', async (guild) => {
            await sendSystemNotification(
                guild,
                'Guild Left',
                `Bot left guild **${guild.name}**`,
                config.systemHook
            );
        });
        
        client.on('channelUpdate', async (oldChannel, newChannel) => {
            if (!newChannel.guild || !isRelayedGuild(newChannel.guild.id, channelWebhookMap, client)) return;
            
            const fields = [];
            if (oldChannel.name !== newChannel.name) {
                fields.push({
                    name: 'Name Changed',
                    value: `**${oldChannel.name}** → **${newChannel.name}**`,
                    inline: false
                });
            }
            
            if (fields.length > 0) {
                await sendSystemNotification(
                    newChannel.guild,
                    'Channel Updated',
                    `Channel **${newChannel.name}** was updated.`,
                    config.systemHook,
                    fields
                );
            }

            await syncMappingMetadata(newChannel);
        });

        client.on('guildUpdate', async (oldGuild, newGuild) => {
            if (!isRelayedGuild(newGuild.id, channelWebhookMap, client)) return;

            try {
                const channelIds = Object.keys(channelWebhookMap);
                for (const channelId of channelIds) {
                    const channel = client.channels.cache.get(channelId);
                    if (channel && channel.guild && channel.guild.id === newGuild.id) {
                        await syncMappingMetadata(channel);
                    }
                }
            } catch (error) {
                console.error('Failed to sync guild mapping metadata:', error.message);
            }
        });
        
        client.on('guildScheduledEventCreate', async (guildEvent) => {
            if (!isRelayedGuild(guildEvent.guild.id, channelWebhookMap, client)) return;
            await sendEventNotification(
                guildEvent.guild,
                'Event Created',
                `Event *${guildEvent.name}* scheduled for ${guildEvent.scheduledStartAt}\nDescription: ${guildEvent.description}`,
                config.eventHook
            );
        });
        
        client.on('guildScheduledEventDelete', async (guildEvent) => {
            if (!isRelayedGuild(guildEvent.guild.id, channelWebhookMap, client)) return;
            await sendEventNotification(
                guildEvent.guild,
                'Event Deleted',
                `Event *${guildEvent.name}* was deleted`,
                config.eventHook
            );
        });
        
        client.on('guildScheduledEventUpdate', async (oldEvent, newEvent) => {
            if (!isRelayedGuild(oldEvent.guild.id, channelWebhookMap, client)) return;
            
            const changes = [];
            if (oldEvent.name !== newEvent.name) changes.push(`\n**Title** changed to ${newEvent.name}`);
            if (oldEvent.description !== newEvent.description) changes.push(`\n**Description** changed to ${newEvent.description}`);
            if (oldEvent.scheduledStartTimestamp !== newEvent.scheduledStartTimestamp) changes.push(`\n**Start time** changed to ${newEvent.scheduledStartAt}`);
            
            if (changes.length > 0) {
                await sendEventNotification(
                    newEvent.guild,
                    'Event Updated',
                    `Event *${oldEvent.name}* was updated: ${changes.join('')}`,
                    config.eventHook
                );
            }
        });
        
        client.once('ready', async () => {
            console.log(`Logged in as ${client.user.tag}!`);
            await logToAPI('info', `Bot logged in as ${client.user.tag}`);
            
            // Update status to running
            await updateStats({ status: 'running' });
            
            // Fetch members for all channels
            for (const mapping of config.channelMappings) {
                await fetchAndSaveChannelMembers(mapping.channelId, client, RELAY_INSTANCE_ID);
            }
        });
        
        client.on('error', async (error) => {
            console.error('Client error:', error);
            await logToAPI('error', 'Client error', { error: error.message, stack: error.stack });
        });
        
        // Login
        console.log('Logging in to Discord...');
        await client.login(config.token);
        discordClient = client;
        
    } catch (error) {
        console.error('Failed to start bot:', error.message);
        await logToAPI('critical', 'Failed to start bot', { error: error.message, stack: error.stack });
        await updateStats({ status: 'error', last_error: error.message });
        process.exit(1);
    }
}

// Express server for exposing channel data
const app = express();
let discordClient = null;

/**
 * Check if bot has access to a channel
 * @param {Object} channel - Discord channel object
 * @param {Object} botMember - Guild member object for the bot
 * @returns {boolean} - True if bot can view the channel
 */
function checkChannelAccess(channel, botMember) {
    try {
        if (!channel || !botMember) return false;
        
        const permissions = channel.permissionsFor(botMember);
        return permissions && permissions.has('VIEW_CHANNEL');
    } catch (error) {
        console.warn(`Error checking access for channel ${channel?.name}:`, error.message);
        return false;
    }
}

/**
 * Get channel permissions bitfield
 * @param {Object} channel - Discord channel object
 * @param {Object} botMember - Guild member object for the bot
 * @returns {string|null} - Permissions bitfield as string, or null if error
 */
function getChannelPermissions(channel, botMember) {
    try {
        if (!channel || !botMember) return null;
        
        const permissions = channel.permissionsFor(botMember);
        return permissions ? permissions.bitfield?.toString() : null;
    } catch (error) {
        console.warn(`Error getting permissions for channel ${channel?.name}:`, error.message);
        return null;
    }
}

app.get('/api/channels/:guildId', async (req, res) => {
    try {
        console.log('API request received for guild:', req.params.guildId);
        
        if (!discordClient || !discordClient.isReady()) {
            return res.status(503).json({ error: 'Discord client not ready' });
        }
        
        const guildId = req.params.guildId;
        const guild = discordClient.guilds.cache.get(guildId);
        
        if (!guild) {
            return res.status(404).json({ error: 'Guild not found' });
        }
        
        console.log('Guild found:', guild.name);
        const channels = [];
        const categories = [];

        // Get guild member for permission checks
        let guildMember = guild.members?.me || guild.members?.cache?.get(discordClient.user.id) || null;
        if (!guildMember && guild.members?.fetch) {
            try {
                guildMember = await guild.members.fetch(discordClient.user.id);
            } catch (memberError) {
                console.warn('Failed to fetch guild member:', memberError.message);
            }
        }

        // Fetch fresh channel data
        let channelCollection = guild.channels.cache;
        if (guild.channels?.fetch) {
            try {
                channelCollection = await guild.channels.fetch();
            } catch (channelError) {
                console.warn('Failed to fetch guild channels, using cache:', channelError.message);
            }
        }
        
        console.log('Processing', channelCollection.size, 'channels...');
        
        channelCollection.forEach(channel => {
            try {
                const isCategory = channel.type === 4 || channel.type === 'GUILD_CATEGORY';
                const isText = channel.type === 0 || channel.type === 'GUILD_TEXT';
                const isNews = channel.type === 5 || channel.type === 'GUILD_NEWS';
                
                if (isCategory) {
                    categories.push({
                        id: channel.id,
                        name: channel.name,
                        position: channel.position
                    });
                } else if (isText || isNews) {
                    // Use helper methods for viewable and permissions
                    const rawViewable = typeof channel.viewable === 'boolean' ? channel.viewable : null;
                    const isViewable = rawViewable !== null
                        ? rawViewable
                        : checkChannelAccess(channel, guildMember);
                    const permsBitfield = getChannelPermissions(channel, guildMember);

                    channels.push({
                        id: channel.id,
                        name: channel.name,
                        type: isText ? 'text' : 'news',
                        type_raw: channel.type,
                        position: channel.position,
                        raw_position: channel.rawPosition,
                        parent_id: channel.parentId,
                        last_message_id: channel.lastMessageId,
                        topic: channel.topic,
                        rate_limit_per_user: channel.rateLimitPerUser,
                        is_nsfw: channel.nsfw || false,
                        is_viewable: !!isViewable,
                        viewable_raw: rawViewable,
                        permissions_bitfield: permsBitfield,
                        manageable: typeof channel.manageable === 'boolean' ? channel.manageable : null,
                        deletable: typeof channel.deletable === 'boolean' ? channel.deletable : null,
                        created_timestamp: channel.createdTimestamp,
                        guild_id: channel.guildId
                    });
                }
            } catch (channelIterError) {
                console.error('Error processing channel:', channelIterError.message);
            }
        });
        
        console.log(`API Response: ${channels.length} channels found`);
        res.json({ categories, channels });
    } catch (error) {
        console.error('Error fetching channels:', error);
        res.status(500).json({ error: error.message });
    }
});

const HTTP_PORT = process.env.RELAY_HTTP_PORT || 3000;

// Error handling
process.on('uncaughtException', (error) => {
    console.error('UNCAUGHT EXCEPTION:', error);
    process.exit(1);
});

process.on('unhandledRejection', (reason, promise) => {
    console.error('UNHANDLED REJECTION:', reason);
});

app.use((err, req, res, next) => {
    console.error('Express error:', err);
    res.status(500).json({ error: err.message });
});

const server = app.listen(HTTP_PORT, () => {
    console.log(`Relay HTTP server listening on port ${HTTP_PORT}`);
});

server.on('error', (error) => {
    console.error('Server error:', error);
    if (error.code === 'EADDRINUSE') {
        console.error(`Port ${HTTP_PORT} is already in use`);
    }
    process.exit(1);
});

// Handle graceful shutdown
process.on('SIGTERM', async () => {
    console.log('SIGTERM received, shutting down gracefully...');
    await flushMessageStats();
    await updateStats({ status: 'stopped' });
    await logToAPI('info', 'Relay instance stopped');
    if (dbPool) await dbPool.end();
    process.exit(0);
});

process.on('SIGINT', async () => {
    console.log('SIGINT received, shutting down gracefully...');
    await flushMessageStats();
    await updateStats({ status: 'stopped' });
    await logToAPI('info', 'Relay instance stopped');
    if (dbPool) await dbPool.end();
    process.exit(0);
});

// Start the bot
statsFlushTimer = setInterval(() => {
    flushMessageStats().catch(err => {
        console.error('Failed to flush message stats:', err.message);
    });
}, STATS_FLUSH_INTERVAL_MS);

startBot();
