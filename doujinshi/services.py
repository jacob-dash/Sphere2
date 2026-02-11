from typing import Optional, Dict, Any, List
import logging
import requests
from django.core.cache import cache
from anime.constants import CACHE_TTL_VIEWER, API_TIMEOUT

logger = logging.getLogger(__name__)

# NHentai API endpoint
NHENTAI_API_URL = "https://nhentai.net/api"
CACHE_PREFIX_DOUJINSHI = "doujinshi_"
CACHE_PREFIX_SEARCH = "doujinshi_search_"

# Headers to avoid being blocked
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}


class DoujinshiService:
    """Service for fetching and managing doujinshi data from nhentai API"""
    
    @staticmethod
    def fetch_doujinshi(doujinshi_id: int, timeout: int = API_TIMEOUT) -> Optional[Dict[str, Any]]:
        """
        Fetch specific doujinshi by ID
        
        Args:
            doujinshi_id: ID of the doujinshi
            timeout: Request timeout in seconds
            
        Returns:
            Dictionary with doujinshi data or None if failed
        """
        cache_key = f"{CACHE_PREFIX_DOUJINSHI}{doujinshi_id}"
        cached = cache.get(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{NHENTAI_API_URL}/galleries/{doujinshi_id}",
                headers=HEADERS,
                timeout=timeout
            )
            response.raise_for_status()
            data = response.json()
            cache.set(cache_key, data, CACHE_TTL_VIEWER)
            return data
        except Exception as e:
            logger.error(f"Error fetching doujinshi {doujinshi_id}: {e}")
            return None
    
    @staticmethod
    def search_doujinshi(query: str, page: int = 1, timeout: int = API_TIMEOUT) -> Optional[Dict[str, Any]]:
        """
        Search for doujinshi by query
        
        Args:
            query: Search query (e.g., "tag:5 artist:1")
            page: Page number
            timeout: Request timeout in seconds
            
        Returns:
            Dictionary with search results
        """
        cache_key = f"{CACHE_PREFIX_SEARCH}{query}_{page}"
        cached = cache.get(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{NHENTAI_API_URL}/galleries/search",
                params={'query': query, 'page': page},
                headers=HEADERS,
                timeout=timeout
            )
            response.raise_for_status()
            data = response.json()
            cache.set(cache_key, data, CACHE_TTL_VIEWER)
            return data
        except Exception as e:
            logger.error(f"Error searching doujinshi: {e}")
            return {"result": [], "num_pages": 0}
    
    @staticmethod
    def get_recent_doujinshi(page: int = 1, timeout: int = API_TIMEOUT) -> Optional[Dict[str, Any]]:
        """
        Get recently uploaded doujinshi
        
        Args:
            page: Page number
            timeout: Request timeout in seconds
            
        Returns:
            Dictionary with recent doujinshi
        """
        cache_key = f"{CACHE_PREFIX_DOUJINSHI}recent_{page}"
        cached = cache.get(cache_key)
        if cached:
            return cached
        
        try:
            response = requests.get(
                f"{NHENTAI_API_URL}/galleries/search",
                params={'query': '', 'page': page},
                headers=HEADERS,
                timeout=timeout
            )
            response.raise_for_status()
            data = response.json()
            cache.set(cache_key, data, CACHE_TTL_VIEWER)
            return data
        except Exception as e:
            logger.error(f"Error fetching recent doujinshi: {e}")
            return {"result": [], "num_pages": 0}
    
    @staticmethod
    def parse_doujinshi_metadata(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Parse doujinshi data from API response
        
        Args:
            data: Raw doujinshi data from API
            
        Returns:
            Parsed metadata dictionary
        """
        try:
            return {
                'id': data.get('id'),
                'title': data.get('title', {}).get('display', 'Unknown'),
                'title_japanese': data.get('title', {}).get('japanese', ''),
                'pages': data.get('num_pages', 0),
                'cover_url': f"https://t.nhentai.net/galleries/{data.get('media_id')}/cover.jpg",
                'thumbnail_url': f"https://t.nhentai.net/galleries/{data.get('media_id')}/thumb.jpg",
                'tags': data.get('tags', []),
                'upload_date': data.get('upload_date'),
                'num_favorites': data.get('num_favorites', 0),
            }
        except Exception as e:
            logger.error(f"Error parsing doujinshi metadata: {e}")
            return None
    
    @staticmethod
    def get_page_url(media_id: int, page_num: int, total_pages: int) -> str:
        """
        Generate URL for a specific page
        
        Args:
            media_id: Media ID from doujinshi data
            page_num: Page number (1-indexed)
            total_pages: Total number of pages
            
        Returns:
            URL to the page image
        """
        # Determine image extension (typically jpg, but some may be png)
        ext = "jpg"
        return f"https://i.nhentai.net/galleries/{media_id}/{page_num}.{ext}"
