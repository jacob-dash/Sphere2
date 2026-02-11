from __future__ import annotations

import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode, urlparse, parse_qs

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import cache_page
from django.views.decorators.http import require_http_methods

from accounts.utils import get_user_preferences

from .constants import (
    ANILIST_OAUTH_AUTHORIZE_URL,
    DEFAULT_PAGE_SIZE,
    STATUS_OPTIONS,
)
from .models import AniListAuth
from .schedule import get_cached_schedule
from .services import (
    ANILIST_OAUTH_TOKEN_URL,
    AniListService,
)


@login_required
@require_http_methods(["GET"])
def calendar(request: HttpRequest) -> HttpResponse:
    """
    Display anime airing calendar grouped by day.
    
    Args:
        request: HTTP request object
        
    Returns:
        Rendered calendar template with anime schedule or error page
    """
    try:
        prefs = get_user_preferences(request.user)
        allow_nsfw = bool(prefs.allow_nsfw) if prefs else False
        by_day = get_cached_schedule()
        if not allow_nsfw:
            by_day = {
                day: [item for item in items if not item.get("is_adult")]
                for day, items in by_day.items()
            }
        context = {"by_day": by_day, "allow_nsfw": allow_nsfw}
        return render(request, "anime/calendar.html", context)
    except Exception as exc:
        return render(
            request,
            "anime/calendar.html",
            {"error": str(exc)},
            status=500,
        )


@login_required
@require_http_methods(["GET"])
def anilist_lists(request: HttpRequest) -> HttpResponse:
    """
    Display user's AniList anime lists with pagination and status filtering.
    
    Args:
        request: HTTP request with optional 'status' and 'page' query parameters
        
    Returns:
        Rendered lists template with entries and pagination info
    """
    entries = []
    page_info = {}
    error = None
    can_edit = False

    allowed_statuses = {item["value"] for item in STATUS_OPTIONS}
    current_status = request.GET.get("status", "CURRENT").upper()
    if current_status not in allowed_statuses:
        current_status = "CURRENT"

    current_label = next(
        (item["label"] for item in STATUS_OPTIONS if item["value"] == current_status),
        "Watching",
    )

    try:
        page = max(1, int(request.GET.get("page", "1")))
    except ValueError:
        page = 1

    auth: Optional[AniListAuth] = None
    if request.user.is_authenticated:
        auth = AniListAuth.objects.select_related("user").filter(user=request.user).first()

    if auth:
        try:
            data = AniListService.fetch_viewer_list_page(
                auth.access_token,
                current_status,
                page,
                DEFAULT_PAGE_SIZE,
            )
            entries = data.get("entries", [])
            page_info = data.get("pageInfo", {})
            can_edit = True
        except Exception as exc:
            error = str(exc)

    prefs = get_user_preferences(request.user)
    allow_nsfw = bool(prefs.allow_nsfw) if prefs else False
    if entries and not allow_nsfw:
        entries = [
            entry
            for entry in entries
            if not entry.get("media", {}).get("isAdult")
        ]

    current_page = page_info.get("currentPage", page) if page_info else page
    last_page = page_info.get("lastPage", page) if page_info else page
    has_next = bool(page_info.get("hasNextPage")) if page_info else False
    has_prev = current_page > 1
    prev_page = max(1, current_page - 1)
    next_page = current_page + 1

    context = {
        "entries": entries,
        "page_info": page_info,
        "current_page": current_page,
        "last_page": last_page,
        "has_next": has_next,
        "has_prev": has_prev,
        "prev_page": prev_page,
        "next_page": next_page,
        "status_options": STATUS_OPTIONS,
        "current_status": current_status,
        "current_label": current_label,
        "error": error,
        "can_edit": can_edit,
        "has_oauth": bool(auth),
        "allow_nsfw": allow_nsfw,
    }
    return render(request, "anime/anilist_lists.html", context)


