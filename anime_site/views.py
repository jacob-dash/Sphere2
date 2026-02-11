"""
Global views for application-wide functionality.
"""
from datetime import timedelta
from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from django.db.models import Count, Sum
from django.db.models.functions import TruncHour

from relay.models import RelayMessage, RelayInstance
from anime.models import AnimeScheduleCache, AniListAuth
from anime.constants import STATUS_OPTIONS
from anime.services import AniListService


def home(request):
    now = timezone.now()
    end_hour = now.replace(minute=0, second=0, microsecond=0)
    start_hour = end_hour - timedelta(hours=23)

    hourly_counts = (
        RelayMessage.objects.filter(relayed_at__gte=start_hour)
        .annotate(hour=TruncHour('relayed_at'))
        .values('hour')
        .annotate(count=Count('id'))
        .order_by('hour')
    )

    count_map = {row['hour']: row['count'] for row in hourly_counts}
    hours = []
    max_count = 0

    for i in range(24):
        hour = start_hour + timedelta(hours=i)
        count = count_map.get(hour, 0)
        max_count = max(max_count, count)
        hours.append({
            'label': hour.strftime('%H:%M'),
            'count': count,
        })

    for item in hours:
        item['percent'] = int((item['count'] / max_count) * 100) if max_count else 0

    relay_24h_total = sum(item['count'] for item in hours)
    relay_24h_avg = round(relay_24h_total / 24, 2) if hours else 0
    peak_hour = next((item['label'] for item in hours if item['count'] == max_count), None)

    relay_instances = RelayInstance.objects.all()
    relay_status_counts = {
        'running': relay_instances.filter(status='running').count(),
        'stopped': relay_instances.filter(status='stopped').count(),
        'error': relay_instances.filter(status='error').count(),
    }
    relay_total_messages = relay_instances.aggregate(total=Sum('messages_relayed')).get('total') or 0

    today_name = now.strftime('%A')
    anime_today_count = AnimeScheduleCache.objects.filter(day_of_week=today_name).count()
    anime_accounts = AniListAuth.objects.count()

    anime_status_counts = {item["value"]: 0 for item in STATUS_OPTIONS}
    if request.user.is_authenticated:
        auth = AniListAuth.objects.filter(user=request.user).first()
        if auth:
            try:
                lists_data = AniListService.fetch_viewer_lists(auth.access_token)
                lists = (lists_data.get("MediaListCollection") or {}).get("lists", [])
                for lst in lists:
                    for entry in lst.get("entries", []) or []:
                        status = entry.get("status")
                        if status in anime_status_counts:
                            anime_status_counts[status] += 1
            except Exception:
                pass

    anime_status_items = [
        {
            "label": item["label"],
            "value": anime_status_counts.get(item["value"], 0),
        }
        for item in STATUS_OPTIONS
    ]
    anime_total = sum(anime_status_counts.values())

    return render(request, 'home.html', {
        'relay_24h': hours,
        'relay_24h_total': relay_24h_total,
        'relay_24h_max': max_count,
        'relay_24h_avg': relay_24h_avg,
        'relay_24h_peak': peak_hour,
        'relay_status_counts': relay_status_counts,
        'relay_total_messages': relay_total_messages,
        'relay_instances_total': relay_instances.count(),
        'anime_today_count': anime_today_count,
        'anime_accounts': anime_accounts,
        'anime_status_items': anime_status_items,
        'anime_total': anime_total,
        'anime_today_label': today_name,
    })


def ratelimit_error(request, exception=None):
    """Rate limit error handler."""
    return HttpResponse(
        "Too many requests. Please slow down.",
        status=429,
        content_type="text/plain",
    )


def health_check(request):
    """Health check endpoint for load balancers."""
    return HttpResponse("OK", content_type="text/plain")


def ready_check(request):
    """
    Readiness check for Kubernetes/orchestration.
    Checks if application is ready to serve traffic.
    """
    from django.core.cache import cache
    from django.db import connection

    try:
        # Check database
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        
        # Check cache
        cache.set("health_check", "ok", 10)
        cache.get("health_check")
        
        return HttpResponse("READY", content_type="text/plain")
    except Exception as e:
        return HttpResponse(
            f"NOT READY: {str(e)}",
            status=503,
            content_type="text/plain",
        )


def page_not_found(request, exception=None, path=None):
    """Handle 404 errors - redirect to home if logged in, otherwise to login"""
    if request.user.is_authenticated:
        return redirect('home')
    return redirect('accounts:login')
