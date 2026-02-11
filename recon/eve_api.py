"""EVE ESI API integration for character/corp/alliance name resolution"""
import requests
from django.core.cache import cache
from functools import lru_cache
import logging

logger = logging.getLogger(__name__)

ESI_BASE = "https://esi.evetech.net/latest"
CACHE_TIMEOUT = 86400  # 24 hours
UNKNOWN_CACHE_TIMEOUT = 3600  # 1 hour for failed lookups
REQUEST_HEADERS = {
    "User-Agent": "AnimeTool-Recon/1.0",
    "Accept": "application/json",
}
ESI_BULK_LIMIT = 1000


def _cache_key(id_val):
    return f"eve_name_{id_val}"


def _cache_set(id_val, name_data, timeout=None):
    cache.set(_cache_key(id_val), name_data, timeout or CACHE_TIMEOUT)


def _cache_get(id_val):
    return cache.get(_cache_key(id_val))


def _fallback_resolve_id(id_val):
    """Fallback resolution using single-ID endpoints if bulk lookup fails."""
    endpoints = [
        ("character", f"{ESI_BASE}/characters/{id_val}/"),
        ("corporation", f"{ESI_BASE}/corporations/{id_val}/"),
        ("alliance", f"{ESI_BASE}/alliances/{id_val}/"),
    ]

    for category, url in endpoints:
        try:
            response = requests.get(url, headers=REQUEST_HEADERS, timeout=8)
            if response.status_code == 200:
                data = response.json()
                name = data.get("name")
                if name:
                    return {"name": name, "type": category}
        except Exception:
            continue

    return {"name": f"ID: {id_val}", "type": "unknown"}


def bulk_resolve_ids(ids):
    """
    Resolve a list of EVE IDs to character/corp/alliance names
    Uses ESI bulk endpoint for efficiency
    
    Args:
        ids: List of integer IDs
        
    Returns:
        Dict mapping ID -> {'name': str, 'type': str (character/corporation/alliance)}
    """
    if not ids:
        return {}
    
    results = {}
    cache_keys = {}
    to_fetch = []
    
    # Check cache first
    for id_val in ids:
        cached = _cache_get(id_val)
        if cached:
            cached_name = str(cached.get("name", ""))
            cached_type = cached.get("type")
            is_unknown = cached_type == "unknown"
            is_placeholder = cached_name.startswith("ID:") or cached_name.startswith("Unknown")
            if is_unknown or is_placeholder:
                # Treat unknown/placeholder cached entries as stale and re-fetch
                to_fetch.append(id_val)
            else:
                results[id_val] = cached
        else:
            to_fetch.append(id_val)
    
    # Fetch uncached IDs from ESI
    if to_fetch:
        logger.info(f"ESI bulk resolve: fetching {len(to_fetch)} IDs")
        try:
            url = f"{ESI_BASE}/universe/names/"
            for i in range(0, len(to_fetch), ESI_BULK_LIMIT):
                batch = to_fetch[i:i + ESI_BULK_LIMIT]
                response = requests.post(url, json=batch, headers=REQUEST_HEADERS, timeout=8)
                
                if response.status_code == 200:
                    data = response.json() or []
                    for item in data:
                        id_val = item.get('id')
                        name_data = {
                            'name': item.get('name', f'Unknown {id_val}'),
                            'type': item.get('category', 'unknown')  # character, corporation, alliance, etc
                        }
                        results[id_val] = name_data
                        
                        # Cache the result
                        _cache_set(id_val, name_data)

                    if not data:
                        logger.warning("ESI bulk lookup returned no data.")
                else:
                    logger.warning(f"ESI API error: {response.status_code} - {response.text[:200]}")
        except Exception as e:
            logger.error(f"Failed to resolve IDs: {e}")
    
    # Fill in any missing IDs with fallback single-ID lookups
    for id_val in ids:
        if id_val not in results:
            name_data = _fallback_resolve_id(id_val)
            results[id_val] = name_data
            if name_data.get("type") == "unknown" and str(name_data.get("name", "")).startswith("ID:"):
                _cache_set(id_val, name_data, UNKNOWN_CACHE_TIMEOUT)
            else:
                _cache_set(id_val, name_data)
    
    return results


def resolve_id(id_val):
    """Resolve a single ID to name"""
    results = bulk_resolve_ids([id_val])
    return results.get(id_val, {'name': f'ID: {id_val}', 'type': 'unknown'})


