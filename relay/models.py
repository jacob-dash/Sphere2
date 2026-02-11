from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import json


class RelayInstance(models.Model):
    """Discord relay bot instance configuration"""
    STATUS_CHOICES = [
        ('stopped', 'Stopped'),
        ('starting', 'Starting'),
        ('running', 'Running'),
        ('error', 'Error'),
        ('stopping', 'Stopping'),
    ]
    
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    token = models.CharField(max_length=200)  # Discord token (encrypted in production)
    
    # Configuration
    system_webhook = models.URLField(blank=True, help_text="Webhook for system notifications")
    event_webhook = models.URLField(blank=True, help_text="Webhook for event notifications")
    
    # Status and management
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='stopped')
    container_id = models.CharField(max_length=100, blank=True, help_text="Docker container ID")
    
    # Metadata
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='relay_instances')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_started = models.DateTimeField(null=True, blank=True)
    last_stopped = models.DateTimeField(null=True, blank=True)
    
    # Stats
    messages_relayed = models.BigIntegerField(default=0)
    last_error = models.TextField(blank=True)
    error_count = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['name']),
        ]
    
    def __str__(self):
        return f"{self.name} ({self.status})"
    
    def get_config(self):
        """Generate config.json for the relay client"""
        return {
            'token': self.token,
            'systemHook': self.system_webhook,
            'eventHook': self.event_webhook,
            'channelMappings': [
                {
                    'channelId': mapping.channel_id,
                    'webhookUrl': mapping.webhook_url
                }
                for mapping in self.channel_mappings.all()
            ]
        }


class ChannelMapping(models.Model):
    """Maps Discord channels to webhook URLs for a relay instance"""
    relay_instance = models.ForeignKey(RelayInstance, on_delete=models.CASCADE, related_name='channel_mappings')
    
    channel_id = models.CharField(max_length=100, help_text="Discord channel ID to monitor")
    channel_name = models.CharField(max_length=200, blank=True)
    guild_id = models.CharField(max_length=100, blank=True)
    guild_name = models.CharField(max_length=200, blank=True)
    
    webhook_url = models.URLField(help_text="Webhook URL to relay messages to")
    
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    # Stats
    messages_sent = models.BigIntegerField(default=0)
    last_message_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        unique_together = [['relay_instance', 'channel_id']]
        ordering = ['guild_name', 'channel_name']
        indexes = [
            models.Index(fields=['relay_instance', 'enabled']),
            models.Index(fields=['channel_id']),
        ]
    
    def __str__(self):
        return f"{self.guild_name} #{self.channel_name} → Webhook"


class ChannelToChannelMapping(models.Model):
    """Maps a source Discord channel to other channels or webhooks (repeater)."""
    DESTINATION_TYPES = [
        ('channel', 'Discord Channel'),
        ('webhook', 'Webhook URL'),
    ]

    relay_instance = models.ForeignKey(
        RelayInstance,
        on_delete=models.CASCADE,
        related_name='channel_to_channel_mappings',
        null=True,
        blank=True,
        help_text="Optional: Required for Discord channel source, not needed for webhook-to-webhook mapping"
    )

    source_channel_id = models.CharField(
        max_length=100,
        help_text="Source Discord channel ID to monitor",
        db_index=True,
        blank=True
    )
    source_webhook_url = models.URLField(blank=True)
    source_webhook_id = models.CharField(max_length=100, blank=True, db_index=True)
    source_channel_name = models.CharField(max_length=200, blank=True)
    source_guild_id = models.CharField(max_length=100, blank=True)
    source_guild_name = models.CharField(max_length=200, blank=True)

    destination = models.CharField(
        max_length=500,
        help_text="Destination channel ID or webhook URL"
    )
    destination_type = models.CharField(
        max_length=20,
        choices=DESTINATION_TYPES,
        default='webhook'
    )
    destination_name = models.CharField(max_length=200, blank=True)

    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    messages_relayed = models.BigIntegerField(default=0)
    last_relay_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['source_guild_name', 'source_channel_name']
        indexes = [
            models.Index(fields=['relay_instance', 'source_channel_id', 'enabled']),
            models.Index(fields=['source_channel_id']),
        ]

    def __str__(self):
        destination_label = self.destination_name or self.destination
        source_label = self.source_channel_name or self.source_channel_id or self.source_webhook_url or 'Webhook'
        return f"{source_label} → {destination_label}"


