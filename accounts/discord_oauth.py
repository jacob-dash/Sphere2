"""Discord OAuth2 authentication views"""
import requests
from datetime import datetime, timedelta
from urllib.parse import urlencode
from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import DiscordProfile


def get_discord_oauth_url(request):
    """Generate Discord OAuth URL"""
    params = {
        "client_id": settings.DISCORD_CLIENT_ID,
        "redirect_uri": settings.DISCORD_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(settings.DISCORD_OAUTH_SCOPES),
    }
    return f"{settings.DISCORD_API_BASE_URL}/oauth2/authorize?{urlencode(params)}"


@login_required
def discord_connect(request):
    """Redirect user to Discord OAuth page"""
    oauth_url = get_discord_oauth_url(request)
    return redirect(oauth_url)


@login_required
def discord_callback(request):
    """Handle Discord OAuth callback"""
    code = request.GET.get("code")
    error = request.GET.get("error")

    if error:
        return render(request, "accounts/discord_error.html", {"error": error})

    if not code:
        return render(request, "accounts/discord_error.html", {"error": "No authorization code received"})

    # Exchange code for access token
    token_url = f"{settings.DISCORD_API_BASE_URL}/oauth2/token"
    token_data = {
        "client_id": settings.DISCORD_CLIENT_ID,
        "client_secret": settings.DISCORD_CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.DISCORD_REDIRECT_URI,
    }

    try:
        token_response = requests.post(token_url, data=token_data)
        token_response.raise_for_status()
        token_json = token_response.json()

        access_token = token_json.get("access_token")
        refresh_token = token_json.get("refresh_token")
        expires_in = token_json.get("expires_in", 604800)  # Default 7 days

        # Get user info from Discord
        user_url = f"{settings.DISCORD_API_BASE_URL}/users/@me"
        headers = {"Authorization": f"Bearer {access_token}"}
        user_response = requests.get(user_url, headers=headers)
        user_response.raise_for_status()
        user_data = user_response.json()

        discord_id = user_data.get("id")

        # Check if this Discord account is already linked to another user
        existing_profile = DiscordProfile.objects.filter(discord_id=discord_id).first()
        if existing_profile and existing_profile.user != request.user:
            # Discord account is linked to a different user - remove that link first
            existing_profile.delete()

        # Create or update Discord profile for current user
        discord_profile, created = DiscordProfile.objects.update_or_create(
            user=request.user,
            defaults={
                "discord_id": discord_id,
                "discord_username": user_data.get("username"),
                "discord_discriminator": user_data.get("discriminator", ""),
                "discord_email": user_data.get("email", ""),
                "discord_avatar_hash": user_data.get("avatar", ""),
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_expires_at": timezone.now() + timedelta(seconds=expires_in),
            }
        )

        # Redirect back to profile page
        return redirect("accounts:profile")

    except requests.RequestException as e:
        return render(request, "accounts/discord_error.html", {"error": str(e)})


@login_required
@require_http_methods(["POST"])
def discord_disconnect(request):
    """Disconnect Discord account from user"""
    try:
        discord_profile = request.user.discord_profile
        discord_profile.delete()
    except DiscordProfile.DoesNotExist:
        pass

    return redirect("accounts:profile")
