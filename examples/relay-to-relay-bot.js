const { Client, ActivityType, GatewayIntentBits, TextInputStyle, ButtonBuilder, ModalBuilder, TextInputBuilder, ButtonStyle, ActionRowBuilder, EmbedBuilder, PermissionsBitField, CommandOptionType, PermissionFlagsBits, RoleMessageButton, InteractionType, MessageEmbed } = require('discord.js');
const client = new Client({ intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMembers, GatewayIntentBits.GuildMessages, GatewayIntentBits.MessageContent, GatewayIntentBits.GuildPresences] });
const fs = require('fs');
const fetch = require('node-fetch'); // Used for webhook requests
const config = require('./config.json');

let channelMap = {};
const channelMapPath = './channelMap.json';

const notificationSubscribersPath = './notificationSubscribers.json';
let notificationSubscribers = {};

const ADMIN_GUILD = config.ADMIN_GUILD
const DISCORD_TOKEN = config.TOKEN

const ADMIN_API_KEY = config.ADMIN_API_KEY;
const GO_SERVER_URL = config.GO_SERVER_URL; // e.g. https://relay.example.com:8080

function loadChannelMap() {
    fs.readFile(channelMapPath, (err, data) => {
        if (err) {
            console.error('Error reading channel map file:', err);
            return;
        }
        channelMap = JSON.parse(data);
        console.log('Channel map loaded/updated:', channelMap);
    });
}

function getSubscriberMentions(channelId) {
    const subscribers = notificationSubscribers[channelId] || [];
    return subscribers.map(userId => `<@${userId}>`).join(' ');
}

// Function to check if a string is a valid URL
function isValidHttpUrl(string) {
  let url;
  try {
    url = new URL(string);
  } catch (_) {
    return false;
  }
  return url.protocol === "http:" || url.protocol === "https:";
}

client.on('ready', () => {
    console.log(`Logged in as ${client.user.tag}!`);
    loadChannelMap();
	loadNotificationSubscribers();

    fs.watch(channelMapPath, (eventType, filename) => {
        if (eventType === 'change') {
            console.log(`File ${filename} changed, reloading channel map.`);
            loadChannelMap();
        }
    });
});


// Function to load notification subscribers from the JSON file
function loadNotificationSubscribers() {
    fs.readFile(notificationSubscribersPath, (err, data) => {
        if (err) {
            console.error('Error reading notification subscribers file:', err);
            return;
        }
        notificationSubscribers = JSON.parse(data);
        console.log('Notification subscribers loaded:', notificationSubscribers);
    });
}

// Function to save notification subscribers to the JSON file
function saveNotificationSubscribers() {
    fs.writeFile(notificationSubscribersPath, JSON.stringify(notificationSubscribers, null, 4), err => {
        if (err) console.error('Error writing to notification subscribers file:', err);
    });
}

// Updated toggleNotificationSubscription function
function toggleNotificationSubscription(userId, channelId) {
    if (!notificationSubscribers[channelId]) {
        notificationSubscribers[channelId] = [];
    }

    const index = notificationSubscribers[channelId].indexOf(userId);
    if (index > -1) {
        notificationSubscribers[channelId].splice(index, 1); // User opted out
        saveNotificationSubscribers();
        return false;
    } else {
        notificationSubscribers[channelId].push(userId); // User opted in
        saveNotificationSubscribers();
        return true;
    }
}

function addToChannelMap(source, destination) {
    if (!channelMap[source]) {
        channelMap[source] = [];
    }
    if (!channelMap[source].includes(destination)) {
        channelMap[source].push(destination);
        updateChannelMapFile();
    }
}

function removeFromChannelMap(source, destination) {
    if (channelMap[source]) {
        const index = channelMap[source].indexOf(destination);
        if (index > -1) {
            channelMap[source].splice(index, 1);
            updateChannelMapFile();
        }
    }
}

function updateChannelMapFile() {
    fs.writeFile(channelMapPath, JSON.stringify(channelMap, null, 4), err => {
        if (err) console.error('Error writing to channel map file:', err);
    });
}

let messageMap = {};

function storeMessageMapping(originalMessage, relayedMessageId, destination) {
    if (!messageMap[originalMessage.channel.id]) {
        messageMap[originalMessage.channel.id] = {};
    }
    if (!messageMap[originalMessage.channel.id][originalMessage.id]) {
        messageMap[originalMessage.channel.id][originalMessage.id] = {};
    }
    messageMap[originalMessage.channel.id][originalMessage.id][destination] = relayedMessageId;
}

