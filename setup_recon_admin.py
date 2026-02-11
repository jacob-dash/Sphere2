#!/usr/bin/env python
"""
Quick script to set up admin access for Recon configuration
Run: python setup_recon_admin.py
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'anime_site.settings')
django.setup()

from django.contrib.auth.models import User
from recon.models import ReconConfig

print("\n" + "="*60)
print("RECON DISCORD CONFIGURATION SETUP")
print("="*60 + "\n")

# Check for existing superusers
superusers = User.objects.filter(is_superuser=True)

if superusers.exists():
    print("✓ Superuser(s) found:")
    for su in superusers:
        print(f"  - {su.username}")
    print("\n→ You can log in at http://127.0.0.1:8000/admin/")
else:
    print("✗ No superuser found. Creating one...\n")
    
    username = input("Enter username: ").strip()
    if User.objects.filter(username=username).exists():
        print(f"✗ User '{username}' already exists!")
        exit(1)
    
    email = input("Enter email: ").strip()
    password = input("Enter password: ").strip()
    
    user = User.objects.create_superuser(username=username, email=email, password=password)
    print(f"\n✓ Superuser '{username}' created successfully!")

# Ensure ReconConfig exists
config, created = ReconConfig.objects.get_or_create(pk=1)
if created:
    print("✓ ReconConfig record created")
else:
    print("✓ ReconConfig record already exists")

print("\n" + "="*60)
print("NEXT STEPS:")
print("="*60)
print("1. Start Django: python manage.py runserver")
print("2. Go to: http://127.0.0.1:8000/admin/")
print("3. Log in with your superuser credentials")
print("4. Navigate to: Recon > Recon Configuration")
print("5. Add your Discord webhook URL")
print("6. Check 'Send Discord Alerts'")
print("7. Save and you're done!")
print("="*60 + "\n")
