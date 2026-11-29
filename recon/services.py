"""Service functions for handling incoming recon data from EVE scripts"""
from .models import ReconSystem, ReconShip, ReconShipHistory, ReconLocal
from django.utils import timezone


def process_entity_log(system_name, ship_list_str):
    """
    Process incoming entity log data from the in-game scan script
    
    This stores only the latest snapshot for a system (last request),
    while maintaining historical usage in ReconShipHistory.
    Enriches with owner names and corp/alliance info for live display.
    
    Args:
        system_name: Name of the system being scanned
        ship_list_str: Raw ship list string from script
                      Format: "ShipType;OwnerID<br>ShipType;OwnerID<br>..."
    """
    if not system_name:
        return
    
    # Get or create system
    system, _ = ReconSystem.objects.get_or_create(name=system_name)
    
    # Parse ship list
    ship_entries = [s.strip() for s in ship_list_str.split('<br>') if s.strip()]
    
    # Deduplicate entries within the same scan
    unique_entries = set()
    for entry in ship_entries:
        if ';' not in entry:
            continue
        try:
            ship_type, owner_id = entry.split(';', 1)
            ship_type = ship_type.strip().replace('_', ' ')
            owner_id = owner_id.strip()
            if ship_type and owner_id:
                unique_entries.add((ship_type, owner_id))
        except (ValueError, IndexError):
            continue
    
    # Replace system snapshot with the latest scan (only if we have data or empty is valid)
    # Don't clear if ship_list_str is empty - preserve last known state
    now = timezone.now()
    if unique_entries or ship_list_str.strip():
        ReconShip.objects.filter(system=system).delete()
        system.last_scanned = now
        system.save(update_fields=["last_scanned"])
        
        # Batch enrich all owner IDs at once
        from .eve_api import bulk_resolve_ids, get_character_details
        owner_ids_str = list(set(owner_id for _, owner_id in unique_entries))
        
        # Convert string IDs to integers
        owner_ids_int = []
        for id_str in owner_ids_str:
            try:
                owner_ids_int.append(int(id_str))
            except (ValueError, TypeError):
                pass
        
        # Resolve all owner IDs to names and types (requires integers)
        owner_info = bulk_resolve_ids(owner_ids_int)  # {id: {'name': '', 'type': 'character'/'corporation'}}
        
        # Get character details for characters (corps, alliances)
        char_details_map = {}
        for owner_id in owner_ids_int:
            if owner_info.get(owner_id, {}).get('type') == 'character':
                details = get_character_details(owner_id)
                if details:
                    char_details_map[owner_id] = details
        
        # Batch resolve corp/alliance IDs
        org_ids = set()
        for details in char_details_map.values():
            if details.get('corp_id'):
                org_ids.add(details['corp_id'])
            if details.get('alliance_id'):
                org_ids.add(details['alliance_id'])
        
        org_names = bulk_resolve_ids(list(org_ids)) if org_ids else {}
        
        # Create ships with enriched data
        new_ships = []
        for ship_type, owner_id_str in unique_entries:
            try:
                owner_id = int(owner_id_str)
            except (ValueError, TypeError):
                owner_id = None
            
            # Get owner info from resolved data
            owner_resolved = owner_info.get(owner_id, {}) if owner_id else {}
            owner_name = owner_resolved.get('name', owner_id_str)
            owner_type = owner_resolved.get('type', 'unknown')
            
            # Get corp/alliance if character
            corp_name = None
            alliance_name = None
            if owner_id and owner_id in char_details_map:
                details = char_details_map[owner_id]
                if details.get('corp_id'):
                    corp_name = org_names.get(details['corp_id'], {}).get('name')
                if details.get('alliance_id'):
                    alliance_name = org_names.get(details['alliance_id'], {}).get('name')
            
            new_ships.append(
                ReconShip(
                    system=system,
                    ship_type=ship_type,
                    owner_id=owner_id_str,
                    owner_name=owner_name,
                    owner_type=owner_type,
                    corp_name=corp_name,
                    alliance_name=alliance_name,
                    sight_count=1,
                    last_seen=now,
                    detected_at=now,
                )
            )
        
        if new_ships:
            ReconShip.objects.bulk_create(new_ships)
    
    # Update history (tracks across all systems) - only if we have ships
    if unique_entries:
        for ship_type, owner_id in unique_entries:
            history, created = ReconShipHistory.objects.get_or_create(
                owner_id=owner_id,
                ship_type=ship_type,
                system_name=system_name,
                defaults={'sight_count': 1}
            )
            
            if not created:
                history.sight_count += 1
                history.last_seen = now
                history.save(update_fields=['sight_count', 'last_seen'])
    
    # Cleanup old history data (keep only last 7 days)
    from datetime import timedelta
    cutoff = now - timedelta(days=7)
    ReconShipHistory.objects.filter(last_seen__lt=cutoff).delete()


