from django.core.management.base import BaseCommand, CommandError
from relay.models import RelayInstance


class Command(BaseCommand):
    help = 'Clone a relay instance multiple times for testing'

    def add_arguments(self, parser):
        parser.add_argument(
            'source_id',
            type=int,
            help='ID of the relay instance to clone'
        )
        parser.add_argument(
            'count',
            type=int,
            help='Number of clones to create'
        )
        parser.add_argument(
            '--start-index',
            type=int,
            default=1,
            help='Starting index for naming (default: 1)'
        )

    def handle(self, *args, **options):
        source_id = options['source_id']
        count = options['count']
        start_index = options['start_index']

        try:
            source = RelayInstance.objects.get(id=source_id)
        except RelayInstance.DoesNotExist:
            raise CommandError(f'Relay instance with ID {source_id} does not exist')

        self.stdout.write(
            self.style.WARNING(
                f'Cloning relay "{source.name}" ({count} times, starting from index {start_index})'
            )
        )

        created = []
        for i in range(count):
            index = start_index + i
            new_name = f"{source.name} Clone {index}"

            # Check if name already exists
            existing_count = RelayInstance.objects.filter(name__startswith=new_name).count()
            if existing_count > 0:
                new_name = f"{source.name} Clone {index} v{existing_count + 1}"

            clone = RelayInstance(
                name=new_name,
                description=source.description,
                token=source.token,
                system_webhook=source.system_webhook,
                event_webhook=source.event_webhook,
                created_by=source.created_by,
                status='stopped'  # Start as stopped
            )
            clone.save()
            created.append(clone)

            if (i + 1) % 10 == 0:
                self.stdout.write(f"  Created {i + 1}/{count}...")

        self.stdout.write(
            self.style.SUCCESS(f'Successfully created {len(created)} relay instances!')
        )
        self.stdout.write(f'New relay IDs: {source_id + 1} to {source_id + count}')
        self.stdout.write('\nCreated instances:')
        for relay in created:
            self.stdout.write(f'  - ID {relay.id}: {relay.name}')
