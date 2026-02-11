from django.core.management.base import BaseCommand
from recon.services import cleanup_old_data


class Command(BaseCommand):
    help = 'Clean up old recon data older than N days'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=30,
            help='Delete data older than this many days (default: 30)',
        )

    def handle(self, *args, **options):
        days = options['days']
        cleanup_old_data(days=days)
        self.stdout.write(
            self.style.SUCCESS(f'Successfully cleaned up recon data older than {days} days')
        )
