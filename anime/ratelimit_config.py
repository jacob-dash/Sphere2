"""
Rate limiting configuration for Anime Calendar API.

Add to views to limit requests per IP or user.

Usage:
    @ratelimit(key='ip', rate='100/h')
    def view_name(request):
        ...
"""

from django.http import HttpResponse
from django_ratelimit.decorators import ratelimit


def ratelimit_exceeded(request, exception):
    """Handle rate limit exceeded."""
    return HttpResponse(
        "Too many requests. Please try again later.",
        status=429,
    )


# Example configurations:
# key='ip' - Rate limit per IP address
# key='user' - Rate limit per authenticated user
# key='user_or_ip' - User if authenticated, IP if anonymous
# rate='10/m' - 10 requests per minute
# rate='100/h' - 100 requests per hour
# rate='1000/d' - 1000 requests per day


# To use, decorate your views:
# 
# from django_ratelimit.decorators import ratelimit
# 
# @ratelimit(key='ip', rate='100/h')
# def calendar(request):
#     ...
#
# Or use in urlpatterns:
#
# from django.views.decorators.cache import cache_page
# from django_ratelimit.decorators import ratelimit
#
# urlpatterns = [
#     ratelimit(key='ip', rate='100/h')(view),
# ]
