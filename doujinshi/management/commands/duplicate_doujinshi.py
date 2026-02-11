from django.core.management.base import BaseCommand
from doujinshi.models import Doujinshi


class Command(BaseCommand):
    help = 'Duplicate a doujinshi multiple times for testing'

    def add_arguments(self, parser):
        parser.add_argument('source_id', type=int, help='ID of doujinshi to duplicate')
        parser.add_argument('count', type=int, default=50, nargs='?', help='Number of copies to create')

    def handle(self, *args, **options):
        source_id = options['source_id']
        count = options['count']
        
        try:
            source = Doujinshi.objects.get(id=source_id)
        except Doujinshi.DoesNotExist:
            self.stdout.write(self.style.ERROR(f'Doujinshi with ID {source_id} not found'))
            return
        
        # Get the max ID to continue from
        max_id = Doujinshi.objects.all().order_by('-id').first().id
        
        created = 0
        for i in range(count):
            new_id = max_id + i + 1
            
            # Create duplicate
            Doujinshi.objects.create(
                id=new_id,
                title=f"{source.title} (Copy {i+1})",
                title_japanese=source.title_japanese,
                pages=source.pages,
                cover_url=source.cover_url,
                thumbnail_url=source.thumbnail_url,
                artists=source.artists,
                tags=source.tags,
                parodies=source.parodies,
                characters=source.characters,
                groups=source.groups,
                upload_date=source.upload_date,
                is_local=source.is_local,
                local_file=source.local_file,
            )
            created += 1
        
        self.stdout.write(self.style.SUCCESS(f'Successfully created {created} copies of doujinshi {source_id}'))
