"""
AniList API service for fetching anime data.

Provides a synchronous interface to the AniList GraphQL API with caching,
error handling, and rate limiting support.
"""
import logging
from typing import Any, Dict, List, Optional

import requests
from django.conf import settings
from django.core.cache import cache

from .constants import (
    ANILIST_API_URL,
    ANILIST_OAUTH_TOKEN_URL,
    API_TIMEOUT,
    CACHE_TTL_VIEWER,
    CACHE_TTL_LIST_PAGE,
    CACHE_TTL_STATUS_COUNT,
    CACHE_PREFIX_VIEWER,
    CACHE_PREFIX_LIST_PAGE,
    CACHE_PREFIX_STATUS_COUNT,
    CACHE_PREFIX_USER_LISTS,
    DEFAULT_PAGE_SIZE,
)

logger = logging.getLogger("anime")

QUERY = """
query ($season: MediaSeason, $seasonYear: Int) {
    Page(perPage: 50) {
        media(type: ANIME, status: RELEASING, season: $season, seasonYear: $seasonYear, sort: POPULARITY_DESC) {
            id
            isAdult
            title {
                romaji
                english
            }
            episodes
            coverImage {
                extraLarge
            }
            description
            genres
            studios(isMain: true) {
                nodes {
                    name
                }
            }
            nextAiringEpisode {
                episode
                airingAt
            }
        }
    }
}
"""

USER_LISTS_QUERY = """
query ($userName: String) {
    MediaListCollection(userName: $userName, type: ANIME) {
        lists {
            name
            entries {
                status
                progress
                score
                media {
                    id
                    isAdult
                    title {
                        romaji
                        english
                    }
                    episodes
                    coverImage {
                        extraLarge
                    }
                }
            }
        }
    }
}
"""

VIEWER_QUERY = """
query {
    Viewer {
        id
        name
    }
}
"""

VIEWER_LISTS_QUERY = """
query ($userId: Int) {
    MediaListCollection(userId: $userId, type: ANIME) {
        lists {
            name
            entries {
                status
                progress
                score
                media {
                    id
                    isAdult
                    title {
                        romaji
                        english
                    }
                    episodes
                    coverImage {
                        extraLarge
                    }
                }
            }
        }
    }
}
"""

PAGINATED_LIST_QUERY = """
query ($userId: Int, $status: MediaListStatus, $page: Int, $perPage: Int) {
    Page(page: $page, perPage: $perPage) {
        pageInfo {
            total
            perPage
            currentPage
            lastPage
            hasNextPage
        }
        mediaList(userId: $userId, type: ANIME, status: $status) {
            status
            progress
            score
            media {
                id
                isAdult
                title {
                    romaji
                    english
                }
                episodes
                coverImage {
                    extraLarge
                }
                description
                genres
                studios(isMain: true) {
                    nodes {
                        name
                    }
                }
            }
        }
    }
}
"""

STATUS_COUNT_QUERY = """
query ($userId: Int, $status: MediaListStatus) {
    MediaListCollection(userId: $userId, type: ANIME, status: $status) {
        lists {
            entries {
                id
            }
        }
    }
}
"""

UPDATE_PROGRESS_MUTATION = """
mutation ($mediaId: Int, $progress: Int) {
    SaveMediaListEntry(mediaId: $mediaId, progress: $progress) {
        id
        progress
    }
}
"""


