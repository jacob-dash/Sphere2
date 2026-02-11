# Generated migration for discord_message_id field

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('recon', '0005_reconconfig'),
    ]

    operations = [
        migrations.AddField(
            model_name='reconconfig',
            name='discord_message_id',
            field=models.CharField(blank=True, help_text='Last posted Discord message ID (used for editing instead of creating new messages)', max_length=255, null=True),
        ),
    ]
