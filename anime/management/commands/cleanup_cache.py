"""
Management command to clean up old anime cache entries.
"""
import logging
import time

from django.core.management.base import BaseCommand
from django.conf import settings

from anime.models import AnimeScheduleCache

logger = logging.getLogger("anime")


class Command(BaseCommand):
    help = "Clean up old anime cache entries (older than 48 hours)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--hours",
            type=int,
            default=48,
            help="Delete cache entries older than N hours (default: 48)",
        )

    def handle(self, *args, **options):
        hours = options["hours"]
        cutoff_time = int(time.time()) - (hours * 3600)

        deleted_count, _ = AnimeScheduleCache.objects.filter(
            cached_at__lt=cutoff_time
        ).delete()

        logger.info(f"Deleted {deleted_count} old cache entries (older than {hours} hours)")
        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully deleted {deleted_count} old cache entries"
            )
        )