client.on('messageCreate', async message => {
    if (message.author.bot || message.webhookId) {
        const destinationChannels = channelMap[message.channel.id];
        if (destinationChannels) {
            for (const dest of destinationChannels) {
                try {
                    const subscriberMentions = getSubscriberMentions(dest);
                    const contentWithMentions = subscriberMentions ? `${subscriberMentions}\n${message.content}` : message.content;

                    if (isValidHttpUrl(dest)) {
                        // Handling webhook destinations
                        const webhookUrl = `${dest}?wait=true`;
                        const webhookPayload = {
                            content: contentWithMentions,
                            embeds: message.embeds.map(embed => embed.toJSON()),
                            username: message.author.username, // Use the message author's username
                            avatar_url: message.author.displayAvatarURL(),
                        };
                        const response = await fetch(webhookUrl, {
                            method: 'post',
                            body: JSON.stringify(webhookPayload),
                            headers: { 'Content-Type': 'application/json' },
                        });
                        const data = await response.json();
                        storeMessageMapping(message, data.id, dest);
                    } else {
                        // Handling Discord channel destinations
                        const destChannel = await client.channels.fetch(dest);
                        const sentMessage = await destChannel.send({
                            content: contentWithMentions,
                            embeds: message.embeds,
                            files: Array.from(message.attachments.values()),
                        });
                        storeMessageMapping(message, sentMessage.id, dest);
                    }
                } catch (error) {
                    console.error('Error in message relay:', error);
                }
            }
        }
    }
});

client.on('messageUpdate', async (oldMessage, newMessage) => {
    if (newMessage.author.bot || newMessage.webhookId) {
        const sourceChannelMap = messageMap[oldMessage.channel.id];
        if (sourceChannelMap && sourceChannelMap[oldMessage.id]) {
            for (const [dest, messageId] of Object.entries(sourceChannelMap[oldMessage.id])) {
                try {
                    const subscriberMentions = getSubscriberMentions(dest);
                    const contentWithMentions = subscriberMentions ? `${subscriberMentions}\n${newMessage.content}` : newMessage.content;

                    if (isValidHttpUrl(dest)) {
                        // Handle updating message for a webhook
                        const webhookEditUrl = `${dest}/messages/${messageId}`;
                        const webhookPayload = {
                            content: contentWithMentions,
                            embeds: newMessage.embeds.map(embed => embed.toJSON()),
                            username: message.author.username, // Use the message author's username
                            avatar_url: message.author.displayAvatarURL(),
                        };
                        await fetch(webhookEditUrl, {
                            method: 'patch',
                            body: JSON.stringify(webhookPayload),
                            headers: { 'Content-Type': 'application/json' },
                        });
                    } else {
                        // Update message sent to a Discord channel
                        const destChannel = await client.channels.fetch(dest);
                        const relayedMessage = await destChannel.messages.fetch(messageId);
                        await relayedMessage.edit({
                            content: contentWithMentions,
                            embeds: newMessage.embeds,
                            attachments: Array.from(newMessage.attachments.values())
                        });
                    }
                } catch (error) {
                    console.error('Error updating relayed message:', error);
                }
            }
        }
    }
});

async function fetchGuildMappings(sourceName, guildIdentifier) {
    const url = `${GO_SERVER_URL}/view-guildMappings-guilds`;
    const headers = {'X-API-Key': ADMIN_API_KEY};

    try {
        const response = await fetch(url, { headers: headers });
        if (response.ok) {
            const jsonInfo = await response.json();

            // Filter the data based on provided sourceName and guildIdentifier
            const selectedSource = jsonInfo.find(item => item.sourceName === sourceName);
            if (!selectedSource) {
                throw new Error('Source name not found.');
            }

            let guildMappings = selectedSource.guilds;
            if (guildIdentifier) {
                guildMappings = guildMappings.filter(guild => 
                    guild.guildID === guildIdentifier || guild.guildName === guildIdentifier
                );
            }

            // Format the data for Discord message
            return guildMappings.map(guild => ({
                guildID: guild.guildID,
                guildName: guild.guildName,
                categories: guild.categories.map(category => ({
                    name: category.name,
                    channels: category.channels
                }))
            }));
        } else {
            throw new Error(`Request failed with status code ${response.status}`);
        }
    } catch (error) {
        console.error('Error fetching guild mappings:', error);
        throw error; // Re-throw the error to be handled by the caller
    }
}

function chunkMessage(message, maxLength) {
    let chunks = [];
    let currentChunk = "";

    message.split('\n').forEach(line => {
        if (currentChunk.length + line.length > maxLength) {
            chunks.push(currentChunk);
            currentChunk = "";
        }
        currentChunk += line + '\n';
    });

    if (currentChunk) {
        chunks.push(currentChunk);
    }

    return chunks;
}

