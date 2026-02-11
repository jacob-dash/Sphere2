"""
EVE Entity Log Receiver - Routes data to both Django and Discord
Replaces the original entityLogServer-example.py
"""
import requests
import json
from flask import Flask, request
from datetime import datetime
import os
from dotenv import load_dotenv
import sys

load_dotenv()

app = Flask(__name__)

# Configuration
DJANGO_BASE_URL = os.getenv("DJANGO_BASE_URL", "http://127.0.0.1:8000")

# In-memory cache for Discord config (reduces API calls during high frequency scans)
DISCORD_CONFIG_CACHE = None
DISCORD_CONFIG_CACHE_TIME = None
CACHE_TTL = 30  # Cache config for 30 seconds

# Local pilots cache (per system) so Discord can render latest locals even if not sent with ship payload
LOCAL_PILOTS_CACHE = {}
LOCAL_PILOTS_CACHE_TTL = 15  # seconds
LOCAL_PILOTS_COUNT_CACHE = {}  # {system_name: (timestamp, count)}

# Rate limit tracking
LAST_DJANGO_REQUEST_TIME = None
MIN_REQUEST_INTERVAL = 0.5  # Minimum 500ms between Django requests to avoid rate limiting

print(f"📡 Entity Log Server Starting...")
print(f"Django Backend: {DJANGO_BASE_URL}")
print(f"Receiving on: http://127.0.0.1:8001")


def get_discord_config():
    """
    Fetch Discord webhook from Django ReconConfig (with caching to reduce requests)
    """
    global DISCORD_CONFIG_CACHE, DISCORD_CONFIG_CACHE_TIME
    import time
    
    # Return cached config if still valid (30 second TTL)
    if DISCORD_CONFIG_CACHE is not None and DISCORD_CONFIG_CACHE_TIME is not None:
        if time.time() - DISCORD_CONFIG_CACHE_TIME < CACHE_TTL:
            return DISCORD_CONFIG_CACHE
    
    try:
        url = f"{DJANGO_BASE_URL}/recon/api/config/"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            # Update cache
            DISCORD_CONFIG_CACHE = data
            DISCORD_CONFIG_CACHE_TIME = time.time()
            print(f"✓ Discord config (cached): alerts={data.get('send_discord_alerts')}, webhook={bool(data.get('discord_webhook_url'))}")
            return data
        elif response.status_code == 429:
            # Rate limited - return cached config if available
            print(f"⚠️  Rate limited (429) on config, using cached")
            return DISCORD_CONFIG_CACHE  # Return cache even if expired
        else:
            print(f"⚠️  Could not fetch Discord config: HTTP {response.status_code}")
            return DISCORD_CONFIG_CACHE  # Return cache if available
    except Exception as e:
        print(f"⚠️  Error fetching Discord config: {e}")
        return DISCORD_CONFIG_CACHE  # Return cache if available


def get_local_pilots_from_django(system_name):
    """Fetch current local pilots from Django by system name (cached)."""
    import time

    if not system_name:
        return []

    cache_entry = LOCAL_PILOTS_CACHE.get(system_name)
    if cache_entry:
        cached_time, cached_locals = cache_entry
        if time.time() - cached_time < LOCAL_PILOTS_CACHE_TTL:
            return cached_locals

    try:
        url = f"{DJANGO_BASE_URL}/recon/api/system-by-name/"
        response = requests.get(url, params={"name": system_name}, timeout=5)
        if response.status_code == 200:
            data = response.json() or {}
            locals_list = data.get("local_pilots") or []
            LOCAL_PILOTS_CACHE[system_name] = (time.time(), locals_list)
            return locals_list
        return []
    except Exception:
        return []


def get_local_pilot_count_from_cache(system_name):
    """Return most recent local pilot count from cache (no expiration - persists until replaced)."""
    if not system_name:
        return None

    cache_entry = LOCAL_PILOTS_COUNT_CACHE.get(system_name)
    if not cache_entry:
        return None

    cached_time, count = cache_entry
    # Return count regardless of age - we want to show last known count
    return count