def process_local_log(system_name, pilot_list_str):
    """
    Process incoming local chat data from the in-game local-chat script
    
    This stores only the latest snapshot of pilots in local for a system.
    Handles both pilot names and numeric character IDs (resolves IDs to names and alliances).
    
    Args:
        system_name: Name of the system being scanned
        pilot_list_str: Raw pilot list string from script
                       Format: "PilotName<br>CharID<br>..." or mix of names and IDs
    """
    if not system_name:
        return
    
    # Import here to avoid circular imports
    from .eve_api import bulk_resolve_ids
    import requests
    
    # Get or create system
    system, _ = ReconSystem.objects.get_or_create(name=system_name)
    
    # Parse pilot list
    pilot_entries = [s.strip() for s in pilot_list_str.split('<br>') if s.strip()]
    
    # Separate numeric IDs from names
    numeric_ids = []
    pilot_names = []
    
    for entry in pilot_entries:
        if entry.isdigit():
            numeric_ids.append(int(entry))
        else:
            pilot_names.append(entry)
    
    # Resolve numeric IDs to names using EVE ESI API - batch all at once
    pilot_data_list = []
    
    if numeric_ids:
        try:
            from .eve_api import batch_get_character_details
            
            # First: resolve all character IDs to names (one call)
            resolved_names = bulk_resolve_ids(numeric_ids)
            
            # Second: fetch character details for all characters in parallel
            char_details_map = batch_get_character_details(numeric_ids)
            
            # Third: org names already resolved in batch_get_character_details
            # No need for separate corp/alliance batch resolution
            
            # Now build pilot data with all resolved info
            for char_id in numeric_ids:
                pilot_info = resolved_names.get(char_id, {})
                pilot_name = pilot_info.get('name', f'Unknown {char_id}')
                
                corp_name = None
                alliance_name = None
                
                if char_id in char_details_map:
                    details = char_details_map[char_id]
                    corp_name = details.get('corp_name')
                    alliance_name = details.get('alliance_name')
                
                pilot_data_list.append({
                    'name': pilot_name,
                    'character_id': char_id,
                    'corp_name': corp_name,
                    'alliance_name': alliance_name,
                })
        except Exception as e:
            # If ESI resolution fails, use IDs as fallback
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to enrich numeric pilot IDs: {e}")
            for cid in numeric_ids:
                pilot_data_list.append({
                    'name': str(cid),
                    'character_id': cid,
                    'corp_name': None,
                    'alliance_name': None,
                })
    
    # Add pilot names without IDs
    for pilot_name in pilot_names:
        pilot_data_list.append({
            'name': pilot_name,
            'character_id': None,
            'corp_id': None,
            'corp_name': None,
            'alliance_id': None,
            'alliance_name': None,
        })
    
    # Deduplicate by pilot name
    unique_pilots = {}
    for pilot_data in pilot_data_list:
        name = pilot_data['name']
        if name not in unique_pilots:
            unique_pilots[name] = pilot_data
    
    # Update system local snapshot - merge with existing data
    # Only update if we have pilot data to preserve last known state
    now = timezone.now()
    if unique_pilots or pilot_list_str.strip():
        new_pilot_names = set(unique_pilots.keys())
        existing_pilots = ReconLocal.objects.filter(system=system)
        existing_pilot_names = set(existing_pilots.values_list('pilot_name', flat=True))
        
        # Remove pilots no longer in local
        pilots_to_remove = existing_pilot_names - new_pilot_names
        if pilots_to_remove:
            ReconLocal.objects.filter(system=system, pilot_name__in=pilots_to_remove).delete()
        
        # Update or create pilots
        for pilot_name, data in unique_pilots.items():
            try:
                pilot = ReconLocal.objects.get(system=system, pilot_name=pilot_name)
                # Pilot still in local - update their data
                pilot.last_seen = now
                pilot.sight_count += 1
                # Update corp/alliance if we have fresh data from ESI
                if data.get('character_id'):
                    pilot.character_id = data.get('character_id')
                    pilot.character_name = data.get('name')
                    pilot.corp_id = data.get('corp_id')
                    pilot.corp_name = data.get('corp_name')
                    pilot.alliance_id = data.get('alliance_id')
                    pilot.alliance_name = data.get('alliance_name')
                pilot.save(update_fields=['last_seen', 'sight_count', 'character_id', 'character_name', 'corp_id', 'corp_name', 'alliance_id', 'alliance_name'])
            except ReconLocal.DoesNotExist:
                # New pilot - create them
                ReconLocal.objects.create(
                    system=system,
                    pilot_name=data['name'],
                    character_id=data.get('character_id'),
                    character_name=data.get('character_id') and data.get('name') or None,  # Store resolved name if we have character_id
                    corp_id=data.get('corp_id'),
                    corp_name=data.get('corp_name'),
                    alliance_id=data.get('alliance_id'),
                    alliance_name=data.get('alliance_name'),
                    sight_count=1,
                    last_seen=now,
                    detected_at=now,
                )
    
    # Cleanup old local pilots (keep only last 24 hours)
    from datetime import timedelta
    cutoff = now - timedelta(hours=24)
    ReconLocal.objects.filter(last_seen__lt=cutoff).delete()


def cleanup_old_data(days=30):
    """Remove recon data older than N days"""
    cutoff = timezone.now() - timezone.timedelta(days=days)
    
    ReconShip.objects.filter(last_seen__lt=cutoff).delete()
    ReconShipHistory.objects.filter(last_seen__lt=cutoff).delete()
    ReconLocal.objects.filter(last_seen__lt=cutoff).delete()
