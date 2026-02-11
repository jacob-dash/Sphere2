"""
Cache warming management command for popular content.
"""
import logging

from django.core.management.base import BaseCommand
from django.core.cache import cache

from anime.schedule import get_cached_schedule

logger = logging.getLogger("anime")


class Command(BaseCommand):
    help = "Warm up caches for popular content"

    def handle(self, *args, **options):
        self.stdout.write("Starting cache warming...")

        # Warm calendar cache
        try:
            get_cached_schedule()
            self.stdout.write(self.style.SUCCESS("✓ Calendar cache warmed"))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"✗ Calendar cache failed: {e}"))

        # Can add more cache warming here for popular users, etc.
        
        self.stdout.write(self.style.SUCCESS("Cache warming completed"))
