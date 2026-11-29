#!/usr/bin/env python
import os
import sys
import django
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'anime_site.settings')
django.setup()

from recon.models import ReconConfig

print("\n=== RECON CONFIG TEST ===\n")

# Test 1: Check if config exists in database
config = ReconConfig.objects.first()
print("1. Database Config:")
print(f"   Exists: {config is not None}")
if config:
    print(f"   - Webhook URL: {config.discord_webhook_url or '(not set)'}")
    print(f"   - Send alerts: {config.send_discord_alerts}")
    print(f"   - High-value only: {config.only_send_high_value_ships}")

print("\n2. Testing API Endpoint:")
try:
    response = requests.get("http://127.0.0.1:8000/recon/api/config/", timeout=5)
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Webhook URL: {data.get('discord_webhook_url') or '(not set)'}")
        print(f"   Send alerts: {data.get('send_discord_alerts')}")
    else:
        print(f"   Error: {response.text[:200]}")
except Exception as e:
    print(f"   Connection Error: {e}")
    print("\n   ⚠️  Is Django running? Start with: python manage.py runserver")

print("\n3. What entityLogServer will fetch:")
print("   (same as #2 above)")

print("\n=== END TEST ===\n")
