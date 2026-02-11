import json
from pathlib import Path
from django.core.management.base import BaseCommand
from accounts.models import HashMapping


class Command(BaseCommand):
    help = "Import hash mappings from JSON file"

    def add_arguments(self, parser):
        parser.add_argument(
            "json_file",
            type=str,
            help="Path to JSON file containing hash mappings",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Clear existing hash mappings before import",
        )

    def handle(self, *args, **options):
        json_file = Path(options["json_file"])
        
        if not json_file.exists():
            self.stdout.write(self.style.ERROR(f"File not found: {json_file}"))
            return
        
        # Clear existing data if requested
        if options["clear"]:
            count = HashMapping.objects.count()
            HashMapping.objects.all().delete()
            self.stdout.write(
                self.style.WARNING(f"Cleared {count} existing hash mappings")
            )
        
        # Load JSON file
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            self.stdout.write(self.style.ERROR(f"Invalid JSON: {e}"))
            return
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error reading file: {e}"))
            return
        
        # Import hash mappings using bulk operations
        mappings_to_create = []
        
        for hash_value, display_names in data.items():
            if not isinstance(display_names, list):
                display_names = [display_names]
            
            for display_name in display_names:
                display_name = display_name.strip()
                if not display_name:
                    continue
                
                mappings_to_create.append({
                    'hash_value': hash_value,
                    'display_name': display_name,
                    'source_file': json_file.name
                })
        
        self.stdout.write(f"Processing {len(mappings_to_create)} mappings...")
        
        # Get existing mappings to avoid duplicates
        existing_pairs = set(
            HashMapping.objects.values_list('hash_value', 'display_name')
        )
        
        # Filter out duplicates
        new_mappings = [
            HashMapping(
                hash_value=m['hash_value'],
                display_name=m['display_name'],
                source_file=m['source_file']
            )
            for m in mappings_to_create
            if (m['hash_value'], m['display_name']) not in existing_pairs
        ]
        
        created_count = 0
        skipped_count = len(mappings_to_create) - len(new_mappings)
        
        # Bulk create in chunks for very large files
        chunk_size = 5000
        for i in range(0, len(new_mappings), chunk_size):
            chunk = new_mappings[i:i + chunk_size]
            HashMapping.objects.bulk_create(chunk, ignore_conflicts=True)
            created_count += len(chunk)
            self.stdout.write(f"  Created {created_count}/{len(new_mappings)} mappings...")
        
        updated_count = 0
        
        self.stdout.write(
            self.style.SUCCESS(
                f"\n✓ Import complete!\n"
                f"  Created: {created_count}\n"
                f"  Updated: {updated_count}\n"
                f"  Skipped: {skipped_count}\n"
                f"  Total hashes: {len(data)}"
            )
        )
