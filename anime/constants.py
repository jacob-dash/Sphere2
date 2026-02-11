"""
Configuration constants for the anime application.
"""

# Cache TTL (Time To Live) in seconds
CACHE_TTL_VIEWER = 300  # 5 minutes
CACHE_TTL_LIST_PAGE = 600  # 10 minutes
CACHE_TTL_STATUS_COUNT = 3600  # 1 hour
CACHE_TTL_CALENDAR = 600  # 10 minutes

# Pagination
DEFAULT_PAGE_SIZE = 48
MAX_PAGE_SIZE = 100

# API Configuration
ANILIST_API_URL = "https://graphql.anilist.co"
ANILIST_OAUTH_TOKEN_URL = "https://anilist.co/api/v2/oauth/token"
ANILIST_OAUTH_AUTHORIZE_URL = "https://anilist.co/api/v2/oauth/authorize"
API_TIMEOUT = 30

# Status Options
STATUS_OPTIONS = [
    {"value": "CURRENT", "label": "Watching"},
    {"value": "COMPLETED", "label": "Completed"},
    {"value": "PLANNING", "label": "Planning"},
    {"value": "PAUSED", "label": "On Hold"},
    {"value": "DROPPED", "label": "Dropped"},
    {"value": "REPEATING", "label": "Rewatching"},
]

# Cache Key Prefixes
CACHE_PREFIX_VIEWER = "anilist_viewer"
CACHE_PREFIX_LIST_PAGE = "anilist_list_page"
CACHE_PREFIX_STATUS_COUNT = "anilist_status_count"
CACHE_PREFIX_USER_LISTS = "anilist_user_lists"
