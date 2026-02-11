# Generated manually

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0007_agent'),
    ]

    operations = [
        migrations.AlterField(
            model_name='agent',
            name='last_updated',
            field=models.DateTimeField(auto_now=True),
        ),
    ]
