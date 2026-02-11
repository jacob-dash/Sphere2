#!/usr/bin/env python
"""
Test script to simulate entityLogServer fetching and sending to Discord
"""
import requests
import json
from datetime import datetime

DJANGO_BASE_URL = "http://127.0.0.1:8000"

def get_discord_config():
    """Fetch Discord webhook from Django ReconConfig"""
    try:
        url = f"{DJANGO_BASE_URL}/recon/api/config/"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"✓ Fetched Discord config: alerts={data.get('send_discord_alerts')}, has_webhook={bool(data.get('discord_webhook_url'))}")
            return data
        else:
            print(f"✗ Could not fetch Discord config: {response.status_code}")
            return None
    except Exception as e:
        print(f"✗ Error fetching Discord config: {e}")
        return None

def send_to_discord(system_name, webhook_url):
    """Send test Discord message"""
    embed = {
        "title": f"🛰️ Recon Alert: {system_name}",
        "description": f"System scanned at {datetime.utcnow().strftime('%H:%M:%S UTC')}",
        "color": 5814783,
        "timestamp": datetime.utcnow().isoformat(),
        "fields": [
            {
                "name": "🚀 Ships Detected (4 total)",
                "value": "Epithal x1\nNyx x1\nFalcon x1\nHelios x1",
                "inline": False
            },
            {
                "name": "👥 Pilots in Local (2)",
                "value": "Test Corp (Test Alliance)\nAnother Corp (Test)",
                "inline": False
            }
        ],
        "footer": {"text": "AnimeTool Recon System"}
    }
    
    payload = {"embeds": [embed]}
    
    try:
        response = requests.post(webhook_url, json=payload, timeout=5)
        if response.status_code == 204:
            print(f"✓ Discord: Message sent successfully!")
            return True
        else:
            print(f"✗ Discord: Status {response.status_code}")
            print(f"  Response: {response.text[:200]}")
            return False
    except Exception as e:
        print(f"✗ Discord Error: {e}")
        return False

print("\n=== TEST: entityLogServer Discord Config ===\n")

# Step 1: Fetch config
print("Step 1: Fetching config from Django...")
config = get_discord_config()

if not config:
    print("\n✗ FAILED: Could not fetch config")
    print("\nMake sure Django is running: python manage.py runserver")
    exit(1)

# Step 2: Check if alerts enabled
print(f"\nStep 2: Checking if alerts enabled...")
if not config.get('send_discord_alerts'):
    print("✗ Discord alerts are DISABLED in admin panel")
    exit(1)
print("✓ Discord alerts are ENABLED")

# Step 3: Check if webhook configured
print(f"\nStep 3: Checking if webhook configured...")
webhook_url = config.get('discord_webhook_url')
if not webhook_url:
    print("✗ Discord webhook NOT configured in admin panel")
    exit(1)
print(f"✓ Webhook configured")

# Step 4: Send test message
print(f"\nStep 4: Sending test message to Discord...")
success = send_to_discord("TEST SYSTEM", webhook_url)

if success:
    print("\n✓✓✓ SUCCESS! Discord integration is working! ✓✓✓")
    print("\nNext: Run entityLogServer-django.py normally")
    print("It will now fetch config from database instead of hardcoded URL")
else:
    print("\n✗ Failed to send to Discord")
    print("Check if webhook URL is valid")

print("\n=== END TEST ===\n")
