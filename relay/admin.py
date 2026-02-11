from django.contrib import admin
from .models import (
    RelayInstance,
    ChannelMapping,
    ChannelToChannelMapping,
    NotificationSubscriber,
    RelayMessage,
    ChannelMember,
    RelayLog,
    RepeaterMessageMapping,
)


@admin.register(RelayInstance)
class RelayInstanceAdmin(admin.ModelAdmin):
    list_display = ['name', 'status', 'messages_relayed', 'created_at', 'last_started']
    list_filter = ['status', 'created_at']
    search_fields = ['name', 'description']
    readonly_fields = ['container_id', 'messages_relayed', 'last_started', 'last_stopped', 'error_count']


@admin.register(ChannelMapping)
class ChannelMappingAdmin(admin.ModelAdmin):
    list_display = ['channel_name', 'guild_name', 'relay_instance', 'enabled', 'messages_sent']
    list_filter = ['enabled', 'relay_instance', 'guild_name']
    search_fields = ['channel_name', 'guild_name', 'channel_id']


@admin.register(RelayMessage)
class RelayMessageAdmin(admin.ModelAdmin):
    list_display = ['author_display_name', 'guild_name', 'channel_name', 'created_at', 'relay_instance']
    list_filter = ['relay_instance', 'guild_name', 'created_at']
    search_fields = ['author_display_name', 'content', 'channel_name']
    date_hierarchy = 'created_at'


@admin.register(ChannelMember)
class ChannelMemberAdmin(admin.ModelAdmin):
    list_display = ['display_name', 'channel_name', 'guild_name', 'status', 'relay_instance']
    list_filter = ['relay_instance', 'status', 'guild_name']
    search_fields = ['display_name', 'user_id']


@admin.register(RelayLog)
class RelayLogAdmin(admin.ModelAdmin):
    list_display = ['relay_instance', 'level', 'message_preview', 'created_at']
    list_filter = ['level', 'relay_instance', 'created_at']
    search_fields = ['message', 'error_trace']
    date_hierarchy = 'created_at'
    
    def message_preview(self, obj):
        return obj.message[:100]
    message_preview.short_description = 'Message'


@admin.register(ChannelToChannelMapping)
class ChannelToChannelMappingAdmin(admin.ModelAdmin):
    list_display = [
        'source_label',
        'source_guild_name',
        'destination_type',
        'destination_name',
        'relay_instance',
        'enabled',
        'messages_relayed'
    ]
    list_filter = ['enabled', 'relay_instance', 'destination_type']
    search_fields = ['source_channel_name', 'source_channel_id', 'source_webhook_url', 'destination', 'destination_name']

    def source_label(self, obj):
        return obj.source_channel_name or obj.source_channel_id or obj.source_webhook_url
    source_label.short_description = 'Source'


@admin.register(RepeaterMessageMapping)
class RepeaterMessageMappingAdmin(admin.ModelAdmin):
    list_display = ['source_message_id', 'destination_message_id', 'repeater_mapping', 'created_at', 'last_edited_at']
    list_filter = ['created_at', 'last_edited_at']
    search_fields = ['source_message_id', 'destination_message_id']
    readonly_fields = ['created_at', 'last_edited_at']


@admin.register(NotificationSubscriber)
class NotificationSubscriberAdmin(admin.ModelAdmin):
    list_display = ['user_name', 'user_id', 'channel_name', 'relay_instance', 'enabled']
    list_filter = ['enabled', 'relay_instance']
    search_fields = ['user_name', 'user_id', 'channel_name', 'channel_id']
