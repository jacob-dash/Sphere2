# Generated migration for ReconConfig model

from django.db import migrations, models
import recon.models


class Migration(migrations.Migration):

    dependencies = [
        ('recon', '0004_reconlocal_corp_id_reconlocal_corp_name'),
    ]

    operations = [
        migrations.CreateModel(
            name='ReconConfig',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('discord_webhook_url', models.URLField(blank=True, help_text='Discord webhook URL for recon alerts. Get from Server Settings → Integrations → Webhooks', null=True, validators=[recon.models.validate_webhook_url])),
                ('send_discord_alerts', models.BooleanField(default=True, help_text='Enable/disable Discord notifications for new recon data')),
                ('only_send_high_value_ships', models.BooleanField(default=False, help_text='Only alert for certain ship types (requires filtering setup)')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Recon Configuration',
                'verbose_name_plural': 'Recon Configuration',
            },
        ),
    ]
