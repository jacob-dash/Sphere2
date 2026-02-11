# Generated migration for Dossier model

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0013_add_import_source_column'),
    ]

    operations = [
        migrations.CreateModel(
            name='Dossier',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=255, unique=True)),
                ('notes', models.TextField(blank=True, default='')),
                ('tags', models.CharField(blank=True, default='', help_text='Comma-separated tags', max_length=500)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['-updated_at'],
            },
        ),
        migrations.AddIndex(
            model_name='dossier',
            index=models.Index(fields=['name'], name='accounts_dossier_name_idx'),
        ),
        migrations.AddIndex(
            model_name='dossier',
            index=models.Index(fields=['-updated_at'], name='accounts_dossier_updated_idx'),
        ),
        migrations.AddIndex(
            model_name='dossier',
            index=models.Index(fields=['tags'], name='accounts_dossier_tags_idx'),
        ),
    ]