class AniListService:
    """Service for fetching anime data from AniList API."""

    @staticmethod
    def fetch_from_anilist(season: str, season_year: int) -> List[Dict[str, Any]]:
        """
        Fetch anime data from AniList API with caching.

        Args:
            season: Season name (WINTER, SPRING, SUMMER, FALL)
            season_year: Year for the season

        Returns:
            List of anime data dictionaries
        """
        cache_key = f"anilist_{season}_{season_year}"

        cached_data = cache.get(cache_key)
        if cached_data:
            logger.info(f"Retrieved {season} {season_year} from cache")
            return cached_data

        try:
            logger.info(f"Fetching {season} {season_year} from AniList API")
            response = requests.post(
                ANILIST_API_URL,
                json={
                    "query": QUERY,
                    "variables": {
                        "season": season,
                        "seasonYear": season_year,
                    },
                },
                timeout=API_TIMEOUT,
            )
            response.raise_for_status()

            data = response.json()
            if "errors" in data:
                logger.error(f"AniList API error: {data['errors']}")
                raise RuntimeError(f"AniList API error: {data['errors']}")

            anime_list = data["data"]["Page"]["media"]
            logger.info(f"Successfully fetched {len(anime_list)} anime for {season} {season_year}")

            cache.set(cache_key, anime_list, settings.ANIME_CACHE_DURATION)

            return anime_list

        except requests.RequestException as e:
            logger.error(f"Failed to fetch from AniList API: {e}")
            raise

    @staticmethod
    def get_studio_name(studios_data: Optional[Dict[str, Any]]) -> str:
        """Extract studio name from studios data."""
        if not studios_data or not studios_data.get("nodes"):
            return "Unknown"
        try:
            return studios_data["nodes"][0].get("name", "Unknown")
        except (KeyError, IndexError, TypeError):
            return "Unknown"

    @staticmethod
    def clean_description(description: Optional[str]) -> str:
        """
        Clean description text by removing extra whitespace and handling escapes.
        """
        if not description:
            return "No description available"

        cleaned = (
            description.strip()
            .replace("\\u002D", "-")
            .replace("\n\n+", "\n")
        )
        return cleaned

    @staticmethod
    def fetch_user_lists(user_name: str) -> List[Dict[str, Any]]:
        """
        Fetch a user's anime lists from AniList.

        Args:
            user_name: AniList username

        Returns:
            List of anime list data

        Raises:
            RuntimeError: If API returns errors
            requests.RequestException: If request fails
        """
        if not user_name:
            return []

        cache_key = f"{CACHE_PREFIX_USER_LISTS}_{user_name.lower()}"
        cached_data = cache.get(cache_key)
        if cached_data:
            logger.info(f"Retrieved AniList lists for {user_name} from cache")
            return cached_data

        try:
            logger.info(f"Fetching AniList lists for {user_name}")
            response = requests.post(
                ANILIST_API_URL,
                json={
                    "query": USER_LISTS_QUERY,
                    "variables": {
                        "userName": user_name,
                    },
                },
                timeout=API_TIMEOUT,
            )
            response.raise_for_status()

            data = response.json()
            if "errors" in data:
                logger.error(f"AniList API error: {data['errors']}")
                raise RuntimeError(f"AniList API error: {data['errors']}")

            lists = data.get("data", {}).get("MediaListCollection", {}).get("lists", [])
            cache.set(cache_key, lists, settings.ANIME_CACHE_DURATION)
            return lists

        except requests.RequestException as e:
            logger.error(f"Failed to fetch AniList user lists: {e}")
            raise

    @staticmethod
    def fetch_viewer_lists(access_token: str) -> Dict[str, Any]:
        """
        Fetch the authenticated user's lists from AniList.

        Args:
            access_token: AniList OAuth access token

        Returns:
            Dict containing Viewer and MediaListCollection data

        Raises:
            RuntimeError: If API returns errors
            requests.RequestException: If request fails
        """
        if not access_token:
            return {}

        cache_key = f"{CACHE_PREFIX_VIEWER}_lists_{access_token[:10]}"
        cached_data = cache.get(cache_key)
        if cached_data:
            logger.info("Retrieved AniList viewer lists from cache")
            return cached_data

        try:
            logger.info("Fetching AniList viewer lists")
            viewer_response = requests.post(
                ANILIST_API_URL,
                json={"query": VIEWER_QUERY, "variables": {}},
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=API_TIMEOUT,
            )
            viewer_response.raise_for_status()

            viewer_data = viewer_response.json()
            if "errors" in viewer_data:
                logger.error(f"AniList API error: {viewer_data['errors']}")
                raise RuntimeError(f"AniList API error: {viewer_data['errors']}")

            viewer = viewer_data.get("data", {}).get("Viewer")
            user_id = viewer.get("id") if viewer else None

            lists_response = requests.post(
                ANILIST_API_URL,
                json={"query": VIEWER_LISTS_QUERY, "variables": {"userId": user_id}},
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=API_TIMEOUT,
            )
            lists_response.raise_for_status()
            lists_data = lists_response.json()
            if "errors" in lists_data:
                logger.error(f"AniList API error: {lists_data['errors']}")
                raise RuntimeError(f"AniList API error: {lists_data['errors']}")

            result = {
                "Viewer": viewer,
                "MediaListCollection": lists_data.get("data", {}).get("MediaListCollection", {}),
            }
            cache.set(cache_key, result, CACHE_TTL_VIEWER)
            return result

        except requests.RequestException as e:
            logger.error(f"Failed to fetch AniList viewer lists: {e}")
            raise

    @staticmethod
    def fetch_viewer(access_token: str) -> Dict[str, Any]:
        """
        Fetch authenticated user's basic information.

        Args:
            access_token: AniList OAuth access token

        Returns:
            Dict containing viewer ID and name

        Raises:
            RuntimeError: If API returns errors
            requests.HTTPError: If request fails
        """
        if not access_token:
            return {}

        cache_key = f"{CACHE_PREFIX_VIEWER}_{access_token[:10]}"
        cached_data = cache.get(cache_key)
        if cached_data:
            return cached_data

        response = requests.post(
            ANILIST_API_URL,
            json={"query": VIEWER_QUERY, "variables": {}},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        if "errors" in data:
            raise RuntimeError(f"AniList API error: {data['errors']}")
        viewer = data.get("data", {}).get("Viewer") or {}
        cache.set(cache_key, viewer, CACHE_TTL_VIEWER)
        return viewer

    @staticmethod
    def fetch_viewer_list_page(
        access_token: str,
        status: str,
        page: int,
        per_page: int = DEFAULT_PAGE_SIZE,
    ) -> Dict[str, Any]:
        """
        Fetch a paginated list of anime for a specific status.

        Args:
            access_token: AniList OAuth access token
            status: Media list status (CURRENT, COMPLETED, etc.)
            page: Page number (1-indexed)
            per_page: Items per page (default from constants)

        Returns:
            Dict with 'entries' list and 'pageInfo' pagination metadata

        Raises:
            RuntimeError: If API returns errors
            requests.HTTPError: If request fails
        """
        if not access_token:
            return {"entries": [], "pageInfo": {}}

        viewer = AniListService.fetch_viewer(access_token)
        user_id = viewer.get("id")
        if not user_id:
            return {"entries": [], "pageInfo": {}}

        cache_key = f"{CACHE_PREFIX_LIST_PAGE}_{user_id}_{status}_{page}_{per_page}"
        cached_page = cache.get(cache_key)
        if cached_page:
            return cached_page

        # First, get the total count for this status
        count_cache_key = f"{CACHE_PREFIX_STATUS_COUNT}_{user_id}_{status}"
        total_count = cache.get(count_cache_key)
        if total_count is None:
            count_response = requests.post(
                ANILIST_API_URL,
                json={
                    "query": STATUS_COUNT_QUERY,
                    "variables": {
                        "userId": user_id,
                        "status": status,
                    },
                },
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=API_TIMEOUT,
            )
            count_response.raise_for_status()
            count_data = count_response.json()
            if "errors" in count_data:
                logger.error(f"AniList API error: {count_data['errors']}")
                raise RuntimeError(f"AniList API error: {count_data['errors']}")
            
            lists = count_data.get("data", {}).get("MediaListCollection", {}).get("lists", [])
            total_count = len(lists[0].get("entries", [])) if lists else 0
            cache.set(count_cache_key, total_count, CACHE_TTL_STATUS_COUNT)

        # Now fetch the paginated data
        logger.info(f"Fetching AniList page: status={status}, page={page}, per_page={per_page}, total={total_count}")
        response = requests.post(
            ANILIST_API_URL,
            json={
                "query": PAGINATED_LIST_QUERY,
                "variables": {
                    "userId": user_id,
                    "status": status,
                    "page": page,
                    "perPage": per_page,
                },
            },
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        if "errors" in data:
            logger.error(f"AniList API error: {data['errors']}")
            raise RuntimeError(f"AniList API error: {data['errors']}")

        page_data = data.get("data", {}).get("Page", {})
        entries = page_data.get("mediaList", [])
        
        # Calculate accurate pagination based on status count
        last_page = (total_count + per_page - 1) // per_page if total_count > 0 else 1
        has_next_page = page < last_page
        
        page_info = {
            "total": total_count,
            "perPage": per_page,
            "currentPage": page,
            "lastPage": last_page,
            "hasNextPage": has_next_page,
        }
        
        logger.info(f"Received {len(entries)} entries for status={status}, lastPage={last_page}/{total_count}")
        result = {
            "entries": entries,
            "pageInfo": page_info,
        }
        cache.set(cache_key, result, CACHE_TTL_LIST_PAGE)
        return result

    @staticmethod
    def update_media_progress(access_token: str, media_id: int, progress: int) -> Dict[str, Any]:
        """
        Update progress for a media entry on AniList.

        Args:
            access_token: AniList OAuth access token
            media_id: AniList media ID
            progress: New progress value (episode count)

        Returns:
            Updated media list entry data

        Raises:
            RuntimeError: If token missing or API returns errors
            requests.HTTPError: If request fails
        """
        if not access_token:
            raise RuntimeError("Missing AniList access token")

        response = requests.post(
            ANILIST_API_URL,
            json={
                "query": UPDATE_PROGRESS_MUTATION,
                "variables": {"mediaId": media_id, "progress": progress},
            },
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        if "errors" in data:
            raise RuntimeError(f"AniList API error: {data['errors']}")
        return data.get("data", {})

    @staticmethod
    def _post_token_exchange(code: str) -> Dict[str, Any]:
        """
        Exchange OAuth code for access token.

        Args:
            code: OAuth authorization code

        Returns:
            Token response with access_token and refresh_token

        Raises:
            requests.HTTPError: If token exchange fails
        """
        response = requests.post(
            ANILIST_OAUTH_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "client_id": settings.ANILIST_CLIENT_ID,
                "client_secret": settings.ANILIST_CLIENT_SECRET,
                "redirect_uri": settings.ANILIST_REDIRECT_URI,
                "code": code,
            },
            headers={"Accept": "application/json"},
            timeout=API_TIMEOUT,
        )
        response.raise_for_status()
        return response.json()