def get_character_details(char_id):
    """
    Get character details including corp and alliance info
    
    Args:
        char_id: Integer character ID
        
    Returns:
        Dict with 'character_id', 'corp_id', 'corp_name', 'alliance_id', 'alliance_name'
    """
    try:
        url = f"{ESI_BASE}/characters/{char_id}/"
        response = requests.get(url, headers=REQUEST_HEADERS, timeout=8)
        if response.status_code == 200:
            data = response.json() or {}
            corp_id = data.get("corporation_id")
            alliance_id = data.get("alliance_id")
            
            # Resolve corp and alliance IDs to names
            corp_name = None
            alliance_name = None
            
            ids_to_resolve = []
            if corp_id:
                ids_to_resolve.append(corp_id)
            if alliance_id:
                ids_to_resolve.append(alliance_id)
            
            if ids_to_resolve:
                resolved = bulk_resolve_ids(ids_to_resolve)
                if corp_id:
                    corp_name = resolved.get(corp_id, {}).get('name')
                if alliance_id:
                    alliance_name = resolved.get(alliance_id, {}).get('name')
            
            return {
                'character_id': char_id,
                'corp_id': corp_id,
                'corp_name': corp_name,
                'alliance_id': alliance_id,
                'alliance_name': alliance_name,
            }
    except Exception as e:
        logger.error(f"Failed to get character details for {char_id}: {e}")
    
    return {
        'character_id': char_id,
        'corp_id': None,
        'corp_name': None,
        'alliance_id': None,
        'alliance_name': None,
    }


def batch_get_character_details(char_ids):
    """
    Get character details for multiple characters in parallel
    Much faster than calling get_character_details() in a loop
    
    Args:
        char_ids: List of integer character IDs
        
    Returns:
        Dict mapping char_id -> {'corp_id', 'corp_name', 'alliance_id', 'alliance_name'}
    """
    if not char_ids:
        return {}
    
    from concurrent.futures import ThreadPoolExecutor, as_completed
    
    results = {}
    max_workers = min(5, len(char_ids))  # Use up to 5 concurrent requests
    
    def fetch_character_details(char_id):
        """Fetch a single character's details"""
        try:
            url = f"{ESI_BASE}/characters/{char_id}/"
            response = requests.get(url, headers=REQUEST_HEADERS, timeout=8)
            if response.status_code == 200:
                return char_id, response.json()
        except Exception as e:
            logger.debug(f"Failed to fetch character {char_id}: {e}")
        return char_id, None
    
    # Fetch all character details in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_character_details, cid): cid for cid in char_ids}
        
        # Collect character data as they complete
        character_data = {}
        for future in as_completed(futures):
            char_id, data = future.result()
            if data:
                character_data[char_id] = data
    
    # If we got character data, resolve all corp/alliance IDs in one batch
    org_ids_set = set()
    for data in character_data.values():
        corp_id = data.get("corporation_id")
        alliance_id = data.get("alliance_id")
        if corp_id:
            org_ids_set.add(corp_id)
        if alliance_id:
            org_ids_set.add(alliance_id)
    
    # Batch resolve all org IDs
    org_name_map = bulk_resolve_ids(list(org_ids_set)) if org_ids_set else {}
    
    # Build results
    for char_id, data in character_data.items():
        corp_id = data.get("corporation_id")
        alliance_id = data.get("alliance_id")
        
        results[char_id] = {
            'character_id': char_id,
            'corp_id': corp_id,
            'corp_name': org_name_map.get(corp_id, {}).get('name') if corp_id else None,
            'alliance_id': alliance_id,
            'alliance_name': org_name_map.get(alliance_id, {}).get('name') if alliance_id else None,
        }
    
    # Fill in missing characters with empty details
    for char_id in char_ids:
        if char_id not in results:
            results[char_id] = {
                'character_id': char_id,
                'corp_id': None,
                'corp_name': None,
                'alliance_id': None,
                'alliance_name': None,
            }
    
    return results


