from django.core.management.base import BaseCommand
from django.utils import timezone
from doujinshi.models import Doujinshi
from doujinshi.services import DoujinshiService
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Import doujinshi from nhentai API. Usage: python manage.py import_doujinshi --pages 5 --query "tag:5"'

    def add_arguments(self, parser):
        parser.add_argument(
            '--pages',
            type=int,
            default=1,
            help='Number of pages to import (default: 1)'
        )
        parser.add_argument(
            '--query',
            type=str,
            default='',
            help='Search query (e.g., "tag:5" for specific tag, empty for recent)'
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Force update existing doujinshi'
        )

    def handle(self, *args, **options):
        pages = options['pages']
        query = options['query']
        force = options['force']

        total_imported = 0
        total_skipped = 0
        total_errors = 0

        for page_num in range(1, pages + 1):
            self.stdout.write(f"Fetching page {page_num}...")

            try:
                if query:
                    results = DoujinshiService.search_doujinshi(query, page_num)
                else:
                    results = DoujinshiService.get_recent_doujinshi(page_num)

                doujinshi_list = results.get('result', [])

                if not doujinshi_list:
                    self.stdout.write(self.style.WARNING(f"No results on page {page_num}"))
                    break

                for item in doujinshi_list:
                    try:
                        metadata = DoujinshiService.parse_doujinshi_metadata(item)
                        if not metadata:
                            total_errors += 1
                            continue

                        doujinshi_id = metadata['id']
                        
                        # Check if already exists
                        existing = Doujinshi.objects.filter(id=doujinshi_id).exists()
                        if existing and not force:
                            total_skipped += 1
                            continue

                        # Create or update
                        obj, created = Doujinshi.objects.update_or_create(
                            id=doujinshi_id,
                            defaults={
                                'title': metadata['title'],
                                'title_japanese': metadata.get('title_japanese', ''),
                                'pages': metadata['pages'],
                                'cover_url': metadata.get('cover_url', ''),
                                'thumbnail_url': metadata.get('thumbnail_url', ''),
                                'artists': metadata.get('artists', []),
                                'tags': metadata.get('tags', []),
                                'parodies': metadata.get('parodies', []),
                                'characters': metadata.get('characters', []),
                                'groups': metadata.get('groups', []),
                                'num_favorites': metadata.get('num_favorites', 0),
                                'upload_date': metadata.get('upload_date'),
                            }
                        )

                        if created:
                            total_imported += 1
                            self.stdout.write(self.style.SUCCESS(f"✓ Imported: {metadata['title'][:50]}"))
                        else:
                            total_skipped += 1
                            self.stdout.write(f"↻ Updated: {metadata['title'][:50]}")

                    except Exception as e:
                        total_errors += 1
                        logger.error(f"Error importing doujinshi: {e}")
                        self.stdout.write(self.style.ERROR(f"✗ Error: {str(e)[:50]}"))

            except Exception as e:
                total_errors += 1
                logger.error(f"Error fetching page {page_num}: {e}")
                self.stdout.write(self.style.ERROR(f"Failed to fetch page {page_num}: {e}"))

        self.stdout.write(self.style.SUCCESS(
            f"\n✓ Import complete!\n"
            f"  Imported: {total_imported}\n"
            f"  Skipped: {total_skipped}\n"
            f"  Errors: {total_errors}"
        ))
