from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from accounts.models import Agent
import random


class Command(BaseCommand):
    help = "Generate fake agent data for testing pagination"

    def add_arguments(self, parser):
        parser.add_argument(
            'count',
            nargs='?',
            type=int,
            default=100,
            help='Number of fake agents to generate (default: 100)'
        )

    def handle(self, *args, **options):
        count = options['count']
        
        # Get or create users to assign as handlers
        users = User.objects.all()
        if not users.exists():
            self.stdout.write(self.style.WARNING("No users exist. Creating a test user..."))
            user = User.objects.create_user('testuser', 'test@example.com', 'testpass123')
            users = [user]
        else:
            users = list(users)

        # Agent names pool
        agent_prefixes = ['Agent', 'Handler', 'Relay', 'Proxy', 'Node', 'Service', 'Worker', 'Monitor']
        agent_suffixes = list(range(1001, 1100))
        
        # Groups pool
        groups = ['PH', 'INIT', 'CORE', 'BETA', 'TEST', 'PROD', 'DEV', 'STAGING']
        
        # Discord names pool
        discord_names = []
        for i in range(200):
            discord_names.append(f"Agent{i:04d}")
            discord_names.append(f"Handler_{i:04d}")
            discord_names.append(f"Relay_{i:04d}")
            discord_names.append(f"Agent-{chr(65 + (i % 26))}{i % 100:02d}")
        
        # Sample notes
        notes_pool = [
            "Active relay node for distribution",
            "Primary handler for content verification",
            "Secondary backup relay",
            "Testing and quality assurance agent",
            "High priority content processor",
            "Monitoring and logging service",
            "Data aggregation node",
            "Request routing handler",
            "Cache management service",
            "Load balancing agent",
            "",  # Some with no notes
        ]
        
        created_count = 0
        batch_size = 50
        agents_to_create = []

        for i in range(count):
            name = f"{random.choice(agent_prefixes)}-{random.choice(agent_suffixes)}"
            handler_user = random.choice(users) if random.random() > 0.3 else None
            created_by = random.choice(users)
            
            # Random timezones (1-3 selected)
            timezones = random.sample(['USTZ', 'EUTZ', 'CNTZ', 'RUTZ'], k=random.randint(1, 3))
            agent_timezones = ','.join(timezones)
            
            # Assigned group
            assigned_group = ','.join(random.sample(groups, k=random.randint(1, 3)))
            
            agent = Agent(
                name=name,
                handler_user=handler_user,
                assigned_agent_group=assigned_group,
                agent_timezones=agent_timezones,
                relay_identifier=f"RELAY-{random.randint(100000, 999999)}",
                discord_name=random.choice(discord_names),
                notes=random.choice(notes_pool),
                relay_status=random.choice(['active', 'inactive', 'unknown']),
                status=random.choice(['active', 'inactive', 'unknown']),
                created_by=created_by,
            )
            agents_to_create.append(agent)
            
            # Bulk create in batches
            if len(agents_to_create) >= batch_size:
                Agent.objects.bulk_create(agents_to_create)
                created_count += len(agents_to_create)
                self.stdout.write(f"Created {created_count}/{count} agents...")
                agents_to_create = []
        
        # Create remaining agents
        if agents_to_create:
            Agent.objects.bulk_create(agents_to_create)
            created_count += len(agents_to_create)
        
        self.stdout.write(
            self.style.SUCCESS(f"✓ Successfully generated {created_count} fake agents!")
        )
