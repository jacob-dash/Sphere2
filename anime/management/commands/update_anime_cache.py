from django.core.management.base import BaseCommand

from anime.schedule import update_cache


class Command(BaseCommand):
    help = "Update anime schedule cache from AniList API"

    def handle(self, *args, **options):
        try:
            self.stdout.write("Updating anime schedule cache...")
            update_cache()
            self.stdout.write(self.style.SUCCESS("Cache updated successfully"))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"Failed to update cache: {exc}"))
