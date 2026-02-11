from django.contrib.auth import views as auth_views
from django.urls import path

from .views import (
    SignupView,
    profile,
    agents,
    delete_agent,
    edit_agent,
    view_agent,
    hash_lookup,
    hash_compare,
    TwoFactorLoginView,
    two_factor_setup,
    two_factor_verify,
    two_factor_disable,
)
from .music_views import (
    music_library,
    upload_track,
    serve_track,
    get_tracks_json,
    delete_track,
)
from .discord_oauth import discord_connect, discord_callback, discord_disconnect

app_name = 'accounts'

urlpatterns = [
    path("signup/", SignupView.as_view(), name="signup"),
    path("profile/", profile, name="profile"),
    path("agents/", agents, name="agents"),
    path("agents/delete/<int:agent_id>/", delete_agent, name="delete_agent"),
    path("agents/edit/<int:agent_id>/", edit_agent, name="edit_agent"),
    path("agents/view/<int:agent_id>/", view_agent, name="view_agent"),
    path("hashes/", hash_lookup, name="hash_lookup"),
    path("hashes/compare/", hash_compare, name="hash_compare"),
    path("music/", music_library, name="music_library"),
    path("music/upload/", upload_track, name="upload_track"),
    path("music/track/<int:track_id>/", serve_track, name="serve_track"),
    path("music/tracks.json", get_tracks_json, name="get_tracks_json"),
    path("music/delete/<int:track_id>/", delete_track, name="delete_track"),
    # Discord OAuth
    path("discord/connect/", discord_connect, name="discord_connect"),
    path("discord/callback/", discord_callback, name="discord_callback"),
    path("discord/disconnect/", discord_disconnect, name="discord_disconnect"),
    # Two-Factor Authentication
    path("2fa/setup/", two_factor_setup, name="two_factor_setup"),
    path("2fa/verify/", two_factor_verify, name="two_factor_verify"),
    path("2fa/disable/", two_factor_disable, name="two_factor_disable"),
    path(
        "login/",
        TwoFactorLoginView.as_view(),
        name="login",
    ),
    path(
        "logout/",
        auth_views.LogoutView.as_view(template_name="registration/logged_out.html"),
        name="logout",
    ),
    path(
        "password/change/",
        auth_views.PasswordChangeView.as_view(
            template_name="registration/password_change.html",
            success_url="/accounts/password/change/done/",
        ),
        name="password_change",
    ),
    path(
        "password/change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="registration/password_change_done.html",
        ),
        name="password_change_done",
    ),
]