@login_required
def anilist_connect(request: HttpRequest) -> HttpResponse:
    """
    Initiate AniList OAuth flow.
    
    Args:
        request: HTTP request object
        
    Returns:
        Redirect to AniList authorization page or error page
    """
    if not settings.ANILIST_CLIENT_ID or not settings.ANILIST_REDIRECT_URI:
        return render(
            request,
            "anime/anilist_lists.html",
            {
                "error": "AniList OAuth is not configured on the server.",
                "lists": [],
                "user_name": "",
                "viewer_name": None,
                "can_edit": False,
                "has_oauth": False,
            },
            status=400,
        )

    params = urlencode(
        {
            "client_id": settings.ANILIST_CLIENT_ID,
            "redirect_uri": settings.ANILIST_REDIRECT_URI,
            "response_type": "code",
        }
    )
    return redirect(f"{ANILIST_OAUTH_AUTHORIZE_URL}?{params}")


@login_required
def anilist_callback(request: HttpRequest) -> HttpResponse:
    """
    Handle OAuth callback from AniList.
    
    Args:
        request: HTTP request with 'code' parameter
        
    Returns:
        Redirect to lists page after saving tokens or error page
    """
    code = request.GET.get("code")
    if not code:
        return redirect("anilist_lists")
    try:
        response = AniListService._post_token_exchange(code)
        access_token = response.get("access_token")
        if not access_token:
            raise RuntimeError(str(response))

        token_type = response.get("token_type", "")
        refresh_token = response.get("refresh_token", "")
        expires_in = response.get("expires_in")
        expires_at = int(time.time()) + int(expires_in) if expires_in else None
        scopes = response.get("scope", "")

        AniListAuth.objects.update_or_create(
            user=request.user,
            defaults={
                "access_token": access_token,
                "token_type": token_type,
                "refresh_token": refresh_token,
                "expires_at": expires_at,
                "scopes": scopes,
            },
        )
        return redirect("anilist_lists")
    except Exception as exc:
        return render(
            request,
            "anime/anilist_lists.html",
            {
                "error": str(exc),
                "lists": [],
                "user_name": "",
                "viewer_name": None,
                "can_edit": False,
                "has_oauth": False,
            },
            status=400,
        )


@login_required
@require_http_methods(["POST"])
def anilist_disconnect(request: HttpRequest) -> HttpResponse:
    """
    Disconnect user's AniList account.
    
    Args:
        request: HTTP POST request
        
    Returns:
        Redirect to lists page after deleting OAuth tokens
    """
    AniListAuth.objects.filter(user=request.user).delete()
    return redirect("anilist_lists")


@login_required
@require_http_methods(["POST"])
def update_anilist_progress(request: HttpRequest) -> HttpResponse:
    """
    Update anime progress on AniList.
    
    Args:
        request: HTTP POST with media_id, progress, delta, and next URL
        
    Returns:
        Redirect to next URL after updating progress and invalidating cache
    """
    auth = AniListAuth.objects.select_related("user").filter(user=request.user).first()
    if not auth:
        return redirect("anilist_lists")

    try:
        media_id = int(request.POST.get("media_id", "0"))
        current_progress = int(request.POST.get("progress", "0"))
        delta = int(request.POST.get("delta", "0"))
    except ValueError:
        return redirect("anilist_lists")

    new_progress = max(0, current_progress + delta)
    AniListService.update_media_progress(auth.access_token, media_id, new_progress)
    
    # Invalidate viewer lists cache
    cache.delete(f"anilist_viewer_lists_{auth.access_token[:10]}")

    # Invalidate paginated list caches
    viewer = AniListService.fetch_viewer(auth.access_token)
    user_id = viewer.get("id")
    if user_id:
        try:
            cache.delete_pattern(f"anilist_list_page_{user_id}_*")
            cache.delete_pattern(f"anilist_status_count_{user_id}_*")
        except Exception:
            # Fallback to targeted deletion if delete_pattern not available
            next_url = request.POST.get("next") or ""
            parsed = urlparse(next_url)
            qs = parse_qs(parsed.query)
            status = qs.get("status", ["CURRENT"])[0]
            page = qs.get("page", ["1"])[0]
            cache.delete(f"anilist_list_page_{user_id}_{status}_{page}_{DEFAULT_PAGE_SIZE}")
            cache.delete(f"anilist_status_count_{user_id}_{status}")

    next_url = request.POST.get("next") or reverse("anilist_lists")
    return redirect(next_url)
