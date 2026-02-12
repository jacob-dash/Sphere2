from __future__ import annotations

import datetime as dt
import logging
import time
from typing import Any, Dict, List, Tuple

from django.conf import settings
from django.core.cache import cache

from .constants import CACHE_TTL_CALENDAR
from .models import AnimeScheduleCache
from .services import AniListService

logger = logging.getLogger("anime")


def current_season_and_year(now: dt.datetime) -> Tuple[str, int]:
    """
    Determine the current anime season and year.
    
    Args:
        now: Current datetime
        
    Returns:
        Tuple of (season name, year)
    """
    month = now.month
    if month in (12, 1, 2):
        season = "WINTER"
    elif month in (3, 4, 5):
        season = "SPRING"
    elif month in (6, 7, 8):
        season = "SUMMER"
    else:
        season = "FALL"
    return season, now.year


def fetch_from_anilist(season: str, season_year: int) -> List[Dict[str, Any]]:
    """
    Fetch anime data from AniList API using service layer.
    
    Args:
        season: Season name (WINTER, SPRING, SUMMER, FALL)
        season_year: Year for the season
        
    Returns:
        List of anime data dictionaries
    """
    return AniListService.fetch_from_anilist(season, season_year)


def get_day_name(timestamp: int) -> str:
    """
    Convert Unix timestamp to day name.
    
    Args:
        timestamp: Unix timestamp
        
    Returns:
        Day name (e.g., "Monday")
    """
    return dt.datetime.fromtimestamp(timestamp, tz=dt.timezone.utc).strftime("%A")


def update_cache() -> None:
    """Update anime cache from AniList API."""
    try:
        now = dt.datetime.now(dt.timezone.utc)
        season, season_year = current_season_and_year(now)
        current_timestamp = int(time.time())

        logger.info(f"Starting cache update for {season} {season_year}")
        media_list = fetch_from_anilist(season, season_year)

        AnimeScheduleCache.objects.all().delete()

        for media in media_list:
            next_ep = media.get("nextAiringEpisode")
            airing_time = next_ep.get("airingAt") if next_ep else None

            if airing_time:
                day_name = get_day_name(airing_time)
                cover_url = media.get("coverImage", {}).get("extraLarge", "")
                description = media.get("description", "")
                
                if description:
                    description = description.replace("<br>", "\n").replace("<i>", "").replace("</i>", "")
                    description = description.split("(Source:")[0].strip()
                    description = AniListService.clean_description(description)
                
                genres = ", ".join(media.get("genres", []))
                studio = AniListService.get_studio_name(media.get("studios"))
                is_adult = bool(media.get("isAdult"))
                
                AnimeScheduleCache.objects.update_or_create(
                    anilist_id=media["id"],
                    defaults={
                        "title": media["title"].get("english") or media["title"].get("romaji") or "Unknown",
                        "episode": next_ep["episode"] if next_ep else 0,
                        "total_episodes": media.get("episodes"),
                        "airing_at": airing_time,
                        "day_of_week": day_name,
                        "cached_at": current_timestamp,
                        "cover_image": cover_url,
                        "description": description,
                        "genres": genres,
                        "studio": studio,
                        "is_adult": is_adult,
                    }
                )

        logger.info(f"Successfully updated cache with {len(media_list)} anime")

    except Exception as e:
        logger.error(f"Failed to update cache: {e}", exc_info=True)
        raise


def get_cached_schedule() -> Dict[str, List[Dict[str, Any]]]:
    day_order = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    by_day: Dict[str, List[Dict[str, Any]]] = {day: [] for day in day_order}

    cache_entries = AnimeScheduleCache.objects.all().order_by("airing_at")
    for entry in cache_entries:
        by_day[entry.day_of_week].append(
            {
                "title": entry.title,
                "episode": entry.episode,
                "total_episodes": entry.total_episodes,
                "airing_at": entry.airing_at,
                "cover_image": entry.cover_image,
                "description": entry.description,
                "genres": entry.genres,
                "studio": entry.studio,
                "is_adult": entry.is_adult,
            }
        )

    now_ts = int(dt.datetime.now(dt.timezone.utc).timestamp())
    next_entry = None
    next_delta = None
    closest_past_entry = None
    closest_past_delta = None

    for entry in cache_entries:
        delta = entry.airing_at - now_ts
        if delta >= 0:
            if next_delta is None or delta < next_delta:
                next_delta = delta
                next_entry = entry
        else:
            abs_delta = abs(delta)
            if closest_past_delta is None or abs_delta < closest_past_delta:
                closest_past_delta = abs_delta
                closest_past_entry = entry

    start_day = None
    if next_entry is not None:
        start_day = next_entry.day_of_week
    elif closest_past_entry is not None:
        start_day = closest_past_entry.day_of_week

    if start_day in day_order:
        start_index = day_order.index(start_day)
        ordered_days = day_order[start_index:] + day_order[:start_index]
    else:
        ordered_days = day_order

    return {day: by_day[day] for day in ordered_days}
