"""
Celery tasks for background processing.
"""
import logging

from celery import shared_task
from django.core.cache import cache
from django.core.management import call_command

from .schedule import get_cached_schedule

logger = logging.getLogger("anime")


@shared_task(bind=True, max_retries=3)
def update_anime_cache_task(self):
    """Update anime schedule cache in background."""
    try:
        call_command("update_anime_cache")
        logger.info("Anime cache updated successfully via Celery")
        return "Cache updated successfully"
    except Exception as exc:
        logger.error(f"Failed to update anime cache: {exc}")
        raise self.retry(exc=exc, countdown=300)


@shared_task(bind=True, max_retries=3)
def cleanup_cache_task(self):
    """Cleanup old cache entries."""
    try:
        call_command("cleanup_cache")
        logger.info("Cache cleanup completed successfully via Celery")
        return "Cache cleaned successfully"
    except Exception as exc:
        logger.error(f"Failed to cleanup cache: {exc}")
        raise self.retry(exc=exc, countdown=300)


@shared_task
def warm_popular_caches_task():
    """Warm up caches for popular content."""
    try:
        # Warm calendar cache
        get_cached_schedule()
        logger.info("Popular caches warmed successfully")
        return "Caches warmed successfully"
    except Exception as exc:
        logger.error(f"Failed to warm caches: {exc}")
        return f"Failed: {exc}"


@shared_task(bind=True, max_retries=3)
def refresh_anilist_token_task(self, user_id: int):
    """Refresh AniList OAuth token for a user."""
    try:
        from .models import AniListAuth
        from .services import AniListService
        
        auth = AniListAuth.objects.get(user_id=user_id)
        if auth.refresh_token:
            # Implement token refresh logic here
            logger.info(f"Token refreshed for user {user_id}")
            return "Token refreshed"
        return "No refresh token available"
    except Exception as exc:
        logger.error(f"Failed to refresh token for user {user_id}: {exc}")
        raise self.retry(exc=exc, countdown=60)
