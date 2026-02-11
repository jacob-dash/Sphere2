from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from accounts.models import Dossier
import random


class Command(BaseCommand):
    help = "Create 100 test dossiers with random data"

    def handle(self, *args, **options):
        first_names = [
            "Agent", "Operative", "Asset", "Subject", "Contact", "Target",
            "Handler", "Informant", "Source", "Liaison", "Witness", "Suspect"
        ]
        
        last_names = [
            "Shadow", "Phoenix", "Cipher", "Vortex", "Specter", "Raven",
            "Nexus", "Phantom", "Sentinel", "Echo", "Titan", "Apex",
            "Storm", "Blaze", "Frost", "Pulse", "Nova", "Atlas"
        ]
        
        tags_pool = [
            "VIP", "Active", "Inactive", "Suspicious", "Verified", "High Priority",
            "Low Priority", "International", "Domestic", "Technical", "Financial",
            "Corporate", "Government", "Criminal", "Witness", "Cooperating"
        ]
        
        sample_notes = [
            "Requires immediate follow-up.",
            "Sources indicate ongoing activity.",
            "Last contact: 2 weeks ago.",
            "Known associates: [REDACTED]",
            "Status: Under surveillance.",
            "Intelligence level: High",
            "Connection to case [REDACTED] confirmed.",
            "Pending verification of background.",
            "High credibility score.",
            "Flagged for pattern matching.",
        ]

        dossiers_to_create = []
        
        for i in range(100):
            name = f"{random.choice(first_names)} {random.choice(last_names)} ({i+1:03d})"
            
            # Random tags (1-3)
            num_tags = random.randint(1, 3)
            selected_tags = ", ".join(random.sample(tags_pool, num_tags))
            
            # Random notes
            notes = "\n".join(random.sample(sample_notes, random.randint(1, 4)))
            
            # Random timestamps (within last 90 days)
            days_ago = random.randint(0, 90)
            created_at = timezone.now() - timedelta(days=days_ago)
            updated_at = created_at + timedelta(days=random.randint(0, 30))
            
            dossier = Dossier(
                name=name,
                notes=notes,
                tags=selected_tags,
                created_at=created_at,
                updated_at=updated_at
            )
            dossiers_to_create.append(dossier)
        
        # Bulk create
        Dossier.objects.bulk_create(dossiers_to_create, ignore_conflicts=True)
        
        self.stdout.write(self.style.SUCCESS(
            f"Successfully created 100 test dossiers"
        ))
