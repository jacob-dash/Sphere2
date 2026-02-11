# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0009_agent_handler_user'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='agent',
            name='handler',
        ),
        migrations.AddField(
            model_name='agent',
            name='notes',
            field=models.TextField(blank=True, default=''),
        ),
    ]