client.on('interactionCreate', async interaction => {
    if (!interaction.isCommand()) return;

    const { commandName, options } = interaction;

    // Skip role check for /notify-me command
    if (commandName !== 'notify-me') {
        try {
            const guild = await client.guilds.fetch(ADMIN_GUILD);
            const member = await guild.members.fetch(interaction.user.id);
            const hasAdminRole = member.roles.cache.some(role => role.name === 'Admin');

            if (!hasAdminRole) {
                await interaction.reply({ content: 'You do not have permission to use this command.', ephemeral: true });
                return;
            }
        } catch (error) {
            console.error('Error fetching member:', error);
            await interaction.reply({ content: 'There was an error processing your command.', ephemeral: true });
            return;
        }
    }
	
    // Handle the /channelmap command

    if (commandName === 'channelmap') {
        const action = options.getString('action');
        const source = options.getString('source');
        const destination = options.getString('destination');

        if (action === 'add') {
            addToChannelMap(source, destination);
            await interaction.reply({ content: `Added mapping from source ${source} to destination ${destination}.`, ephemeral: true });
        } else if (action === 'remove') {
            removeFromChannelMap(source, destination);
            await interaction.reply({ content: `Removed mapping from source ${source} to destination ${destination}.`, ephemeral: true });
        }
    }

    else if (commandName === 'add-webhook') {
        const channel_id = interaction.options.getString('channel_id');
        const webhook_url = interaction.options.getString('webhook_url');
        const relay_ephemeral = interaction.options.getBoolean('relay_ephemeral') || false;
        const sources = interaction.options.getString('sources') ? interaction.options.getString('sources').split(',') : [];

        const data = {
            channelId: channel_id,
            webhookInfo: {
                URL: webhook_url,
                relayEphemeral: relay_ephemeral,
                sources: sources
            }
        };

        const headers = {
            'Content-Type': 'application/json',
            'X-API-Key': ADMIN_API_KEY
        };

        try {
            const response = await fetch(`${GO_SERVER_URL}/add-webhook-config`, {
                method: 'POST',
                body: JSON.stringify(data),
                headers: headers
            });

            if (response.ok) {
                await interaction.reply({ content: 'Webhook configuration added!', ephemeral: true });
            } else {
                await interaction.reply({ content: 'Failed to add webhook configuration.', ephemeral: true });
            }
        } catch (error) {
            console.error('Error adding webhook configuration:', error);
            await interaction.reply({ content: 'Error occurred while adding webhook configuration.', ephemeral: true });
        }
	
    } else if (commandName === 'guildmappings') {
        const sourceName = interaction.options.getString('sourcename');
        const guildIdentifier = interaction.options.getString('guildid_name');

        // Assuming you have a function to handle the API request
        try {
            const mappings = await fetchGuildMappings(sourceName, guildIdentifier);
			await interaction.deferReply({ ephemeral: true});
			let replyMessage = 'Guild Mappings:\n';
			mappings.forEach(mapping => {
				replyMessage += `Source: ${mapping.sourceName || 'Not Provided'}, Guild ID: ${mapping.guildID}, Guild Name: ${mapping.guildName}\n`;
				mapping.categories.forEach(category => {
					category.channels.forEach(channel => {
						replyMessage += `\tChannel Name: ${channel.channelName}, Channel ID: ${channel.channelID}\n`;
					});
				});
				replyMessage += '---\n'; // Separator for each mapping
			});

			const MAX_DISCORD_MESSAGE_LENGTH = 2000;
			const messageChunks = chunkMessage(replyMessage, MAX_DISCORD_MESSAGE_LENGTH);

			for (const chunk of messageChunks) {
				await interaction.followUp({ content: chunk, ephemeral: true });
			}
        } catch (error) {
            console.error('Error fetching guild mappings:', error);
            await interaction.reply({ content: 'Error occurred while fetching guild mappings.', ephemeral: true });
        }
    } else if (commandName === 'remove-webhook') {
        const channel_id = interaction.options.getString('channel_id');

        const data = { channelId: channel_id };
        const headers = {
            'Content-Type': 'application/json',
            'X-API-Key': ADMIN_API_KEY
        };
	
    // Handle the /notify-me command
	} else if (commandName === 'notify-me') {
        const userId = interaction.user.id;
        const channelId = interaction.channelId;

        const optedIn = toggleNotificationSubscription(userId, channelId);
        const responseMessage = optedIn 
            ? 'You will now be notified of messages in this channel.' 
            : 'You have opted out of notifications in this channel.';

        await interaction.reply({ content: responseMessage, ephemeral: true });
    }

    // Handle the /listmappings command
    else if (commandName === 'listmappings') {
    const currentChannelId = interaction.channelId;
    const mappedChannels = channelMap[currentChannelId];

    if (mappedChannels && mappedChannels.length > 0) {
        try {
            const channelInfoList = await Promise.all(mappedChannels.map(async dest => {
                if (isValidHttpUrl(dest)) {
                    // If the destination is a webhook URL, label it as WEBHOOK
                    return `${dest} (WEBHOOK)`;
                } else {
                    // Handling Discord channel destinations
                    try {
                        const channel = await client.channels.fetch(dest);
                        const guildName = channel.guild ? channel.guild.name : 'Unknown Guild';
                        return `${dest} (${guildName})`;
                    } catch (fetchError) {
                        console.error('Error fetching channel details:', fetchError);
                        return `${dest} (Unknown Channel)`;
                    }
                }
            }));

            const responseMessage = `Mapped channels for this channel:\n\`\`\`\n${channelInfoList.join('\n')}\n\`\`\``;
            await interaction.reply({ content: responseMessage, ephemeral: true });
        } catch (error) {
            console.error('Error processing mapping list:', error);
            await interaction.reply({ content: 'Error processing mapping list.', ephemeral: true });
        }
    } else {
        await interaction.reply({ content: 'No channels are mapped to this channel.', ephemeral: true });
    }
}
});

client.login(DISCORD_TOKEN);