def send_to_django(system_name, ship_list):
    """
    Send recon data to Django backend for live storage
    Implements exponential backoff for rate limiting
    """
    global LAST_DJANGO_REQUEST_TIME
    import time
    
    # Rate limiting: enforce minimum interval between requests
    if LAST_DJANGO_REQUEST_TIME is not None:
        elapsed = time.time() - LAST_DJANGO_REQUEST_TIME
        if elapsed < MIN_REQUEST_INTERVAL:
            sleep_time = MIN_REQUEST_INTERVAL - elapsed
            time.sleep(sleep_time)
    
    try:
        url = f"{DJANGO_BASE_URL}/recon/api/ingest/"
        payload = {
            "system_name": system_name,
            "ship_list": ship_list,
        }
        
        # Retry with exponential backoff on rate limit
        max_retries = 2
        for attempt in range(max_retries):
            LAST_DJANGO_REQUEST_TIME = time.time()
            response = requests.post(url, json=payload, timeout=10)
            if response.status_code in [200, 201]:
                print(f"✓ Django: Saved recon data for {system_name}")
                return True
            elif response.status_code == 429:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential: 1s, 2s, etc
                    print(f"⚠️  Rate limited (429), retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    print(f"✗ Django: Rate limited after {max_retries} attempts")
                    return False
            else:
                print(f"✗ Django: Status {response.status_code} - {response.text[:100]}")
                return False
    except Exception as e:
        print(f"✗ Django: Error - {e}")
        return False


def send_local_to_django(system_name, pilot_list):
    """
    Send local pilot data to Django backend for live storage
    Implements exponential backoff for rate limiting
    """
    global LAST_DJANGO_REQUEST_TIME
    import time
    
    # Rate limiting: enforce minimum interval between requests
    if LAST_DJANGO_REQUEST_TIME is not None:
        elapsed = time.time() - LAST_DJANGO_REQUEST_TIME
        if elapsed < MIN_REQUEST_INTERVAL:
            sleep_time = MIN_REQUEST_INTERVAL - elapsed
            time.sleep(sleep_time)
    
    try:
        url = f"{DJANGO_BASE_URL}/recon/api/ingest-local/"
        payload = {
            "system_name": system_name,
            "pilot_list": pilot_list,
        }
        
        # Retry with exponential backoff on rate limit
        max_retries = 2
        for attempt in range(max_retries):
            LAST_DJANGO_REQUEST_TIME = time.time()
            response = requests.post(url, json=payload, timeout=15)  # Increased timeout to 15s for ESI enrichment
            if response.status_code in [200, 201]:
                print(f"✓ Django: Saved local pilot data for {system_name}")
                return True
            elif response.status_code == 429:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential: 1s, 2s, etc
                    print(f"⚠️  Rate limited (429), retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    print(f"✗ Django: Rate limited after {max_retries} attempts")
                    return False
            else:
                print(f"✗ Django: Status {response.status_code} - {response.text[:100]}")
                return False
    except Exception as e:
        print(f"✗ Django: Error - {e}")
        return False


def send_to_discord(system_name, ship_data, local_data=""):
    """
    Send reconnaissance data to Discord webhook (using config from Django)
    Only sends if webhook is configured and alerts are enabled
    Edits existing message instead of creating new ones to avoid spam
    """
    # Get Discord config from Django
    config = get_discord_config()
    
    # Check if alerts are enabled
    if not config or not config.get('send_discord_alerts'):
        return False
    
    # Check if webhook is configured
    webhook_url = config.get('discord_webhook_url')
    if not webhook_url:
        print("⚠️  Discord webhook not configured in admin panel")
        return False
    
    message_id = config.get('discord_message_id')
    
    # Parse ship data
    ships = []
    if ship_data:
        ship_entries = [s for s in ship_data.split('<br>') if s.strip()]
        for entry in ship_entries:
            if ';' in entry:
                parts = entry.split(';')
                if len(parts) >= 2:
                    ship_type = parts[0].replace('_', ' ')
                    owner_id = parts[1].strip()
                    ships.append({
                        'type': ship_type,
                        'owner_id': owner_id
                    })
    
    # Parse local data (if provided). If not, fetch current locals from Django.
    locals_list = []
    local_count_override = None
    if local_data:
        local_entries = [l for l in local_data.split('<br>') if l.strip()]
        for entry in local_entries:
            if entry.strip():
                parts = entry.split(';')
                if len(parts) >= 3:
                    locals_list.append({
                        'char_id': parts[0].strip(),
                        'corp': parts[1].strip(),
                        'alliance': parts[2].strip()
                    })
    else:
        django_locals = get_local_pilots_from_django(system_name)
        for pilot in django_locals:
            locals_list.append({
                'char_id': pilot.get('character_id') or '',
                'corp': pilot.get('corp_name') or 'Unknown Corp',
                'alliance': pilot.get('alliance_name') or 'No Alliance'
            })
        if not locals_list:
            local_count_override = get_local_pilot_count_from_cache(system_name)
    
    # Build polished Discord embed
    embed = {
        "title": f"Recon: {system_name}",
        "color": 5814783,  # EVE Blue
        "timestamp": datetime.utcnow().isoformat(),
        "fields": []
    }
    
    # Add ships field - count by type
    if ships:
        ship_count = {}
        for ship in ships:
            ship_type = ship['type']
            ship_count[ship_type] = ship_count.get(ship_type, 0) + 1
        
        # Format: highest count first
        sorted_ships = sorted(ship_count.items(), key=lambda x: x[1], reverse=True)
        ship_text = ""
        for ship_type, count in sorted_ships[:15]:
            ship_text += f"**{ship_type}** x{count}\n"
        
        if len(sorted_ships) > 15:
            ship_text += f"\n*...and {len(sorted_ships) - 15} more types*"
        
        embed["fields"].append({
            "name": f"Ships Detected ({len(ships)} total)",
            "value": ship_text,
            "inline": False
        })
    else:
        embed["fields"].append({
            "name": "Ships Detected",
            "value": "None",
            "inline": False
        })
    
    # Add local pilots field
    local_count = local_count_override if local_count_override is not None else len(locals_list)
    if locals_list:
        local_text = ""
        for i, pilot in enumerate(locals_list[:20]):
            local_text += f"`{pilot['corp']}` ({pilot['alliance']})\n"
        
        if len(locals_list) > 20:
            local_text += f"\n*...and {len(locals_list) - 20} more pilots*"
        
        embed["fields"].append({
            "name": f"Pilots in Local ({local_count})",
            "value": local_text if local_text else "None",
            "inline": False
        })
    else:
        if local_count_override is not None:
            embed["fields"].append({
                "name": f"Pilots in Local ({local_count})",
                "value": "Count only",
                "inline": False
            })
        else:
            embed["fields"].append({
                "name": "Pilots in Local",
                "value": "Clear",
                "inline": False
            })
    
    # Add footer
    embed["footer"] = {
        "text": "AnimeTool Recon System"
    }
    
    # Send or edit message
    payload = {
        "embeds": [embed]
    }
    
    try:
        if message_id:
            # Try to edit existing message
            edit_url = f"{webhook_url}/messages/{message_id}"
            response = requests.patch(edit_url, json=payload, timeout=5)
            
            if response.status_code == 200:
                print(f"✓ Discord: Updated message for {system_name}")
                return True
            elif response.status_code == 404:
                # Message was deleted, post a new one
                print(f"⚠️  Discord: Previous message was deleted, posting new one")
                message_id = None
            else:
                print(f"✗ Discord Edit: Status {response.status_code}")
                return False
        
        # Create new message if no existing message or old one was deleted
        if not message_id:
            # Add wait=true to get message object back in response
            response = requests.post(f"{webhook_url}?wait=true", json=payload, timeout=5)
            
            if response.status_code in [200, 204]:
                print(f"✓ Discord: Posted new message for {system_name}")
                
                # Extract message ID from response
                try:
                    if response.status_code == 200 and response.text:
                        # With wait=true, we get JSON response
                        data = response.json()
                        new_message_id = data.get('id')
                        if new_message_id:
                            print(f"  Message ID: {new_message_id}")
                            # Save message ID for future edits
                            save_message_id(new_message_id)
                            return True
                    elif response.status_code == 204:
                        # Should not happen with wait=true, but handle it
                        print(f"⚠️  No message ID returned, will create new message next time")
                        return True
                except Exception as e:
                    print(f"⚠️  Could not extract message ID: {e}")
                    return True
                
                return True
            else:
                print(f"✗ Discord: Status {response.status_code} - {response.text[:100]}")
                return False
                
    except Exception as e:
        print(f"✗ Discord: Error - {e}")
        return False


def save_message_id(message_id):
    """Save Discord message ID to Django for future edits"""
    try:
        url = f"{DJANGO_BASE_URL}/recon/api/update-message-id/"
        payload = {"message_id": message_id}
        response = requests.post(url, json=payload, timeout=5)
        if response.status_code == 200:
            print(f"✓ Saved Discord message ID for future edits")
            return True
    except Exception as e:
        print(f"⚠️  Could not save message ID: {e}")
    return False


@app.route('/', methods=['GET'])
def recon_data():
    """
    Main endpoint - receives data from EVE script via query parameters
    Format: http://127.0.0.1:8001?name=SYSTEM&ship_list=ShipType;OwnerID<br>...
    """
    system_name = request.args.get('name', '').strip()
    ship_list = request.args.get('ship_list', '').strip()
    local_list = request.args.get('local_list', '').strip()
    
    if not system_name:
        return "ERROR: Missing 'name' parameter", 400
    
    print(f"\n📨 Received: {system_name} | Ships: {len(ship_list)} chars | Local: {len(local_list)} chars")
    
    # Send to Django backend
    django_ok = send_to_django(system_name, ship_list)
    
    # Send to Discord
    discord_ok = send_to_discord(system_name, ship_list, local_list)
    
    if django_ok or discord_ok:
        return "OK", 200
    else:
        return "PARTIAL", 206  # Partial content - one destination failed


@app.route('/recon/api/ingest-local/', methods=['GET'])
def ingest_local():
    """
    Endpoint to receive local pilot data from logLocal.iss script
    Format: http://127.0.0.1:8001/recon/api/ingest-local/?name=SYSTEM&pilot_list=CharID<br>...
    """
    system_name = request.args.get('name', '').strip()
    pilot_list = request.args.get('pilot_list', '').strip()
    
    if not system_name or not pilot_list:
        return "ERROR: Missing 'name' or 'pilot_list' parameter", 400
    
    print(f"\n📨 Received Local: {system_name} | Pilots: {len(pilot_list)} chars")

    # Cache local pilot count for Discord fallback (only if > 0 to preserve last known count)
    import time
    pilot_count = len([p for p in pilot_list.split('<br>') if p.strip()])
    if pilot_count > 0:
        LOCAL_PILOTS_COUNT_CACHE[system_name] = (time.time(), pilot_count)
    
    # Send to Django backend
    django_ok = send_local_to_django(system_name, pilot_list)
    
    if django_ok:
        return "OK", 200
    else:
        return "ERROR", 500


@app.route('/test', methods=['GET'])
def test():
    """
    Test endpoint to verify both Django and Discord are working
    """
    test_system = "Test System"
    test_ships = "Rattlesnake;12345<br>Astero;67890<br>Coercer;11111"
    test_locals = "123456789;Test Corp;987654321<br>234567890;Another Corp;876543210"
    
    print("\n🧪 Running test...")
    send_to_django(test_system, test_ships)
    send_to_discord(test_system, test_ships, test_locals)
    
    return "Test messages sent!", 200


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return {"status": "ok", "service": "entity-log-receiver"}, 200


if __name__ == '__main__':
    print("\n" + "="*60)
    print("⚡ Entity Log Receiver Server")
    print("="*60)
    print(f"Listening on: http://127.0.0.1:8001")
    print(f"Django integration: {DJANGO_BASE_URL}")
    print(f"Discord webhook: Configured")
    print("\nEndpoints:")
    print("  GET  / (main data receiver - entityLog.iss)")
    print("  GET  /recon/api/ingest-local/ (local pilot receiver - logLocal.iss)")
    print("  GET  /test (send test data)")
    print("  GET  /health (health check)")
    print("="*60 + "\n")
    
    app.run(host='127.0.0.1', port=8001, debug=False)
