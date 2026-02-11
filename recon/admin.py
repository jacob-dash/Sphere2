from django.contrib import admin
from .models import ReconSystem, ReconShip, ReconShipHistory, ReconLocal, ReconConfig


@admin.register(ReconConfig)
class ReconConfigAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Discord Webhook Configuration", {
            "fields": ("discord_webhook_url", "send_discord_alerts"),
            "description": "<strong>ℹ️ Setup Instructions:</strong><br>"
                          "1. Go to your Discord server Settings → Integrations → Webhooks<br>"
                          "2. Click 'New Webhook' and select the channel for recon alerts<br>"
                          "3. Copy the webhook URL and paste it below<br>"
                          "4. Make sure the webhook has permissions to Send Messages<br>"
        }),
        ("Alert Filters (Optional)", {
            "fields": ("only_send_high_value_ships",),
            "classes": ("collapse",),
        }),
        ("Info", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )
    readonly_fields = ["created_at", "updated_at"]
    list_display = ["discord_webhook_status", "send_discord_alerts", "updated_at"]
    
    def has_add_permission(self, request):
        # Only allow one configuration record
        return not ReconConfig.objects.exists()
    
    def has_delete_permission(self, request, obj=None):
        # Allow deletion to reset config
        return True
    
    def discord_webhook_status(self, obj):
        if obj.discord_webhook_url:
            webhook_id = obj.discord_webhook_url.split('/')[-2]
            return f"✓ Configured ({webhook_id}...)"
        return "✗ Not Configured"
    discord_webhook_status.short_description = "Webhook Status"
    
    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['show_save_and_continue'] = False
        return super().changeform_view(request, object_id, form_url, extra_context)


@admin.register(ReconSystem)
class ReconSystemAdmin(admin.ModelAdmin):
    list_display = ["name", "last_scanned", "ship_count", "local_count"]
    search_fields = ["name"]
    readonly_fields = ["last_scanned"]

    def ship_count(self, obj):
        return obj.ships.count()
    ship_count.short_description = "Ships Detected"

    def local_count(self, obj):
        return obj.local_pilots.count()
    local_count.short_description = "Pilots in Local"


@admin.register(ReconShip)
class ReconShipAdmin(admin.ModelAdmin):
    list_display = ["ship_type", "owner_id", "system", "sight_count", "last_seen"]
    list_filter = ["system", "ship_type", "last_seen"]
    search_fields = ["owner_id", "ship_type", "system__name"]
    readonly_fields = ["detected_at", "last_seen"]


@admin.register(ReconShipHistory)
class ReconShipHistoryAdmin(admin.ModelAdmin):
    list_display = ["owner_id", "ship_type", "system_name", "sight_count", "last_seen"]
    list_filter = ["ship_type", "last_seen"]
    search_fields = ["owner_id", "ship_type", "system_name"]
    readonly_fields = ["first_seen", "last_seen"]


@admin.register(ReconLocal)
class ReconLocalAdmin(admin.ModelAdmin):
    list_display = ["pilot_name", "system", "sight_count", "last_seen"]
    list_filter = ["system", "last_seen"]
    search_fields = ["pilot_name", "system__name"]
    readonly_fields = ["detected_at", "last_seen"]
