from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from functools import wraps
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db import models
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
import json
import requests
from .models import (
    RelayInstance,
    ChannelMapping,
    ChannelToChannelMapping,
    NotificationSubscriber,
    RelayMessage,
    ChannelMember,
    RelayLog,
)
from .services import RelayManager
import requests
import json
import os
import re


def superuser_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return login_required(_wrapped)


# ============== WEB VIEWS ==============

@superuser_required
def relay_list(request):
    """List all relay instances"""
    instances = RelayInstance.objects.all().select_related('created_by')
    
    context = {
        'instances': instances,
        'status_counts': {
            'running': instances.filter(status='running').count(),
            'stopped': instances.filter(status='stopped').count(),
            'error': instances.filter(status='error').count(),
        }
    }
    
    return render(request, 'relay/list.html', context)


@superuser_required
def relay_detail(request, relay_id):
    """View relay instance details"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    # Get channel mappings
    mappings = instance.channel_mappings.all()
    
    # Get recent messages (last 5 for detail page)
    recent_messages = instance.messages.select_related('channel_mapping')[:5]
    
    # Get recent logs (last 5 for detail page)
    recent_logs = instance.logs.all()[:5]
    
    # Get member count
    member_count = instance.channel_members.values('user_id').distinct().count()
    
    context = {
        'instance': instance,
        'mappings': mappings,
        'recent_messages': recent_messages,
        'recent_logs': recent_logs,
        'member_count': member_count,
    }
    
    return render(request, 'relay/detail.html', context)


@superuser_required
def relay_messages(request, relay_id):
    """View messages for a relay instance"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    # Filtering
    search_query = request.GET.get('q', '').strip()
    channel_filter = request.GET.get('channel', '')
    guild_filter = request.GET.get('guild', '')
    
    messages = instance.messages.all()
    
    if search_query:
        messages = messages.filter(
            Q(content__icontains=search_query) |
            Q(author_display_name__icontains=search_query)
        )
    
    if channel_filter:
        messages = messages.filter(channel_id=channel_filter)
    
    if guild_filter:
        messages = messages.filter(guild_id=guild_filter)
    
    # Pagination
    paginator = Paginator(messages, 50)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    # Get unique channels and guilds for filters
    channels = instance.messages.values('channel_id', 'channel_name').annotate(
        count=Count('id')
    ).order_by('channel_name')
    
    guilds = instance.messages.values('guild_id', 'guild_name').annotate(
        count=Count('id')
    ).order_by('guild_name')
    
    context = {
        'instance': instance,
        'page_obj': page_obj,
        'search_query': search_query,
        'channel_filter': channel_filter,
        'guild_filter': guild_filter,
        'channels': channels,
        'guilds': guilds,
    }
    
    return render(request, 'relay/messages.html', context)