class NotificationSubscriber(models.Model):
    """Users that opt-in to notification pings for relayed channels."""
    relay_instance = models.ForeignKey(
        RelayInstance,
        on_delete=models.CASCADE,
        related_name='notification_subscribers'
    )

    channel_id = models.CharField(max_length=100, db_index=True)
    channel_name = models.CharField(max_length=200, blank=True)

    user_id = models.CharField(max_length=100, help_text="Discord user ID")
    user_name = models.CharField(max_length=200, blank=True)

    enabled = models.BooleanField(default=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['channel_name', 'user_name']
        unique_together = [['relay_instance', 'channel_id', 'user_id']]
        indexes = [
            models.Index(fields=['relay_instance', 'channel_id', 'enabled']),
            models.Index(fields=['user_id']),
        ]

    def __str__(self):
        return f"{self.user_name or self.user_id} subscribed to {self.channel_name or self.channel_id}"


class RelayMessage(models.Model):
    """Stores relayed messages for history and tracking"""
    relay_instance = models.ForeignKey(RelayInstance, on_delete=models.CASCADE, related_name='messages')
    channel_mapping = models.ForeignKey(ChannelMapping, on_delete=models.CASCADE, related_name='messages', null=True)
    
    # Discord message info
    message_id = models.CharField(max_length=100, db_index=True)
    channel_id = models.CharField(max_length=100, db_index=True)
    channel_name = models.CharField(max_length=200)
    guild_id = models.CharField(max_length=100)
    guild_name = models.CharField(max_length=200)
    
    # Author info
    author_id = models.CharField(max_length=100)
    author_display_name = models.CharField(max_length=200)
    
    # Message content
    content = models.TextField(blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(db_index=True)
    updated_at = models.DateTimeField(null=True, blank=True)
    relayed_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['relay_instance', 'channel_id', '-created_at']),
            models.Index(fields=['message_id']),
            models.Index(fields=['guild_id', '-created_at']),
        ]
        # Partition by month for scalability
        db_table = 'relay_messages'
    
    def __str__(self):
        return f"{self.guild_name} #{self.channel_name} - {self.author_display_name}"


class ChannelMember(models.Model):
    """Stores member information for relayed channels"""
    relay_instance = models.ForeignKey(RelayInstance, on_delete=models.CASCADE, related_name='channel_members')
    channel_mapping = models.ForeignKey(ChannelMapping, on_delete=models.CASCADE, related_name='members', null=True)
    
    # Channel info
    channel_id = models.CharField(max_length=100)
    channel_name = models.CharField(max_length=200)
    guild_id = models.CharField(max_length=100)
    guild_name = models.CharField(max_length=200)
    
    # User info
    user_id = models.CharField(max_length=100)
    display_name = models.CharField(max_length=200)
    roles = models.TextField(blank=True)  # Comma-separated role names
    
    # Status
    status = models.CharField(max_length=20, default='offline')
    platforms = models.CharField(max_length=200, blank=True)
    
    # Metadata
    last_updated = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = [['relay_instance', 'channel_id', 'user_id']]
        ordering = ['display_name']
        indexes = [
            models.Index(fields=['relay_instance', 'channel_id']),
            models.Index(fields=['user_id']),
            models.Index(fields=['guild_id']),
        ]
    
    def __str__(self):
        return f"{self.display_name} in {self.channel_name}"


class RelayLog(models.Model):
    """Logs for relay instance events and errors"""
    LOG_LEVELS = [
        ('debug', 'Debug'),
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('error', 'Error'),
        ('critical', 'Critical'),
    ]
    
    relay_instance = models.ForeignKey(RelayInstance, on_delete=models.CASCADE, related_name='logs')
    level = models.CharField(max_length=20, choices=LOG_LEVELS)
    message = models.TextField()
    
    # Optional context
    channel_id = models.CharField(max_length=100, blank=True)
    message_id = models.CharField(max_length=100, blank=True)
    error_trace = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['relay_instance', '-created_at']),
            models.Index(fields=['level', '-created_at']),
        ]
    
    def __str__(self):
        return f"[{self.level.upper()}] {self.relay_instance.name}: {self.message[:50]}"


class RepeaterMessageMapping(models.Model):
    """
    Tracks message ID mappings for webhook repeater to enable editing.
    When a source webhook message is repeated to destination webhooks,
    we store the mapping of source_message_id -> destination_message_ids
    so we can edit the destination messages when the source is edited.
    """
    # The repeater mapping this is associated with
    repeater_mapping = models.ForeignKey(
        ChannelToChannelMapping,
        on_delete=models.CASCADE,
        related_name='message_mappings',
        limit_choices_to={'destination_type': 'webhook', 'relay_instance__isnull': True}
    )
    
    # Source message ID (from source webhook)
    source_message_id = models.CharField(
        max_length=100,
        db_index=True,
        help_text="Discord message ID from source webhook"
    )
    
    # Destination message ID (on destination webhook)
    destination_message_id = models.CharField(
        max_length=100,
        db_index=True,
        help_text="Discord message ID from destination webhook"
    )
    
    # Tracking
    created_at = models.DateTimeField(auto_now_add=True)
    last_edited_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        unique_together = [['repeater_mapping', 'source_message_id', 'destination_message_id']]
        indexes = [
            models.Index(fields=['repeater_mapping', 'source_message_id']),
            models.Index(fields=['source_message_id']),
        ]
    
    def __str__(self):
        return f"Message mapping: {self.source_message_id} → {self.destination_message_id}"

