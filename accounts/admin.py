from django.contrib import admin
from .music_models import MusicTrack
from .models import SecurityLog, Agent, HashMapping, DiscordProfile, UserTwoFactor


@admin.register(DiscordProfile)
class DiscordProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "discord_username", "discord_id", "discord_email", "created_at", "updated_at")
    list_filter = ("created_at", "updated_at")
    search_fields = ("user__username", "discord_username", "discord_id", "discord_email")
    readonly_fields = ("created_at", "updated_at")
    
    fieldsets = (
        ("User Link", {
            "fields": ("user",)
        }),
        ("Discord Info", {
            "fields": ("discord_id", "discord_username", "discord_discriminator", "discord_email", "discord_avatar_hash")
        }),
        ("OAuth Tokens", {
            "fields": ("access_token", "refresh_token", "token_expires_at"),
            "classes": ("collapse",),
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at")
        }),
    )


@admin.register(UserTwoFactor)
class UserTwoFactorAdmin(admin.ModelAdmin):
    list_display = ("user", "is_enabled", "confirmed_at", "created_at", "updated_at")
    list_filter = ("is_enabled", "created_at", "updated_at")
    search_fields = ("user__username", "user__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(MusicTrack)
class MusicTrackAdmin(admin.ModelAdmin):
    list_display = ('title', 'artist', 'uploaded_by', 'play_count', 'uploaded_at')
    list_filter = ('uploaded_at', 'uploaded_by')
    search_fields = ('title', 'artist')
    readonly_fields = ('play_count', 'uploaded_at')
    
    fieldsets = (
        ('Track Info', {
            'fields': ('title', 'artist', 'audio_file')
        }),
        ('Metadata', {
            'fields': ('uploaded_by', 'play_count', 'uploaded_at', 'duration')
        }),
    )
    
    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(SecurityLog)
class SecurityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "ip_address", "browser", "os", "method", "path")
    list_filter = ("created_at", "user")
    search_fields = ("user__username", "ip_address", "path", "user_agent", "browser", "os")
    readonly_fields = ("created_at",)


@admin.register(Agent)
class AgentAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "handler_user",
        "assigned_agent_group",
        "agent_timezones",
        "relay_identifier",
        "discord_name",
        "last_updated",
        "created_at",
        "relay_status",
        "status",
    )
    list_filter = ("relay_status", "status", "assigned_agent_group")
    search_fields = ("name", "handler", "relay_identifier", "discord_name")


@admin.register(HashMapping)
class HashMappingAdmin(admin.ModelAdmin):
    list_display = ("hash_value_short", "display_name", "source_file", "created_at")
    list_filter = ("source_file", "created_at")
    search_fields = ("hash_value", "display_name")
    readonly_fields = ("created_at", "updated_at")
    
    def hash_value_short(self, obj):
        return f"{obj.hash_value[:16]}..."
    hash_value_short.short_description = "Hash"