@superuser_required
def relay_logs(request, relay_id):
    """View logs for a relay instance"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    level_filter = request.GET.get('level', '')
    
    logs = instance.logs.all()
    
    if level_filter:
        logs = logs.filter(level=level_filter)
    
    # Pagination
    paginator = Paginator(logs, 100)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    context = {
        'instance': instance,
        'page_obj': page_obj,
        'level_filter': level_filter,
        'log_levels': RelayLog.LOG_LEVELS,
    }
    
    return render(request, 'relay/logs.html', context)


@superuser_required
def relay_repeater(request, relay_id):
    """
    Deprecated: This view has been consolidated into the global repeater manager.
    Redirect to /relay/repeater-manager/ for the unified webhook repeater interface.
    """
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    # Redirect to global repeater manager
    messages.info(request, f"Webhook repeater for '{instance.name}' - Use the global repeater manager below:")
    return redirect('relay:repeater_manager')


@superuser_required
@require_http_methods(["POST"])
def repeater_mapping_delete(request, relay_id, mapping_id):
    """
    Deprecated: Use the global repeater manager.
    This endpoint maintains backwards compatibility but redirects.
    """
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    # Try to delete if it exists and belongs to this instance
    try:
        mapping = ChannelToChannelMapping.objects.get(id=mapping_id, relay_instance=instance)
        mapping.delete()
        messages.success(request, "Mapping deleted. Use the repeater manager for future management.")
    except ChannelToChannelMapping.DoesNotExist:
        messages.warning(request, "Mapping not found.")
    
    return redirect('relay:repeater_manager')


# ============== API ENDPOINTS ==============

@superuser_required
@require_http_methods(["POST"])
def relay_create(request):
    """Create a new relay instance"""
    try:
        data = json.loads(request.body)
        
        instance = RelayInstance.objects.create(
            name=data['name'],
            description=data.get('description', ''),
            token=data['token'],
            system_webhook=data.get('system_webhook', ''),
            event_webhook=data.get('event_webhook', ''),
            created_by=request.user
        )
        
        return JsonResponse({
            'success': True,
            'id': instance.id,
            'message': 'Relay instance created successfully'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=400)


@superuser_required
@require_http_methods(["POST"])
def relay_update(request, relay_id):
    """Update relay instance information."""
    instance = get_object_or_404(RelayInstance, id=relay_id)

    try:
        data = json.loads(request.body)
        name = (data.get('name') or '').strip()
        if not name:
            return JsonResponse({'success': False, 'error': 'Name is required'}, status=400)

        # Prevent duplicate names
        if RelayInstance.objects.exclude(id=instance.id).filter(name=name).exists():
            return JsonResponse({'success': False, 'error': 'A relay with that name already exists'}, status=400)

        token = (data.get('token') or '').strip()

        instance.name = name
        instance.description = (data.get('description') or '').strip()
        if token:
            instance.token = token
        instance.system_webhook = (data.get('system_webhook') or '').strip()
        instance.event_webhook = (data.get('event_webhook') or '').strip()

        instance.save(update_fields=[
            'name', 'description', 'token', 'system_webhook', 'event_webhook', 'updated_at'
        ])

        return JsonResponse({'success': True, 'message': 'Relay updated successfully'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@superuser_required
@require_http_methods(["POST"])
def relay_start(request, relay_id):
    """Start a relay instance"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        manager = RelayManager()
        container_id = manager.start_relay(instance)
        
        instance.status = 'starting'
        instance.container_id = container_id
        instance.last_started = timezone.now()
        instance.save(update_fields=['status', 'container_id', 'last_started'])
        
        return JsonResponse({
            'success': True,
            'message': 'Relay instance is starting',
            'container_id': container_id
        })
    except Exception as e:
        instance.status = 'error'
        instance.last_error = str(e)
        instance.error_count += 1
        instance.save(update_fields=['status', 'last_error', 'error_count'])
        
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


@superuser_required
@require_http_methods(["POST"])
def relay_stop(request, relay_id):
    """Stop a relay instance"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        manager = RelayManager()
        manager.stop_relay(instance)
        
        instance.status = 'stopped'
        instance.last_stopped = timezone.now()
        instance.save(update_fields=['status', 'last_stopped'])
        
        return JsonResponse({
            'success': True,
            'message': 'Relay instance stopped'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


@superuser_required
@require_http_methods(["POST"])
def relay_restart(request, relay_id):
    """Restart a relay instance"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        manager = RelayManager()
        manager.stop_relay(instance)
        container_id = manager.start_relay(instance)
        
        instance.status = 'starting'
        instance.container_id = container_id
        instance.last_started = timezone.now()
        instance.save(update_fields=['status', 'container_id', 'last_started'])
        
        return JsonResponse({
            'success': True,
            'message': 'Relay instance restarted',
            'container_id': container_id
        })
    except Exception as e:
        instance.status = 'error'
        instance.last_error = str(e)
        instance.error_count += 1
        instance.save(update_fields=['status', 'last_error', 'error_count'])
        
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


