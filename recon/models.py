from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError


def validate_webhook_url(value):
    """Validate Discord webhook URL format"""
    if not value.startswith("https://discord.com/api/webhooks/"):
        raise ValidationError("Invalid Discord webhook URL. Must be from discord.com/api/webhooks/")


class ReconConfig(models.Model):
    """Global configuration for Recon system"""
    discord_webhook_url = models.URLField(
        blank=True,
        null=True,
        validators=[validate_webhook_url],
        help_text="Discord webhook URL for recon alerts. Get from Server Settings → Integrations → Webhooks"
    )
    discord_message_id = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Last posted Discord message ID (used for editing instead of creating new messages)"
    )
    send_discord_alerts = models.BooleanField(
        default=True,
        help_text="Enable/disable Discord notifications for new recon data"
    )
    only_send_high_value_ships = models.BooleanField(
        default=False,
        help_text="Only alert for certain ship types (requires filtering setup)"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Recon Configuration"
        verbose_name_plural = "Recon Configuration"
    
    def __str__(self):
        return "Recon Discord Configuration"
    
    def save(self, *args, **kwargs):
        # Ensure only one config record exists
        if not self.pk and ReconConfig.objects.exists():
            raise ValidationError("Only one ReconConfig record is allowed. Edit the existing one.")
        super().save(*args, **kwargs)


class ReconSystem(models.Model):
    """Store EVE system recon data"""
    name = models.CharField(max_length=255, unique=True)
    last_scanned = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_scanned"]

    def __str__(self):
        return self.name


class ReconShip(models.Model):
    """Store ships detected in systems"""
    system = models.ForeignKey(ReconSystem, on_delete=models.CASCADE, related_name="ships")
    ship_type = models.CharField(max_length=255)
    owner_id = models.CharField(max_length=50)  # Character/Corporation ID from EVE
    owner_name = models.CharField(max_length=255, blank=True, null=True)  # Cached from ESI
    owner_type = models.CharField(max_length=50, default='unknown', blank=True)  # character/corporation/unknown
    corp_name = models.CharField(max_length=255, blank=True, null=True)  # Cached corp name if character
    alliance_name = models.CharField(max_length=255, blank=True, null=True)  # Cached alliance name if character
    detected_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    sight_count = models.IntegerField(default=1)  # How many times we've seen this ship

    class Meta:
        ordering = ["-last_seen"]
        indexes = [
            models.Index(fields=["system", "-last_seen"]),
            models.Index(fields=["owner_id"]),
            models.Index(fields=["-detected_at"]),
        ]

    def __str__(self):
        return f"{self.ship_type} ({self.owner_id}) in {self.system.name}"


class ReconShipHistory(models.Model):
    """Track what ships specific owners have used across all systems"""
    owner_id = models.CharField(max_length=50, db_index=True)
    ship_type = models.CharField(max_length=255)
    system_name = models.CharField(max_length=255)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    sight_count = models.IntegerField(default=1)

    class Meta:
        ordering = ["-last_seen"]
        indexes = [
            models.Index(fields=["owner_id", "-last_seen"]),
            models.Index(fields=["ship_type"]),
            models.Index(fields=["-last_seen"]),
        ]
        verbose_name_plural = "Recon Ship Histories"

    def __str__(self):
        return f"{self.owner_id}: {self.ship_type}"


class ReconLocal(models.Model):
    """Store local chat pilots detected in systems"""
    system = models.ForeignKey(ReconSystem, on_delete=models.CASCADE, related_name="local_pilots")
    pilot_name = models.CharField(max_length=255, db_index=True)  # Name shown in local chat
    character_id = models.CharField(max_length=50, blank=True, null=True)  # Resolved character ID
    character_name = models.CharField(max_length=255, blank=True, null=True)  # Resolved character name from ESI
    corp_id = models.CharField(max_length=50, blank=True, null=True)
    corp_name = models.CharField(max_length=255, blank=True, null=True)
    alliance_id = models.CharField(max_length=50, blank=True, null=True)
    alliance_name = models.CharField(max_length=255, blank=True, null=True)
    detected_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    sight_count = models.IntegerField(default=1)  # How many times we've seen them in local

    class Meta:
        ordering = ["-last_seen"]
        indexes = [
            models.Index(fields=["system", "-last_seen"]),
            models.Index(fields=["pilot_name"]),
            models.Index(fields=["-detected_at"]),
        ]
        unique_together = ["system", "pilot_name"]

    def __str__(self):
        return f"{self.pilot_name} in {self.system.name}"