def batch_enrich_data(ships=None, local_pilots=None):
    """
    Batch enrich both ships and local pilots in a single ESI operation
    Optimized for live updates with minimal latency
    
    Args:
        ships: QuerySet or list of ReconShip objects
        local_pilots: QuerySet or list of ReconLocal objects
        
    Returns:
        Tuple of (enriched_ships_list, enriched_pilots_list)
    """
    ships = ships or []
    local_pilots = local_pilots or []
    
    # Collect all unique character/owner IDs to resolve in one batch
    all_ids = set()
    
    # From ships
    for ship in ships:
        try:
            all_ids.add(int(str(ship.owner_id).strip()))
        except (ValueError, TypeError):
            pass
    
    # From local pilots (character_id)
    for pilot in local_pilots:
        try:
            if pilot.character_id:
                all_ids.add(int(str(pilot.character_id).strip()))
        except (ValueError, TypeError):
            pass
    
    # Single bulk resolve for all primary IDs
    all_ids_list = list(all_ids)
    primary_name_map = bulk_resolve_ids(all_ids_list)
    
    # Collect character details (corp/alliance) for all character IDs
    char_details_map = {}
    for char_id in all_ids_list:
        if primary_name_map.get(char_id, {}).get("type") == "character":
            details = get_character_details(char_id)
            if details:
                char_details_map[char_id] = details
    
    # Collect all corp/alliance IDs from character details
    org_ids = set()
    for details in char_details_map.values():
        if details.get('corp_id'):
            try:
                org_ids.add(int(details['corp_id']))
            except (ValueError, TypeError):
                pass
        if details.get('alliance_id'):
            try:
                org_ids.add(int(details['alliance_id']))
            except (ValueError, TypeError):
                pass
    
    # Single bulk resolve for all org IDs
    org_name_map = bulk_resolve_ids(list(org_ids)) if org_ids else {}
    
    # Enrich ships
    enriched_ships = []
    for ship in ships:
        try:
            owner_id = int(str(ship.owner_id).strip())
            owner_info = primary_name_map.get(owner_id, {'name': ship.owner_id, 'type': 'unknown'})
        except (ValueError, TypeError):
            owner_info = {'name': ship.owner_id, 'type': 'unknown'}
        
        corp_name = None
        alliance_name = None
        
        # If owner is a character, get corp/alliance from cached details
        if owner_info.get("type") == "character" and owner_id in char_details_map:
            details = char_details_map[owner_id]
            if details.get('corp_id'):
                corp_name = org_name_map.get(int(details['corp_id']), {}).get('name')
            if details.get('alliance_id'):
                alliance_name = org_name_map.get(int(details['alliance_id']), {}).get('name')
        
        enriched_ships.append({
            'id': ship.id,
            'system': ship.system.name,
            'ship_type': ship.ship_type,
            'owner_id': ship.owner_id,
            'owner_name': owner_info['name'],
            'owner_type': owner_info['type'],
            'corp_name': corp_name,
            'alliance_name': alliance_name,
            'sight_count': ship.sight_count,
            'last_seen': ship.last_seen,
            'detected_at': ship.detected_at,
        })
    
    # Enrich local pilots
    enriched_pilots = []
    for pilot in local_pilots:
        try:
            char_id = int(str(pilot.character_id).strip()) if pilot.character_id else None
        except (ValueError, TypeError):
            char_id = None
        
        pilot_name = pilot.pilot_name or "Unknown"
        corp_name = pilot.corp_name
        alliance_name = pilot.alliance_name
        
        # If we resolved character details, use those instead
        if char_id and char_id in char_details_map:
            details = char_details_map[char_id]
            corp_name = org_name_map.get(int(details['corp_id']), {}).get('name') if details.get('corp_id') else corp_name
            alliance_name = org_name_map.get(int(details['alliance_id']), {}).get('name') if details.get('alliance_id') else alliance_name
        
        enriched_pilots.append({
            'pilot_name': pilot_name,
            'character_id': pilot.character_id,
            'corp_id': pilot.corp_id,
            'corp_name': corp_name,
            'alliance_id': pilot.alliance_id,
            'alliance_name': alliance_name,
        })
    
    return enriched_ships, enriched_pilots


def enrich_ships_with_names(ships):
    """
    Enrich a QuerySet of ReconShip objects with owner names
    DEPRECATED: Use batch_enrich_data() instead
    
    Args:
        ships: QuerySet of ReconShip objects
        
    Returns:
        List of dict with enriched data
    """
    enriched_ships, _ = batch_enrich_data(ships=ships, local_pilots=[])
    return enriched_ships
