
from django.shortcuts import redirect
import requests
from datetime import datetime, timedelta
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from accounts.models import DiscordProfile

@login_required
def discord_connect(request):
    """Redirect user to Discord OAuth page"""
    print("discord_connect called: start")
    from django.conf import settings
    print("discord_connect: imported settings")
    params = {
        "client_id": settings.DISCORD_CLIENT_ID,
        "redirect_uri": settings.DISCORD_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(settings.DISCORD_OAUTH_SCOPES),
    }
    print(f"discord_connect: params={params}")
    oauth_url = f"{settings.DISCORD_API_BASE_URL}/oauth2/authorize?{urlencode(params)}"
    print(f"discord_connect: oauth_url={oauth_url}")
    return redirect(oauth_url)
"""Discord OAuth2 authentication views"""
import requests
from datetime import datetime, timedelta
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
@login_required
@require_http_methods(["GET"])
@csrf_exempt
def discord_callback(request):
    print("DISCORD CALLBACK ENTRY: callback view is executing!")
    """Handle Discord OAuth callback"""
    print(f"DISCORD CALLBACK: user={request.user} authenticated={getattr(request.user, 'is_authenticated', None)}")
    import logging
    logger = logging.getLogger("discord_oauth")
    print(f"DISCORD CALLBACK: user={request.user} authenticated={request.user.is_authenticated}")
    if not request.user.is_authenticated:
        print("Discord callback: user not authenticated")
        logger.error("Discord callback: user not authenticated")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": "User not authenticated for Discord OAuth."
        })
    print("Step 1: Callback triggered")
    code = request.GET.get("code")
    error = request.GET.get("error")
    print(f"Step 2: code={code}, error={error}")
    if error:
        print(f"Step 3: Error received: {error}")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": error
        })
    if not code:
        print("Step 4: No code received")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": "No authorization code received"
        })
    token_url = f"{settings.DISCORD_API_BASE_URL}/oauth2/token"
    token_data = {
        "client_id": settings.DISCORD_CLIENT_ID,
        "client_secret": settings.DISCORD_CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.DISCORD_REDIRECT_URI,
    }
    try:
        print("Step 5: Exchanging code for access token...")
        token_response = requests.post(token_url, data=token_data)
        print(f"Step 6: Token response status: {token_response.status_code}, body: {token_response.text}")
        token_response.raise_for_status()
        token_json = token_response.json()
        access_token = token_json.get("access_token")
        refresh_token = token_json.get("refresh_token")
        expires_in = token_json.get("expires_in", 604800)
        print(f"Step 7: access_token={access_token}, refresh_token={refresh_token}")
        if not access_token:
            print("Step 8: No access token received")
            return render(request, "accounts/discord_callback_result.html", {
                "success": False,
                "error": "No access token received from Discord"
            })
        user_url = f"{settings.DISCORD_API_BASE_URL}/users/@me"
        headers = {"Authorization": f"Bearer {access_token}"}
        user_response = requests.get(user_url, headers=headers)
        print(f"Step 9: User response status: {user_response.status_code}, body: {user_response.text}")
        user_response.raise_for_status()
        user_data = user_response.json()
        discord_id = user_data.get("id")
        print(f"Step 10: discord_id={discord_id}")
        if not discord_id:
            print("Step 11: No Discord user ID found")
            return render(request, "accounts/discord_callback_result.html", {
                "success": False,
                "error": "No Discord user ID found"
            })
        existing_profile = DiscordProfile.objects.filter(discord_id=discord_id).first()
        if existing_profile and existing_profile.user != request.user:
            print(f"Step 12: Discord account {discord_id} already linked to another user. Removing old link.")
            existing_profile.delete()
        import time
        from django.db import transaction, DatabaseError
        max_retries = 10
        for attempt in range(max_retries):
            try:
                print(f"Step 12b: Attempting update_or_create for user {request.user} with discord_id {discord_id}, attempt {attempt+1}")
                with transaction.atomic():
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
                print(f"Step 13: Discord profile updated for user {request.user}. created={created} profile={discord_profile}")
                logger.info(f"Step 13: Discord profile updated for user {request.user}. created={created} profile={discord_profile}")
                print("Step 13b: Callback completed, rendering result page.")
                logger.info("Step 13b: Callback completed, rendering result page.")
                break
            except DatabaseError as e:
                if 'Deadlock found when trying to get lock' in str(e):
                    print(f"Step 13 DEADLOCK: Deadlock detected on attempt {attempt+1}, retrying...")
                    time.sleep(2 + attempt)
                    continue
                else:
                    print(f"Step 13 ERROR: DatabaseError during update_or_create: {e}")
                    import traceback
                    traceback.print_exc()
                    return render(request, "accounts/discord_callback_result.html", {
                        "success": False,
                        "error": f"Database error during profile linking: {e}"
                    })
            except Exception as e:
                print(f"Step 13 ERROR: Exception during update_or_create: {e}")
                import traceback
                traceback.print_exc()
                return render(request, "accounts/discord_callback_result.html", {
                    "success": False,
                    "error": f"Exception during profile linking: {e}"
                })
        else:
            return render(request, "accounts/discord_callback_result.html", {
                "success": False,
                "error": "Deadlock could not be resolved after retries."
            })
        return render(request, "accounts/discord_callback_result.html", {
            "success": True,
            "error": None
        })
    except requests.RequestException as e:
        print(f"Step 14: Exception during Discord OAuth: {e}")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": str(e)
        })
        # ...existing code...
    """Handle Discord OAuth callback"""
    import logging
    logger = logging.getLogger("discord_oauth")
    if not request.user.is_authenticated:
        print("Discord callback: user not authenticated")
        logger.error("Discord callback: user not authenticated")
        return redirect("/accounts/discord/error/?error=User not authenticated for Discord OAuth.")
    print(f"Discord callback triggered. code={request.GET.get('code')}, error={request.GET.get('error')}, user={request.user}")
    logger.info(f"Discord callback triggered. code={request.GET.get('code')}, error={request.GET.get('error')}, user={request.user}")
    code = request.GET.get("code")
    error = request.GET.get("error")

    if error:
        logger.error(f"Discord OAuth error: {error}")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": error
        })

    if not code:
        logger.error("No authorization code received in Discord callback.")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": "No authorization code received"
        })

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
        logger.info("Exchanging code for access token...")
        token_response = requests.post(token_url, data=token_data)
        logger.info(f"Token response status: {token_response.status_code}, body: {token_response.text}")
        token_response.raise_for_status()
        token_json = token_response.json()

        access_token = token_json.get("access_token")
        refresh_token = token_json.get("refresh_token")
        expires_in = token_json.get("expires_in", 604800)  # Default 7 days

        if not access_token:
            logger.error("No access token received from Discord.")
            return redirect("/accounts/discord/error/?error=No access token received from Discord")

        # Get user info from Discord
        user_url = f"{settings.DISCORD_API_BASE_URL}/users/@me"
        headers = {"Authorization": f"Bearer {access_token}"}
        user_response = requests.get(user_url, headers=headers)
        logger.info(f"User response status: {user_response.status_code}, body: {user_response.text}")
        user_response.raise_for_status()
        user_data = user_response.json()

        discord_id = user_data.get("id")

        if not discord_id:
            logger.error("No Discord user ID found in user data.")
            return render(request, "accounts/discord_callback_result.html", {
                "success": False,
                "error": "No Discord user ID found"
            })

        # Check if this Discord account is already linked to another user
        existing_profile = DiscordProfile.objects.filter(discord_id=discord_id).first()
        if existing_profile and existing_profile.user != request.user:
            logger.warning(f"Discord account {discord_id} already linked to another user. Removing old link.")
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

        logger.info(f"Discord profile updated for user {request.user}. Showing result page.")
        return render(request, "accounts/discord_callback_result.html", {
            "success": True,
            "error": None
        })

    except requests.RequestException as e:
        logger.error(f"Exception during Discord OAuth: {e}")
        return render(request, "accounts/discord_callback_result.html", {
            "success": False,
            "error": str(e)
        })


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
