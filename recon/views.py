from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import cache_page
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Q, Count
from datetime import timedelta
from django.utils import timezone
from .models import ReconSystem, ReconShip, ReconShipHistory, ReconConfig
from .eve_api import batch_enrich_data, bulk_resolve_ids
import json


@login_required
def recon_dashboard(request):
    """Live recon dashboard with system selector"""
    # Only fetch systems with recent activity (last 24 hours) for performance
    from datetime import timedelta
    recent_cutoff = timezone.now() - timedelta(hours=24)
    systems = ReconSystem.objects.filter(last_scanned__gte=recent_cutoff).prefetch_related('ships', 'local_pilots').all()
    
    selected_system = None
    ships = []
    enriched_ships = []
    ship_count = 0
    local_pilots = []
    enriched_locals = []
    
    # Get selected system from query param or default to most recent
    system_id = request.GET.get('system')
    if system_id:
        selected_system = get_object_or_404(ReconSystem, id=system_id)
        # Limit to 100 most recent ships for performance - use cached enrichment
        ships_qs = selected_system.ships.all().only(
            'id', 'ship_type', 'owner_id', 'owner_name', 'owner_type',
            'corp_name', 'alliance_name', 'sight_count', 'last_seen', 'detected_at'
        ).order_by('-last_seen')[:100]
        
        # Limit to 100 most recent pilots for performance
        locals_qs = selected_system.local_pilots.all().only(
            'id', 'character_id', 'pilot_name', 'corp_name', 'alliance_name',
            'sight_count', 'last_seen', 'detected_at'
        ).order_by('-last_seen')[:100]
        
        # Use cached enriched data - no additional API calls
        enriched_ships = [
            {
                'id': s.id,
                'system': s.system.name,
                'ship_type': s.ship_type,
                'owner_id': s.owner_id,
                'owner_name': s.owner_name or s.owner_id,
                'owner_type': s.owner_type or 'unknown',
                'corp_name': s.corp_name,
                'alliance_name': s.alliance_name,
                'sight_count': s.sight_count,
                'last_seen': s.last_seen,
                'detected_at': s.detected_at,
            }
            for s in ships_qs
        ]
        
        enriched_locals = [
            {
                'id': p.id,
                'system': p.system.name,
                'character_id': p.character_id,
                'pilot_name': p.pilot_name or 'Unknown',
                'corp_name': p.corp_name,
                'alliance_name': p.alliance_name,
                'sight_count': p.sight_count,
                'last_seen': p.last_seen,
                'detected_at': p.detected_at,
            }
            for p in locals_qs
        ]
        
        ship_count = len(enriched_ships)
        local_pilots = enriched_locals
    elif systems.exists():
        selected_system = systems.first()
        # Limit to 100 most recent ships for performance - use cached enrichment
        ships_qs = selected_system.ships.all().only(
            'id', 'ship_type', 'owner_id', 'owner_name', 'owner_type',
            'corp_name', 'alliance_name', 'sight_count', 'last_seen', 'detected_at'
        ).order_by('-last_seen')[:100]
        
        # Limit to 100 most recent pilots for performance
        locals_qs = selected_system.local_pilots.all().only(
            'id', 'character_id', 'pilot_name', 'corp_name', 'alliance_name',
            'sight_count', 'last_seen', 'detected_at'
        ).order_by('-last_seen')[:100]
        
        # Use cached enriched data - no additional API calls
        enriched_ships = [
            {
                'id': s.id,
                'system': s.system.name,
                'ship_type': s.ship_type,
                'owner_id': s.owner_id,
                'owner_name': s.owner_name or s.owner_id,
                'owner_type': s.owner_type or 'unknown',
                'corp_name': s.corp_name,
                'alliance_name': s.alliance_name,
                'sight_count': s.sight_count,
                'last_seen': s.last_seen,
                'detected_at': s.detected_at,
            }
            for s in ships_qs
        ]
        
        enriched_locals = [
            {
                'id': p.id,
                'system': p.system.name,
                'character_id': p.character_id,
                'pilot_name': p.pilot_name or 'Unknown',
                'corp_name': p.corp_name,
                'alliance_name': p.alliance_name,
                'sight_count': p.sight_count,
                'last_seen': p.last_seen,
                'detected_at': p.detected_at,
            }
            for p in locals_qs
        ]
        
        ship_count = len(enriched_ships)
        local_pilots = enriched_locals
    
    context = {
        'systems': systems,
        'selected_system': selected_system,
        'ships': enriched_ships,
        'ship_count': ship_count,
        'local_pilots': local_pilots,
        'local_count': len(local_pilots),
    }
    
    return render(request, 'recon/dashboard.html', context)


