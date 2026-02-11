from typing import Optional

from django.contrib.auth.models import User

from .models import UserPreference, SiteSetting


def get_user_preferences(user: User) -> Optional[UserPreference]:
    if not user or not user.is_authenticated:
        return None
    prefs, _ = UserPreference.objects.get_or_create(user=user)
    return prefs


def get_site_settings() -> SiteSetting:
    settings_obj, _ = SiteSetting.objects.get_or_create(id=1)
    return settings_obj
