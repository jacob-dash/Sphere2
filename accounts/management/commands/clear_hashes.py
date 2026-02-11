from django.core.management.base import BaseCommand
from accounts.models import HashMapping


class Command(BaseCommand):
    help = "Clear all hash mappings from the database"

    def add_arguments(self, parser):
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Confirm deletion without prompt",
        )

    def handle(self, *args, **options):
        if not options["yes"]:
            self.stdout.write(self.style.WARNING(
                "This will delete ALL hash mappings. Run with --yes to confirm."
            ))
            return

        deleted, _ = HashMapping.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(
            f"Deleted {deleted} hash mapping records."
        ))