@login_required
def owner_history(request):
    """View ship history for a specific owner - shows enriched data, enriches unenriched data on demand"""
    owner_id = request.GET.get('owner_id')
    
    if not owner_id:
        return render(request, 'recon/owner_history.html', {'history': None, 'owner_name': None})
    
    # Get recent sightings with corp/alliance data (enriched entries)
    enriched_recent_sightings = ReconShip.objects.filter(
        owner_id=owner_id
    ).exclude(
        corp_name__isnull=True, 
        alliance_name__isnull=True
    ).only(
        'id', 'ship_type', 'owner_id', 'owner_name', 'owner_type',
        'corp_name', 'alliance_name', 'sight_count', 'last_seen', 'detected_at', 'system'
    ).select_related('system').order_by('-last_seen')[:50]
    
    # Build enriched sightings from cached data
    enriched_sightings = [
        {
            'id': s.id,
            'system': s.system.name,
            'ship_type': s.ship_type,
            'owner_id': s.owner_id,
            'owner_name': s.owner_name or s.owner_id,
            'owner_type': s.owner_type or 'unknown',
            'corp_name': s.corp_name,
            'alliance_name': s.alliance_name,
            'sight_count': s.sight_count,
            'last_seen': s.last_seen,
            'detected_at': s.detected_at,
        }
        for s in enriched_recent_sightings
    ]
    
    # If no enriched data, check for unenriched sightings and enrich them on demand
    if not enriched_sightings:
        unenriched_sightings = ReconShip.objects.filter(
            owner_id=owner_id
        ).order_by('-last_seen')[:50]
        
        if unenriched_sightings.exists():
            # Enrich on demand using ESI API
            enriched_sightings, _ = batch_enrich_data(ships=unenriched_sightings, local_pilots=[])
    
    # Get owner info (cached from ship data or fetch if needed)
    if enriched_sightings:
        # Use first sighting's cached owner info
        owner_name = enriched_sightings[0]['owner_name']
        owner_type = enriched_sightings[0]['owner_type']
    else:
        # No sightings at all - show placeholder
        owner_name = owner_id
        owner_type = 'unknown'
    
    # Build history from enriched sightings (group by ship type and system)
    history_dict = {}
    for sighting in enriched_sightings:
        key = (sighting['ship_type'], sighting['system'])
        if key not in history_dict:
            history_dict[key] = sighting.copy()
            history_dict[key]['sight_count'] = 1
        else:
            history_dict[key]['sight_count'] += 1
            history_dict[key]['last_seen'] = sighting['last_seen']
    
    history = list(history_dict.values())
    
    context = {
        'owner_id': owner_id,
        'owner_name': owner_name,
        'owner_type': owner_type,
        'history': history,
        'recent_sightings': enriched_sightings,
        'ship_types': list(set(s['ship_type'] for s in enriched_sightings)),
        'systems': list(set(s['system'] for s in enriched_sightings)),
        'is_enriched': len(enriched_sightings) > 0,
    }
    
    return render(request, 'recon/owner_history.html', context)


@require_http_methods(["GET"])
@cache_page(30)  # Cache this endpoint for 30 seconds to reduce database hits
@require_http_methods(["GET"])
def api_config(request):
    """API endpoint to get Discord configuration (used by entityLogServer)"""
    config = ReconConfig.objects.first()
    if not config:
        # Create default config if doesn't exist
        config, _ = ReconConfig.objects.get_or_create(pk=1)
    
    return JsonResponse({
        'discord_webhook_url': config.discord_webhook_url or '',
        'discord_message_id': config.discord_message_id or '',
        'send_discord_alerts': config.send_discord_alerts,
        'only_send_high_value_ships': config.only_send_high_value_ships,
    })


@csrf_exempt
@require_http_methods(["POST"])
def api_update_message_id(request):
    """API endpoint to update Discord message ID after posting/editing
    Called by entityLogServer to save message ID for future updates
    """
    try:
        data = json.loads(request.body)
        message_id = data.get('message_id', '')
        
        config = ReconConfig.objects.first()
        if not config:
            config, _ = ReconConfig.objects.get_or_create(pk=1)
        
        config.discord_message_id = message_id
        config.save(update_fields=['discord_message_id'])
        
        return JsonResponse({'success': True, 'message_id': message_id})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@login_required
