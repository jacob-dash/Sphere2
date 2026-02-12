

from django.conf import settings
from django.db import models


# UserProfile model for profile image upload
class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    profile_image = models.ImageField(upload_to="profile_images/", blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"UserProfile({self.user_id})"


class UserPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preferences",
    )
    allow_nsfw = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Preferences({self.user_id})"


class SiteSetting(models.Model):
    allow_registration = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return "SiteSetting"


class DiscordProfile(models.Model):
    """Discord OAuth profile linked to a user account"""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="discord_profile",
    )
    discord_id = models.CharField(max_length=100, unique=True)
    discord_username = models.CharField(max_length=200)
    discord_discriminator = models.CharField(max_length=10, blank=True, default="")
    discord_email = models.EmailField(blank=True, default="")
    discord_avatar_hash = models.CharField(max_length=100, blank=True, default="")
    access_token = models.TextField(blank=True, default="")
    refresh_token = models.TextField(blank=True, default="")
    token_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["discord_id"]),
            models.Index(fields=["user"]),
        ]
        unique_together = ("user", "discord_id")

    def __str__(self) -> str:
        return f"{self.discord_username} (User: {self.user.username})"

    def get_avatar_url(self, size=128):
        """Get Discord avatar URL"""
        if self.discord_avatar_hash:
            return f"https://cdn.discordapp.com/avatars/{self.discord_id}/{self.discord_avatar_hash}.png?size={size}"
        # Default avatar based on discriminator or ID
        if self.discord_discriminator:
            default_num = int(self.discord_discriminator) % 5
        else:
            default_num = (int(self.discord_id) >> 22) % 6
        return f"https://cdn.discordapp.com/embed/avatars/{default_num}.png"


class UserTwoFactor(models.Model):
    """Two-factor authentication settings for a user."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="two_factor_profile",
    )
    secret = models.CharField(max_length=64)
    is_enabled = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user"]),
            models.Index(fields=["is_enabled"]),
        ]

    def __str__(self) -> str:
        status = "enabled" if self.is_enabled else "disabled"
        return f"2FA({self.user_id}, {status})"


class SecurityLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="security_logs",
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")
    browser = models.CharField(max_length=120, blank=True, default="")
    os = models.CharField(max_length=120, blank=True, default="")
    headers = models.JSONField(default=dict, blank=True)
    path = models.TextField(blank=True, default="")
    method = models.CharField(max_length=12, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"]),
            models.Index(fields=["user"]),
        ]

    def __str__(self) -> str:
        return f"SecurityLog({self.user_id}, {self.ip_address}, {self.created_at:%Y-%m-%d %H:%M:%S})"


class Agent(models.Model):
    TIMEZONE_CHOICES = [
        ("USTZ", "US Timezone"),
        ("EUTZ", "EU Timezone"),
        ("CNTZ", "CN Timezone"),
        ("RUTZ", "RU Timezone"),
    ]
    
    STATUS_CHOICES = [
        ("active", "Active"),
        ("inactive", "Inactive"),
        ("unknown", "Unknown"),
    ]

    name = models.CharField(max_length=200)
    handler_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="handled_agents",
    )
    assigned_agent_group = models.CharField(max_length=200, blank=True, default="")
    agent_timezones = models.CharField(max_length=200, blank=True, default="", help_text="Comma-separated timezone tags")
    relay_identifier = models.CharField(max_length=200, blank=True, default="")
    discord_name = models.CharField(max_length=200, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    last_updated = models.DateTimeField(auto_now=True)
    relay_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="unknown")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="unknown")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="agents_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["status"]),
            models.Index(fields=["handler_user"]),
            models.Index(fields=["created_at"]),
            models.Index(fields=["handler_user", "-created_at"]),
        ]

    def __str__(self) -> str:
        return self.name


class Dossier(models.Model):
    """Intelligence dossier with notes, tags, and timestamps"""
    name = models.CharField(max_length=255, unique=True)
    notes = models.TextField(blank=True, default="")
    tags = models.CharField(max_length=500, blank=True, default="", help_text="Comma-separated tags")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["-updated_at"]),
            models.Index(fields=["tags"]),
        ]
    
    def __str__(self) -> str:
        return self.name
    
    def get_tags_list(self):
        """Return tags as a list"""
        if not self.tags:
            return []
        return [tag.strip() for tag in self.tags.split(",") if tag.strip()]


class HashMapping(models.Model):
    """Store hash-to-display name mappings for comparison and lookup"""
    hash_value = models.CharField(max_length=64, db_index=True)
    display_name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    source_file = models.CharField(max_length=255, blank=True, default="")
    import_source = models.CharField(max_length=100, blank=True, default="", help_text="Tag for batch imports (e.g., INIT, Historical)")
    
    class Meta:
        ordering = ["hash_value", "display_name"]
        indexes = [
            models.Index(fields=["hash_value"]),
            models.Index(fields=["display_name"]),
            models.Index(fields=["-created_at"]),
            models.Index(fields=["import_source"]),
        ]
        unique_together = [["hash_value", "display_name"]]
    
    def __str__(self) -> str:
        return f"{self.hash_value[:8]}... → {self.display_name}"


# Import music models
from .music_models import MusicTrack
