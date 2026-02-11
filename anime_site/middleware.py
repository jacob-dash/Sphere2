"""
Custom middleware for rate limiting and other scalability features.
"""
import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse

logger = logging.getLogger("anime")


class RateLimitMiddleware:
    """
    Global rate limiting middleware to prevent abuse.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not getattr(settings, "RATELIMIT_ENABLE", True):
            return self.get_response(request)

        # Exclude recon API endpoints from rate limiting (internal use)
        if request.path.startswith('/recon/api/ingest'):
            return self.get_response(request)

        # Rate limit authenticated users
        if request.user.is_authenticated:
            user_key = f"ratelimit_user_{request.user.id}"
            rate_limit = 1000  # 1000 requests per minute
            window = 60
        else:
            # Rate limit by IP for anonymous users
            ip = self.get_client_ip(request)
            user_key = f"ratelimit_ip_{ip}"
            rate_limit = 100  # 100 requests per minute
            window = 60

        # Check rate limit
        current = cache.get(user_key, 0)
        if current >= rate_limit:
            logger.warning(f"Rate limit exceeded for {user_key}")
            return HttpResponse(
                "Rate limit exceeded. Please try again later.",
                status=429,
                content_type="text/plain",
            )

        # Increment counter
        cache.set(user_key, current + 1, window)

        response = self.get_response(request)
        return response

    @staticmethod
    def get_client_ip(request):
        """Get client IP address."""
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            ip = x_forwarded_for.split(",")[0]
        else:
            ip = request.META.get("REMOTE_ADDR")
        return ip


class SecurityLogMiddleware:
    """Log security-relevant request metadata for admin review."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        try:
            if request.user.is_authenticated:
                path = request.path or ""
                if path.startswith("/static/") or path.startswith("/media/"):
                    return response

                # Import locally to avoid app-loading issues
                from accounts.models import SecurityLog

                headers = {}
                for key, value in request.META.items():
                    if key.startswith("HTTP_"):
                        if key in ("HTTP_COOKIE", "HTTP_AUTHORIZATION"):
                            continue
                        headers[key] = value

                ip_address = RateLimitMiddleware.get_client_ip(request)
                user_agent = request.META.get("HTTP_USER_AGENT", "")
                browser, os_name = self.parse_user_agent(user_agent)

                SecurityLog.objects.create(
                    user=request.user,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    browser=browser,
                    os=os_name,
                    headers=headers,
                    path=path,
                    method=request.method,
                )
        except Exception:
            # Never block requests due to logging failures
            logger.exception("SecurityLogMiddleware failed")

        return response

    @staticmethod
    def parse_user_agent(user_agent: str):
        ua = (user_agent or "").lower()

        # OS detection
        os_name = "Unknown"
        if "windows" in ua:
            match = re.search(r"windows nt ([0-9.]+)", ua)
            os_name = f"Windows {match.group(1)}" if match else "Windows"
        elif "android" in ua:
            match = re.search(r"android ([0-9.]+)", ua)
            os_name = f"Android {match.group(1)}" if match else "Android"
        elif "iphone" in ua or "ipad" in ua:
            match = re.search(r"os ([0-9_]+)", ua)
            version = match.group(1).replace("_", ".") if match else ""
            os_name = f"iOS {version}".strip()
        elif "mac os x" in ua:
            match = re.search(r"mac os x ([0-9_]+)", ua)
            version = match.group(1).replace("_", ".") if match else ""
            os_name = f"macOS {version}".strip()
        elif "linux" in ua:
            os_name = "Linux"

        # Browser detection
        browser = "Unknown"
        if "edg/" in ua:
            match = re.search(r"edg/([0-9.]+)", ua)
            browser = f"Edge {match.group(1)}" if match else "Edge"
        elif "opr/" in ua or "opera" in ua:
            match = re.search(r"(opr|opera)/([0-9.]+)", ua)
            browser = f"Opera {match.group(2)}" if match else "Opera"
        elif "chrome/" in ua and "safari" in ua:
            match = re.search(r"chrome/([0-9.]+)", ua)
            browser = f"Chrome {match.group(1)}" if match else "Chrome"
        elif "safari" in ua and "chrome" not in ua:
            match = re.search(r"version/([0-9.]+)", ua)
            browser = f"Safari {match.group(1)}" if match else "Safari"
        elif "firefox/" in ua:
            match = re.search(r"firefox/([0-9.]+)", ua)
            browser = f"Firefox {match.group(1)}" if match else "Firefox"

        return browser, os_name