@require_http_methods(["GET"])
def api_system_data(request, system_id):
    """API endpoint for live system data (JSON) - returns cached enriched data only"""
    system = get_object_or_404(ReconSystem, id=system_id)
    
    # Only fetch cached fields - no ESI enrichment needed
    ships_qs = system.ships.all().only(
        'id', 'ship_type', 'owner_id', 'owner_name', 'owner_type',
        'corp_name', 'alliance_name', 'sight_count', 'last_seen', 'detected_at'
    ).order_by('-last_seen')[:100]
    
    locals_qs = system.local_pilots.all().only(
        'id', 'character_id', 'character_name', 'pilot_name', 'corp_name', 'alliance_name',
        'sight_count', 'last_seen', 'detected_at'
    ).order_by('-last_seen')[:100]
    
    # Serialize directly from cache - no ESI enrichment on live update
    ships_data = [
        {
            'id': s.id,
            'system': system.name,
            'ship_type': s.ship_type,
            'owner_id': s.owner_id,
            'owner_name': s.owner_name or s.owner_id,
            'owner_type': s.owner_type or 'unknown',
            'corp_name': s.corp_name,
            'alliance_name': s.alliance_name,
            'sight_count': s.sight_count,
            'last_seen': s.last_seen.isoformat(),
            'detected_at': s.detected_at.isoformat(),
        }
        for s in ships_qs
    ]
    
    pilots_data = [
        {
            'id': p.id,
            'system': system.name,
            'character_id': p.character_id,
            'pilot_name': p.pilot_name or 'Unknown',
            'character_name': p.character_name,  # Resolved character name if available
            'corp_name': p.corp_name,
            'alliance_name': p.alliance_name,
            'sight_count': p.sight_count,
            'last_seen': p.last_seen.isoformat(),
            'detected_at': p.detected_at.isoformat(),
        }
        for p in locals_qs
    ]
    
    return JsonResponse({
        'system_name': system.name,
        'last_scanned': system.last_scanned.isoformat(),
        'ship_count': len(ships_data),
        'ships': ships_data,
        'local_pilots': pilots_data,
        'local_count': len(pilots_data),
    })


@require_http_methods(["GET"])
def api_system_by_name(request):
    """API endpoint for live system data by name (no auth, used by entityLogServer) - returns cached enriched data"""
    system_name = request.GET.get('name', '').strip()
    if not system_name:
        return JsonResponse({'error': 'Missing system name'}, status=400)

    system = ReconSystem.objects.filter(name__iexact=system_name).first()
    if not system:
        return JsonResponse({'error': 'System not found'}, status=404)

    # Only fetch cached fields - no ESI enrichment needed
    ships_qs = system.ships.all().only(
        'id', 'ship_type', 'owner_id', 'owner_name', 'owner_type',
        'corp_name', 'alliance_name', 'sight_count', 'last_seen', 'detected_at'
    ).order_by('-last_seen')[:100]
    
    locals_qs = system.local_pilots.all().only(
        'id', 'character_id', 'character_name', 'pilot_name', 'corp_name', 'alliance_name',
        'sight_count', 'last_seen', 'detected_at'
    ).order_by('-last_seen')[:100]

    # Serialize directly from cache - no ESI enrichment on live update
    ships_data = [
        {
            'id': s.id,
            'system': system.name,
            'ship_type': s.ship_type,
            'owner_id': s.owner_id,
            'owner_name': s.owner_name or s.owner_id,
            'owner_type': s.owner_type or 'unknown',
            'corp_name': s.corp_name,
            'alliance_name': s.alliance_name,
            'sight_count': s.sight_count,
            'last_seen': s.last_seen.isoformat(),
            'detected_at': s.detected_at.isoformat(),
        }
        for s in ships_qs
    ]
    
    pilots_data = [
        {
            'id': p.id,
            'system': system.name,
            'character_id': p.character_id,
            'pilot_name': p.pilot_name or 'Unknown',
            'character_name': p.character_name,  # Resolved character name if available
            'corp_name': p.corp_name,
            'alliance_name': p.alliance_name,
            'sight_count': p.sight_count,
            'last_seen': p.last_seen.isoformat(),
            'detected_at': p.detected_at.isoformat(),
        }
        for p in locals_qs
    ]

    return JsonResponse({
        'system_name': system.name,
        'last_scanned': system.last_scanned.isoformat(),
        'ship_count': len(ships_data),
        'ships': ships_data,
        'local_pilots': pilots_data,
        'local_count': len(pilots_data),
    })


@login_required
@require_http_methods(["GET"])
def api_owner_ships(request):
    """API endpoint to get all ships used by an owner"""
    owner_id = request.GET.get('owner_id')
    
    if not owner_id:
        return JsonResponse({'error': 'owner_id required'}, status=400)
    
    history = ReconShipHistory.objects.filter(owner_id=owner_id).values(
        'ship_type', 'system_name', 'sight_count', 'last_seen'
    ).order_by('-last_seen')
    
    return JsonResponse({
        'owner_id': owner_id,
        'ships': list(history),
        'total_sightings': sum(h['sight_count'] for h in history),
    })


@login_required
@require_http_methods(["GET"])
def api_search_ships(request):
    """API endpoint to search ships by type or owner"""
    query = request.GET.get('q', '')
    
    if len(query) < 2:
        return JsonResponse({'error': 'Query too short (min 2 chars)'}, status=400)
    
    # Search in both ship type and owner ID
    results = ReconShip.objects.filter(
        Q(ship_type__icontains=query) | Q(owner_id__icontains=query)
    ).values(
        'owner_id', 'ship_type', 'system__name'
    ).annotate(
        count=Count('id')
    ).order_by('-count')[:50]
    
    return JsonResponse({
        'query': query,
        'results': list(results),
    })
