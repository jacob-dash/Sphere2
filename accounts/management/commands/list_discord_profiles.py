from django.core.management.base import BaseCommand
from accounts.models import DiscordProfile

class Command(BaseCommand):
    help = 'List all DiscordProfile objects for debugging.'

    def handle(self, *args, **options):
        profiles = DiscordProfile.objects.all()
        if not profiles:
            self.stdout.write(self.style.WARNING('No DiscordProfile objects found.'))
        for profile in profiles:
            self.stdout.write(f"User: {profile.user} | Discord ID: {profile.discord_id} | Username: {profile.discord_username}")