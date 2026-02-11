"""
Enhanced AniList service with circuit breaker and async support.
"""
import asyncio
import logging
from typing import Any, Dict, List, Optional

import httpx
from django.conf import settings
from django.core.cache import cache
from pybreaker import CircuitBreaker

logger = logging.getLogger("anime")

ANILIST_URL = "https://graphql.anilist.co"

# Circuit breaker to prevent cascading failures
anilist_breaker = CircuitBreaker(
    fail_max=getattr(settings, "CIRCUIT_BREAKER_FAIL_MAX", 5),
    reset_timeout=getattr(settings, "CIRCUIT_BREAKER_TIMEOUT_DURATION", 60),
)


class AsyncAniListService:
    """
    Async version of AniList service for better I/O performance.
    """

    @staticmethod
    @anilist_breaker
    async def fetch_graphql_async(
        query: str,
        variables: Dict[str, Any],
        access_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Make async GraphQL request to AniList API with circuit breaker.
        """
        headers = {}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                ANILIST_URL,
                json={"query": query, "variables": variables},
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()

            if "errors" in data:
                logger.error(f"AniList API error: {data['errors']}")
                raise RuntimeError(f"AniList API error: {data['errors']}")

            return data

    @staticmethod
    async def fetch_viewer_async(access_token: str) -> Dict[str, Any]:
        """Async fetch viewer info."""
        cache_key = f"anilist_viewer_{access_token[:10]}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        from .services import VIEWER_QUERY

        data = await AsyncAniListService.fetch_graphql_async(
            VIEWER_QUERY, {}, access_token
        )
        viewer = data.get("data", {}).get("Viewer", {})
        cache.set(cache_key, viewer, 300)
        return viewer

    @staticmethod
    async def fetch_viewer_list_page_async(
        access_token: str,
        status: str,
        page: int = 1,
        per_page: int = 36,
    ) -> Dict[str, Any]:
        """Async fetch user's anime list page."""
        viewer = await AsyncAniListService.fetch_viewer_async(access_token)
        user_id = viewer.get("id")
        if not user_id:
            return {"entries": [], "pageInfo": {}}

        cache_key = f"anilist_list_page_{user_id}_{status}_{page}_{per_page}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        from .services import PAGINATED_LIST_QUERY

        data = await AsyncAniListService.fetch_graphql_async(
            PAGINATED_LIST_QUERY,
            {"userId": user_id, "status": status, "page": page, "perPage": per_page},
            access_token,
        )

        collection = data.get("data", {}).get("MediaListCollection", {})
        lists = collection.get("lists", [])
        entries = lists[0].get("entries", []) if lists else []
        page_info = collection.get("pageInfo", {})

        result = {"entries": entries, "pageInfo": page_info}
        cache.set(cache_key, result, 600)
        return result

    @staticmethod
    async def update_media_progress_async(
        access_token: str, media_id: int, progress: int
    ) -> Dict[str, Any]:
        """Async update anime progress."""
        from .services import UPDATE_PROGRESS_MUTATION

        return await AsyncAniListService.fetch_graphql_async(
            UPDATE_PROGRESS_MUTATION,
            {"mediaId": media_id, "progress": progress},
            access_token,
        )


# Batch request aggregator for API efficiency
class RequestBatcher:
    """
    Aggregate similar requests within a time window to reduce API calls.
    """

    def __init__(self, window_ms: int = 100):
        self.window_ms = window_ms
        self.pending_requests: Dict[str, List[Any]] = {}

    async def batch_fetch(self, key: str, fetch_func, *args, **kwargs):
        """
        Batch similar requests together.
        """
        if key not in self.pending_requests:
            self.pending_requests[key] = []
            # Wait for window to collect more requests
            await asyncio.sleep(self.window_ms / 1000)
            # Execute batched request
            result = await fetch_func(*args, **kwargs)
            # Resolve all pending
            for future in self.pending_requests[key]:
                future.set_result(result)
            del self.pending_requests[key]
            return result
        else:
            # Add to pending batch
            future = asyncio.Future()
            self.pending_requests[key].append(future)
            return await future


# Global batcher instance
request_batcher = RequestBatcher(window_ms=100)