@superuser_required
@require_http_methods(["DELETE"])
def relay_delete(request, relay_id):
    """Delete a relay instance"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        # Stop if running
        if instance.status == 'running':
            manager = RelayManager()
            manager.stop_relay(instance)
        
        instance.delete()
        
        return JsonResponse({
            'success': True,
            'message': 'Relay instance deleted'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


@superuser_required
@require_http_methods(["POST"])
def mapping_add(request, relay_id):
    """Add a channel mapping"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        data = json.loads(request.body)
        channel_id = (data.get('channel_id') or '').strip()
        channel_name = (data.get('channel_name') or '').strip().lstrip('#')
        guild_id = (data.get('guild_id') or '').strip()
        guild_name = (data.get('guild_name') or '').strip()
        webhook_url = (data.get('webhook_url') or '').strip()

        if not webhook_url:
            return JsonResponse({
                'success': False,
                'error': 'Webhook URL is required.'
            }, status=400)

        if not channel_id:
            if not channel_name or not guild_id:
                return JsonResponse({
                    'success': False,
                    'error': 'Provide either Channel ID or both Channel Name and Guild ID.'
                }, status=400)

            channel_id = _resolve_channel_id(instance, guild_id, channel_name)
            if not channel_id:
                return JsonResponse({
                    'success': False,
                    'error': 'Could not resolve Channel ID from Channel Name and Guild ID. Check spelling and permissions.'
                }, status=400)
        
        # Check if mapping already exists
        if ChannelMapping.objects.filter(relay_instance=instance, channel_id=channel_id).exists():
            return JsonResponse({
                'success': False,
                'error': f'Channel mapping for channel {channel_id} already exists. Edit the existing mapping to update the webhook URL.'
            }, status=409)
        
        mapping = ChannelMapping.objects.create(
            relay_instance=instance,
            channel_id=channel_id,
            channel_name=channel_name,
            guild_id=guild_id,
            guild_name=guild_name,
            webhook_url=webhook_url,
        )
        
        # Notify relay of new mapping if it's running (via sync endpoint)
        if instance.status == 'running':
            try:
                requests.patch(
                    f"http://host.docker.internal:8000/relay/api/instances/{instance.id}/mappings/sync/",
                    json={
                        'channel_id': channel_id,
                        'channel_name': channel_name,
                        'guild_id': guild_id,
                        'guild_name': guild_name
                    },
                    timeout=5
                )
            except Exception as sync_error:
                # Log but don't fail - mapping was created
                pass
        
        return JsonResponse({
            'success': True,
            'id': mapping.id,
            'message': 'Channel mapping added'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=400)


@superuser_required
@require_http_methods(["DELETE"])
def mapping_delete(request, mapping_id):
    """Delete a channel mapping"""
    mapping = get_object_or_404(ChannelMapping, id=mapping_id)
    instance = mapping.relay_instance
    
    try:
        mapping.delete()
        
        # Try to restart relay if it's running (but don't fail if restart fails)
        if instance and instance.status == 'running':
            try:
                manager = RelayManager()
                manager.restart_relay(instance)
            except Exception as restart_error:
                # Log the error but don't fail the deletion
                print(f"Warning: Failed to restart relay after mapping deletion: {restart_error}")
        
        return JsonResponse({
            'success': True,
            'message': 'Channel mapping deleted'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=500)


# ============== API FOR RELAY CLIENT ==============

@csrf_exempt
@require_http_methods(["GET"])
def api_get_config(request, relay_id):
    """Get configuration for relay client (called by Docker container)"""
    # Note: In production, add token authentication
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    return JsonResponse({
        'name': instance.name,
        'token': instance.token,
        'systemHook': instance.system_webhook,
        'eventHook': instance.event_webhook,
        'channelMappings': [
            {
                'channelId': mapping.channel_id,
                'channelName': mapping.channel_name,
                'guildId': mapping.guild_id,
                'guildName': mapping.guild_name,
                'webhookUrl': mapping.webhook_url
            }
            for mapping in instance.channel_mappings.filter(enabled=True)
        ]
    })


@csrf_exempt
@require_http_methods(["GET", "POST"])
def api_repeater_mappings(request, relay_id):
    """List or create repeater mappings (called by repeater bot)."""
    instance = get_object_or_404(RelayInstance, id=relay_id)

    if request.method == "GET":
        mappings = [
            {
                'id': mapping.id,
                'sourceChannelId': mapping.source_channel_id,
                'sourceWebhookUrl': mapping.source_webhook_url,
                'sourceWebhookId': mapping.source_webhook_id,
                'sourceChannelName': mapping.source_channel_name,
                'sourceGuildId': mapping.source_guild_id,
                'sourceGuildName': mapping.source_guild_name,
                'destination': mapping.destination,
                'destinationType': mapping.destination_type,
                'destinationName': mapping.destination_name,
                'enabled': mapping.enabled,
            }
            for mapping in instance.channel_to_channel_mappings.filter(enabled=True)
        ]
        return JsonResponse({'success': True, 'mappings': mappings})

    try:
        data = json.loads(request.body.decode('utf-8'))
        source_channel_id = (data.get('source_channel_id') or '').strip()
        source_webhook_url = (data.get('source_webhook_url') or '').strip()
        source_webhook_id = _extract_webhook_id(source_webhook_url) if source_webhook_url else ''
        destination = (data.get('destination') or '').strip()
        destination_type = (data.get('destination_type') or 'webhook').strip()

        if not (source_channel_id or source_webhook_url) or not destination:
            return JsonResponse({'success': False, 'error': 'source_channel_id or source_webhook_url and destination are required'}, status=400)

        mapping = ChannelToChannelMapping.objects.create(
            relay_instance=instance,
            source_channel_id=source_channel_id,
            source_webhook_url=source_webhook_url,
            source_webhook_id=source_webhook_id,
            source_channel_name=(data.get('source_channel_name') or '').strip(),
            source_guild_id=(data.get('source_guild_id') or '').strip(),
            source_guild_name=(data.get('source_guild_name') or '').strip(),
            destination=destination,
            destination_type=destination_type if destination_type in ('channel', 'webhook') else 'webhook',
            destination_name=(data.get('destination_name') or '').strip(),
            enabled=bool(data.get('enabled', True)),
        )

        return JsonResponse({'success': True, 'id': mapping.id})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@csrf_exempt
@require_http_methods(["POST", "DELETE"])
def api_repeater_mapping_delete(request, relay_id, mapping_id):
    """Delete a repeater mapping (called by repeater bot)."""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    mapping = get_object_or_404(ChannelToChannelMapping, id=mapping_id, relay_instance=instance)
    mapping.delete()
    return JsonResponse({'success': True})


def _extract_webhook_id(url):
    """Extract the webhook ID from a Discord webhook URL."""
    if not url:
        return ''

    match = re.search(r"/webhooks/(\d+)/", url)
    if match:
        return match.group(1)

    return ''


@csrf_exempt
@require_http_methods(["PATCH", "POST"])
def api_sync_mapping(request, relay_id):
    """Update mapping metadata from relay client (called by Docker container)."""
    instance = get_object_or_404(RelayInstance, id=relay_id)

    try:
        data = json.loads(request.body.decode('utf-8'))
        channel_id = (data.get('channel_id') or '').strip()

        if not channel_id:
            return JsonResponse({'success': False, 'error': 'channel_id is required'}, status=400)

        mapping = ChannelMapping.objects.filter(
            relay_instance=instance,
            channel_id=channel_id
        ).first()

        if not mapping:
            return JsonResponse({'success': True, 'updated': False})

        mapping.channel_name = (data.get('channel_name') or mapping.channel_name).strip()
        mapping.guild_id = (data.get('guild_id') or mapping.guild_id).strip()
        mapping.guild_name = (data.get('guild_name') or mapping.guild_name).strip()
        mapping.save(update_fields=['channel_name', 'guild_id', 'guild_name'])

        return JsonResponse({'success': True, 'updated': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@superuser_required
@require_http_methods(["GET"])
def api_list_guilds(request, relay_id):
    """List guilds for a relay instance (browser UI helper)."""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    data = _discord_get(instance, "users/@me/guilds")
    if isinstance(data, dict) and data.get('error'):
        return JsonResponse(data, status=400)

    guilds = [
        {
            'id': g.get('id'),
            'name': g.get('name'),
            'icon': g.get('icon')
        }
        for g in (data or [])
    ]
    return JsonResponse({'success': True, 'guilds': guilds})


@superuser_required
@require_http_methods(["GET"])
def api_list_channels(request, relay_id):
    """List channels and categories for a guild (browser UI helper)."""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    guild_id = (request.GET.get('guild_id') or '').strip()
    if not guild_id:
        return JsonResponse({'success': False, 'error': 'guild_id is required'}, status=400)

    try:
        # Try to get channels from relay client HTTP endpoint (uses discord.js-selfbot viewable property)
        relay_host = os.getenv('RELAY_HTTP_HOST', '127.0.0.1')
        relay_port = 3000 + int(instance.id)
        relay_url = f'http://{relay_host}:{relay_port}/api/channels/{guild_id}'
        
        response = requests.get(relay_url, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        return JsonResponse({
            'success': True,
            'categories': data.get('categories', []),
            'channels': data.get('channels', [])
        })
    except Exception as relay_error:
        # Fallback to Discord API if relay client is not available
        data = _discord_get(instance, f"guilds/{guild_id}/channels")
        if isinstance(data, dict) and data.get('error'):
            return JsonResponse(data, status=400)

        # Separate categories and text channels
        categories = {}
        channels = []
        
        for c in (data or []):
            if not isinstance(c, dict):
                continue
                
            channel_type = c.get('type')
            
            # Type 4 = Category
            if channel_type == 4:
                categories[c.get('id')] = {
                    'id': c.get('id'),
                    'name': c.get('name'),
                    'position': c.get('position'),
                    'type': 'category'
                }
            # Type 0 = Text, Type 5 = News/Announcement
            elif channel_type in (0, 5):
                last_message_id = c.get('last_message_id')
                is_nsfw = c.get('nsfw', False)
                
                channels.append({
                    'id': c.get('id'),
                    'name': c.get('name'),
                    'type': 'text' if channel_type == 0 else 'news',
                    'position': c.get('position'),
                    'parent_id': c.get('parent_id'),
                    'last_message_id': last_message_id,
                    'is_nsfw': is_nsfw,
                    'is_viewable': None  # Unknown when using fallback
                })

        # Sort channels by position
        channels.sort(key=lambda x: x['position'] or 0)
        
        return JsonResponse({
            'success': True, 
            'categories': list(categories.values()),
            'channels': channels
        })


def _resolve_channel_id(instance, guild_id, channel_name):
    """Resolve a channel ID by guild ID and channel name using Discord API."""
    try:
        channels = _discord_get(instance, f"guilds/{guild_id}/channels")
        if isinstance(channels, dict) and channels.get('error'):
            return None

        normalized = channel_name.lower()
        matches = [
            ch for ch in channels
            if isinstance(ch, dict)
            and ch.get('name', '').lower() == normalized
            and ch.get('type') in (0, 5)
        ]

        if len(matches) == 1:
            return matches[0].get('id')

        return None
    except Exception:
        return None


def _discord_get(instance, path):
    """Call Discord API with the relay instance token (selfbot)."""
    try:
        response = requests.get(
            f"https://discord.com/api/v10/{path}",
            headers={
                "Authorization": instance.token,
                "User-Agent": "AnimeToolRelay/1.0"
            },
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        return {'error': str(e)}


@csrf_exempt
@require_http_methods(["PATCH", "POST"])
def api_update_stats(request, relay_id):
    """Update relay instance stats (called by Docker container)"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        data = json.loads(request.body.decode('utf-8'))
        
        if 'status' in data:
            instance.status = data['status']
        
        if 'increment_messages' in data:
            instance.messages_relayed += data['increment_messages']
        
        if 'last_error' in data:
            instance.last_error = data['last_error']
            instance.error_count += 1
        
        instance.save()
        
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@csrf_exempt
@require_http_methods(["POST"])
def api_add_log(request, relay_id):
    """Add log entry (called by Docker container)"""
    instance = get_object_or_404(RelayInstance, id=relay_id)
    
    try:
        data = json.loads(request.body.decode('utf-8'))
        
        RelayLog.objects.create(
            relay_instance=instance,
            level=data.get('level', 'info'),
            message=data.get('message', ''),
            channel_id=data.get('channel_id', ''),
            message_id=data.get('message_id', ''),
            error_trace=data.get('error_trace', '')
        )
        
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)


@superuser_required
@require_http_methods(["PATCH"])
def mapping_edit(request, mapping_id):
    """Edit a channel mapping (webhook URL)"""
    mapping = get_object_or_404(ChannelMapping, id=mapping_id)
    
    try:
        data = json.loads(request.body)
        webhook_url = (data.get('webhook_url') or '').strip()
        
        if not webhook_url:
            return JsonResponse({
                'success': False,
                'error': 'Webhook URL is required.'
            }, status=400)
        
        mapping.webhook_url = webhook_url
        mapping.save(update_fields=['webhook_url'])
        
        return JsonResponse({
            'success': True,
            'message': 'Webhook URL updated'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': str(e)
        }, status=400)


@csrf_exempt
@require_http_methods(["POST"])
def webhook_repeater(request):
    """
    Handle webhook message from relay-client and forward to all configured destinations.
    Uses ChannelToChannelMapping with destination_type='webhook' and relay_instance=null.
    POST /relay/webhook/repeat/
    Expects: source_webhook_id, messageId (optional for edits), is_edit (optional)
    """
    from .models import ChannelToChannelMapping, RepeaterMessageMapping
    import logging
    
    logger = logging.getLogger(__name__)
    
    try:
        payload = json.loads(request.body.decode('utf-8'))
        
        # Get source webhook ID from payload
        source_webhook_id = (payload.get('source_webhook_id') or '').strip()
        source_message_id = (payload.get('messageId') or '').strip()
        is_edit = payload.get('is_edit', False)
        
        if not source_webhook_id:
            return JsonResponse({
                'success': False,
                'error': 'source_webhook_id is required'
            }, status=400)
        
        logger.info(f"[WEBHOOK_REPEATER] Received webhook for source ID: {source_webhook_id}")
        logger.info(f"[WEBHOOK_REPEATER] Payload: {payload.get('username', 'no-username')} - {payload.get('content', 'no-content')[:50]}")
        
        # Find all webhook-to-webhook mappings for this source (relay_instance is null for webhook repeaters)
        destinations = ChannelToChannelMapping.objects.filter(
            source_webhook_id=source_webhook_id,
            destination_type='webhook',
            relay_instance__isnull=True,
            enabled=True
        )
        
        logger.info(f"[WEBHOOK_REPEATER] Found {destinations.count()} destination(s) for webhook {source_webhook_id}")
        
        if not destinations.exists():
            logger.warning(f"[WEBHOOK_REPEATER] No destinations configured for source webhook ID: {source_webhook_id}")
            return JsonResponse({
                'success': False,
                'error': 'No destinations configured for this source webhook'
            }, status=404)
        
        # Forward to all destinations
        results = []
        
        for mapping in destinations:
            try:
                if is_edit and source_message_id:
                    # Look up destination message IDs for this source message
                    dest_messages = RepeaterMessageMapping.objects.filter(
                        repeater_mapping=mapping,
                        source_message_id=source_message_id
                    )
                    
                    if dest_messages.exists():
                        # Update each destination message
                        for msg_map in dest_messages:
                            try:
                                # PATCH endpoint with message ID
                                url = f"{mapping.destination}/messages/{msg_map.destination_message_id}?wait=true"
                                response = requests.patch(
                                    url,
                                    json=payload,
                                    timeout=10
                                )
                                response.raise_for_status()
                                
                                # Update last_edited_at
                                msg_map.last_edited_at = timezone.now()
                                msg_map.save(update_fields=['last_edited_at'])
                                
                                results.append({
                                    'mappingId': mapping.id,
                                    'destination': mapping.destination_name or mapping.destination,
                                    'success': True,
                                    'messageId': msg_map.destination_message_id,
                                    'type': 'edit'
                                })
                            except Exception as error:
                                logger.error(f"[WEBHOOK_REPEATER] Error editing message {msg_map.destination_message_id}: {str(error)}")
                                results.append({
                                    'mappingId': mapping.id,
                                    'destination': mapping.destination_name or mapping.destination,
                                    'success': False,
                                    'error': str(error)
                                })
                    else:
                        logger.warning(f"[WEBHOOK_REPEATER] No stored message IDs found for source message {source_message_id}")
                        results.append({
                            'mappingId': mapping.id,
                            'destination': mapping.destination_name or mapping.destination,
                            'success': False,
                            'error': 'No stored message IDs for this source message'
                        })
                else:
                    # New message - POST to webhook
                    webhook_url = f"{mapping.destination}?wait=true"
                    response = requests.post(
                        webhook_url,
                        json=payload,
                        timeout=10
                    )
                    
                    response.raise_for_status()
                    dest_message_id = response.json().get('id')
                    
                    # Store the mapping if we have a source message ID
                    if source_message_id and dest_message_id:
                        RepeaterMessageMapping.objects.get_or_create(
                            repeater_mapping=mapping,
                            source_message_id=source_message_id,
                            destination_message_id=dest_message_id
                        )
                        logger.info(f"[WEBHOOK_REPEATER] Stored message mapping: {source_message_id} → {dest_message_id}")
                    
                    # Update stats
                    mapping.messages_relayed = models.F('messages_relayed') + 1
                    mapping.last_relay_at = timezone.now()
                    mapping.save()
                    
                    results.append({
                        'mappingId': mapping.id,
                        'destination': mapping.destination_name or mapping.destination,
                        'success': True,
                        'messageId': dest_message_id,
                        'type': 'new'
                    })
                    
            except Exception as error:
                logger.error(f"[WEBHOOK_REPEATER] Error forwarding to {mapping.destination}: {str(error)}")
                results.append({
                    'mappingId': mapping.id,
                    'destination': mapping.destination_name or mapping.destination,
                    'success': False,
                    'error': str(error)
                })
        
        successful = sum(1 for r in results if r['success'])
        return JsonResponse({
            'success': True,
            'forwarded': successful,
            'total': len(results),
            'results': results
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'error': 'Invalid JSON payload'
        }, status=400)
    except Exception as error:
        logger.error(f"[WEBHOOK_REPEATER] Error: {str(error)}")
        return JsonResponse({
            'success': False,
            'error': str(error)
        }, status=500)


@superuser_required
def repeater_manager(request):
    """Webhook repeater management page."""
    return render(request, 'relay/repeater_manager.html', {
        'page_title': 'Webhook Repeater Manager',
    })


@superuser_required
@require_http_methods(["GET"])
def api_get_repeater_mappings(request):
    """Get all webhook repeater mappings (ChannelToChannelMapping with relay_instance=null)."""
    from .models import ChannelToChannelMapping
    
    mappings = ChannelToChannelMapping.objects.filter(
        destination_type='webhook',
        relay_instance__isnull=True
    ).order_by('-created_at')
    
    data = [
        {
            'id': m.id,
            'sourceWebhookId': m.source_webhook_id,
            'sourceWebhookUrl': m.source_webhook_url,
            'sourceName': m.source_channel_name or m.source_name,
            'destinationWebhookUrl': m.destination,
            'destinationName': m.destination_name,
            'enabled': m.enabled,
            'messagesRepeated': m.messages_relayed,
            'lastRepeatAt': m.last_relay_at.isoformat() if m.last_relay_at else None,
            'createdAt': m.created_at.isoformat(),
        }
        for m in mappings
    ]
    
    return JsonResponse({'success': True, 'mappings': data})


@superuser_required
@csrf_exempt
@require_http_methods(["POST"])
def api_add_repeater_mapping(request):
    """Add a new webhook repeater mapping using ChannelToChannelMapping."""
    from .models import ChannelToChannelMapping
    import re
    
    try:
        data = json.loads(request.body.decode('utf-8'))
        
        source_webhook_url = (data.get('sourceWebhookUrl') or '').strip()
        destination_webhook_url = (data.get('destinationWebhookUrl') or '').strip()
        source_name = (data.get('sourceName') or '').strip()
        destination_name = (data.get('destinationName') or '').strip()
        
        if not source_webhook_url or not destination_webhook_url:
            return JsonResponse({
                'success': False,
                'error': 'Both source and destination webhook URLs are required'
            }, status=400)
        
        # Extract webhook IDs from URLs
        def extract_webhook_id(url):
            match = re.search(r'/webhooks/(\d+)/', url)
            return match.group(1) if match else None
        
        source_webhook_id = extract_webhook_id(source_webhook_url)
        destination_webhook_id = extract_webhook_id(destination_webhook_url)
        
        if not source_webhook_id:
            return JsonResponse({
                'success': False,
                'error': 'Invalid source webhook URL - could not extract webhook ID'
            }, status=400)
        
        # Check for duplicates (same source and destination)
        existing = ChannelToChannelMapping.objects.filter(
            source_webhook_id=source_webhook_id,
            destination=destination_webhook_url,
            destination_type='webhook',
            relay_instance__isnull=True
        ).exists()
        
        if existing:
            return JsonResponse({
                'success': False,
                'error': 'This mapping already exists'
            }, status=400)
        
        # Create mapping (relay_instance=null for webhook-only repeaters)
        mapping = ChannelToChannelMapping.objects.create(
            relay_instance=None,
            source_webhook_url=source_webhook_url,
            source_webhook_id=source_webhook_id,
            source_channel_name=source_name,
            destination=destination_webhook_url,
            destination_type='webhook',
            destination_name=destination_name,
            enabled=True,
        )
        
        return JsonResponse({
            'success': True,
            'id': mapping.id,
            'message': 'Mapping added successfully'
        })
        
    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'error': 'Invalid JSON payload'
        }, status=400)
    except Exception as error:
        return JsonResponse({
            'success': False,
            'error': str(error)
        }, status=500)


@csrf_exempt
@require_http_methods(["POST"])
def api_delete_repeater_mapping(request, mapping_id):
    """Delete a webhook repeater mapping."""
    from .models import ChannelToChannelMapping
    
    try:
        mapping = get_object_or_404(ChannelToChannelMapping, id=mapping_id, destination_type='webhook', relay_instance__isnull=True)
        mapping.delete()
        
        return JsonResponse({
            'success': True,
            'message': 'Mapping deleted successfully'
        })
    except Exception as error:
        return JsonResponse({
            'success': False,
            'error': str(error)
        }, status=500)
