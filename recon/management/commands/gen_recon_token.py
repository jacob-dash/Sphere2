from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token

User = get_user_model()


class Command(BaseCommand):
    help = 'Generate API token for recon access'

    def add_arguments(self, parser):
        parser.add_argument(
            'username',
            type=str,
            help='Username to generate token for'
        )
        parser.add_argument(
            '--create',
            action='store_true',
            help='Create user if it does not exist'
        )

    def handle(self, *args, **options):
        username = options['username']
        create = options['create']
        
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            if create:
                user = User.objects.create_user(
                    username=username,
                    password='change-me-in-production'
                )
                self.stdout.write(
                    self.style.SUCCESS(f'✓ Created user: {username}')
                )
            else:
                self.stdout.write(
                    self.style.ERROR(f'✗ User not found: {username}')
                )
                return
        
        # Create or get token
        token, created = Token.objects.get_or_create(user=user)
        
        self.stdout.write(
            self.style.SUCCESS(f'\n✓ Token for {username}:')
        )
        self.stdout.write(self.style.SUCCESS(f'  {token.key}\n'))
        self.stdout.write(
            'Use this token for API authentication:\n'
            'Authorization: Token {token}\n'
        )
