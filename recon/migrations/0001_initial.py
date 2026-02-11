# Generated migration for Recon models

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='ReconSystem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=255, unique=True)),
                ('last_scanned', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['-last_scanned'],
            },
        ),
        migrations.CreateModel(
            name='ReconShipHistory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('owner_id', models.CharField(db_index=True, max_length=50)),
                ('ship_type', models.CharField(max_length=255)),
                ('system_name', models.CharField(max_length=255)),
                ('first_seen', models.DateTimeField(auto_now_add=True)),
                ('last_seen', models.DateTimeField(auto_now=True)),
                ('sight_count', models.IntegerField(default=1)),
            ],
            options={
                'verbose_name_plural': 'Recon Ship Histories',
                'ordering': ['-last_seen'],
            },
        ),
        migrations.CreateModel(
            name='ReconShip',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('ship_type', models.CharField(max_length=255)),
                ('owner_id', models.CharField(max_length=50)),
                ('detected_at', models.DateTimeField(auto_now_add=True)),
                ('last_seen', models.DateTimeField(auto_now=True)),
                ('sight_count', models.IntegerField(default=1)),
                ('system', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ships', to='recon.reconsystem')),
            ],
            options={
                'ordering': ['-last_seen'],
            },
        ),
        migrations.AddIndex(
            model_name='reconshiphistory',
            index=models.Index(fields=['owner_id', '-last_seen'], name='recon_recon_owner_i_idx1'),
        ),
        migrations.AddIndex(
            model_name='reconshiphistory',
            index=models.Index(fields=['ship_type'], name='recon_recon_ship_t_idx2'),
        ),
        migrations.AddIndex(
            model_name='reconshiphistory',
            index=models.Index(fields=['-last_seen'], name='recon_recon_last_s_idx3'),
        ),
        migrations.AddIndex(
            model_name='reconship',
            index=models.Index(fields=['system', '-last_seen'], name='recon_recon_system_idx4'),
        ),
        migrations.AddIndex(
            model_name='reconship',
            index=models.Index(fields=['owner_id'], name='recon_recon_owner_i_idx5'),
        ),
        migrations.AddIndex(
            model_name='reconship',
            index=models.Index(fields=['-detected_at'], name='recon_recon_detecte_idx6'),
        ),
    ]
