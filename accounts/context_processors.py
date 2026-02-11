"""
Context processor for adding random cute images (qts) to template context.
"""
import os
import random
from django.conf import settings

from .utils import get_user_preferences, get_site_settings


def random_qt(request):
    """
    Add a random cute image (qt) to template context for logged-in users.
    
    Returns dict with 'qt_image' key containing relative path to a random image.
    Only includes qt_image if user is authenticated.
    """
    context = {}
    
    if request.user.is_authenticated:
        qts_dir = settings.BASE_DIR / "static" / "qts"
        
        # Get all image files
        image_extensions = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
        images = [
            f
            for f in os.listdir(qts_dir)
            if os.path.splitext(f)[1].lower() in image_extensions
        ]
        
        if images:
            random_image = random.choice(images)
            context["qt_image"] = f"/static/qts/{random_image}"
    
    return context


def user_preferences(request):
    """Add user preferences to template context."""
    prefs = get_user_preferences(request.user)
    site_settings = get_site_settings()
    return {
        "allow_nsfw": bool(prefs.allow_nsfw) if prefs else False,
        "allow_registration": bool(site_settings.allow_registration),
    }
