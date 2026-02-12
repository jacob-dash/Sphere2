from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import redirect, render
from django.views import View
from django.core.paginator import Paginator
from django.core.cache import cache
from django.views.decorators.cache import cache_page
from django.utils import timezone

import pyotp
from urllib.parse import quote

from .forms import SignupForm, AgentForm
from anime.models import AniListAuth
from .utils import get_user_preferences, get_site_settings
from .models import Agent, HashMapping, UserTwoFactor


class TwoFactorLoginView(LoginView):
    template_name = "registration/login.html"
    authentication_form = AuthenticationForm

    def form_valid(self, form):
        user = form.get_user()
        two_factor = getattr(user, "two_factor_profile", None)
        if two_factor and two_factor.is_enabled:
            self.request.session["pre_2fa_user_id"] = user.id
            self.request.session["pre_2fa_next"] = self.get_success_url()
            return redirect("accounts:two_factor_verify")
        return super().form_valid(form)


@login_required
def two_factor_setup(request):
    two_factor, created = UserTwoFactor.objects.get_or_create(
        user=request.user,
        defaults={"secret": pyotp.random_base32()},
    )

    if two_factor.is_enabled:
        return redirect("accounts:profile")

    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        totp = pyotp.TOTP(two_factor.secret)
        if totp.verify(code, valid_window=1):
            two_factor.is_enabled = True
            two_factor.confirmed_at = timezone.now()
            two_factor.save(update_fields=["is_enabled", "confirmed_at", "updated_at"])
            return redirect("accounts:profile")

        return render(
            request,
            "accounts/2fa_setup.html",
            {
                "otp_uri": _build_otp_uri(request.user.username, two_factor.secret),
                "secret": two_factor.secret,
                "error": "Invalid code. Please try again.",
            },
        )

    return render(
        request,
        "accounts/2fa_setup.html",
        {
            "otp_uri": _build_otp_uri(request.user.username, two_factor.secret),
            "secret": two_factor.secret,
        },
    )


def two_factor_verify(request):
    user_id = request.session.get("pre_2fa_user_id")
    if not user_id:
        return redirect("accounts:login")

    user = User.objects.filter(id=user_id).first()
    if not user:
        request.session.pop("pre_2fa_user_id", None)
        return redirect("accounts:login")

    two_factor = getattr(user, "two_factor_profile", None)
    if not two_factor or not two_factor.is_enabled:
        request.session.pop("pre_2fa_user_id", None)
        return redirect("accounts:login")

    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        totp = pyotp.TOTP(two_factor.secret)
        if totp.verify(code, valid_window=1):
            login(request, user)
            next_url = request.session.pop("pre_2fa_next", None) or "home"
            request.session.pop("pre_2fa_user_id", None)
            return redirect(next_url)

        return render(request, "accounts/2fa_verify.html", {"error": "Invalid code. Please try again."})

    return render(request, "accounts/2fa_verify.html")


@login_required
def two_factor_disable(request):
    two_factor = getattr(request.user, "two_factor_profile", None)
    if not two_factor or not two_factor.is_enabled:
        return redirect("accounts:profile")

    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        totp = pyotp.TOTP(two_factor.secret)
        if totp.verify(code, valid_window=1):
            two_factor.is_enabled = False
            two_factor.confirmed_at = None
            two_factor.save(update_fields=["is_enabled", "confirmed_at", "updated_at"])
            return redirect("accounts:profile")

        return render(request, "accounts/2fa_disable.html", {"error": "Invalid code. Please try again."})

    return render(request, "accounts/2fa_disable.html")


def _build_otp_uri(username, secret):
    issuer = "Sphere"
    label = quote(f"{issuer}:{username}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"


def get_cached_active_users():
    """Get cached list of active users, invalidates every 1 hour"""
    cache_key = 'active_users_list'
    users = cache.get(cache_key)
    if users is None:
        users = User.objects.filter(is_active=True).order_by('username')
        cache.set(cache_key, users, 3600)  # Cache for 1 hour
    return users


class SignupView(View):
    def get(self, request):
        if not get_site_settings().allow_registration:
            return render(
                request,
                "registration/signup.html",
                {
                    "form": SignupForm(),
                    "registration_disabled": True,
                },
            )
        form = SignupForm()
        return render(request, "registration/signup.html", {"form": form})

    def post(self, request):
        if not get_site_settings().allow_registration:
            return render(
                request,
                "registration/signup.html",
                {
                    "form": SignupForm(),
                    "registration_disabled": True,
                },
                status=403,
            )
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("home")
        return render(request, "registration/signup.html", {"form": form})


@login_required
def profile(request):
    try:
        from .profile_forms import ProfileImageForm
        prefs = get_user_preferences(request.user)
        site_settings = get_site_settings()
        from .models import UserProfile
        user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
        image_form = ProfileImageForm(request.POST or None, request.FILES or None, instance=user_profile)

        if request.method == "POST":
            print("[DEBUG] POST data:", request.POST)
            print("[DEBUG] FILES:", request.FILES)
            if "profile_image" in request.FILES:
                if image_form.is_valid():
                    image_form.save()
            if "allow_nsfw" in request.POST:
                allow_nsfw = request.POST.get("allow_nsfw") == "on"
                if prefs:
                    prefs.allow_nsfw = allow_nsfw
                    prefs.save(update_fields=["allow_nsfw", "updated_at"])
            if request.user.is_superuser and "allow_registration" in request.POST:
                site_settings.allow_registration = request.POST.get("allow_registration") == "on"
                site_settings.save(update_fields=["allow_registration", "updated_at"])
            return redirect("accounts:profile")

        has_oauth = AniListAuth.objects.select_related("user").filter(user=request.user).exists()
        two_factor_enabled = False
        two_factor_profile = getattr(request.user, "two_factor_profile", None)
        if two_factor_profile:
            two_factor_enabled = two_factor_profile.is_enabled
        return render(
            request,
            "accounts/profile.html",
            {
                "has_oauth": has_oauth,
                "allow_nsfw": bool(prefs.allow_nsfw) if prefs else False,
                "two_factor_enabled": two_factor_enabled,
                "allow_registration": bool(site_settings.allow_registration),
                "profile_image_form": image_form,
                "user_profile": user_profile,
            },
        )
    except Exception as e:
        import traceback
        print("[PROFILE ERROR]", e)
        traceback.print_exc()
        return render(request, "accounts/profile.html", {
            "has_oauth": False,
            "allow_nsfw": False,
            "two_factor_enabled": False,
            "allow_registration": False,
            "profile_image_form": None,
            "user_profile": None,
            "error": str(e),
        })


@login_required
def agents(request):
    if request.method == "POST":
        form = AgentForm(request.POST)
        if form.is_valid():
            agent = form.save(commit=False)
            agent.created_by = request.user
            agent.save()
            cache.delete('agents_list_superuser')  # Invalidate agent cache
            return redirect("accounts:agents")
    else:
        form = AgentForm()

    # Filter agents: superusers see all, regular users only see their handled agents
    # Use select_related to avoid N+1 queries for handler_user FK
    agents_query = Agent.objects.select_related('handler_user', 'created_by')
    if not request.user.is_superuser:
        agents_query = agents_query.filter(handler_user=request.user)
    
    # Pagination
    paginator = Paginator(agents_query, 18)  # 18 agents per page
    page = request.GET.get('page', 1)
    agents_page = paginator.get_page(page)
    
    # Calculate pagination info
    current_page = agents_page.number
    last_page = agents_page.paginator.num_pages
    has_next = agents_page.has_next()
    has_prev = agents_page.has_previous()
    prev_page = max(1, current_page - 1)
    next_page = current_page + 1
    
    # Fetch only active users for dropdown
    all_users = get_cached_active_users()
    
    return render(
        request,
        "accounts/agents.html",
        {
            "form": form,
            "agents": agents_page,
            "all_users": all_users,
            "current_page": current_page,
            "last_page": last_page,
            "has_next": has_next,
            "has_prev": has_prev,
            "prev_page": prev_page,
            "next_page": next_page,
        },
    )


@login_required
def delete_agent(request, agent_id):
    if request.method == "POST":
        agent = Agent.objects.filter(id=agent_id).first()
        if agent:
            # Check permission: superuser or handler_user
            if request.user.is_superuser or agent.handler_user == request.user:
                agent.delete()
                cache.delete('agents_list_superuser')  # Invalidate cache
    return redirect("accounts:agents")


@login_required
def edit_agent(request, agent_id):
    agent = Agent.objects.filter(id=agent_id).first()
    if not agent:
        return redirect("accounts:agents")
    
    # Check permission
    if not request.user.is_superuser and agent.handler_user != request.user:
        return redirect("accounts:agents")
    
    if request.method == "POST":
        form = AgentForm(request.POST, instance=agent)
        if form.is_valid():
            form.save()
            cache.delete('agents_list_superuser')  # Invalidate cache
            return redirect("accounts:agents")
    
    return redirect("accounts:agents")


@login_required
def view_agent(request, agent_id):
    agent = Agent.objects.filter(id=agent_id).first()
    if not agent:
        return redirect("accounts:agents")
    
    # Check permission
    if not request.user.is_superuser and agent.handler_user != request.user:
        return redirect("accounts:agents")
    
    return render(request, "accounts/agent_detail.html", {"agent": agent})


@login_required
def hash_lookup(request):
    """Hash lookup and comparison tool"""
    query = request.GET.get("q", "").strip()
    search_type = request.GET.get("type", "hash")  # hash or name
    results = []
    stats = {}
    
    if query:
        if search_type == "hash":
            # Search by hash (partial or full match)
            results = HashMapping.objects.filter(
                hash_value__icontains=query
            ).order_by("hash_value", "display_name")[:100]
        else:
            # Search by display name
            results = HashMapping.objects.filter(
                display_name__icontains=query
            ).order_by("display_name", "hash_value")[:100]
        
        # Get statistics
        if results:
            unique_hashes = results.values("hash_value").distinct().count()
            unique_names = results.values("display_name").distinct().count()
            stats = {
                "total_matches": results.count(),
                "unique_hashes": unique_hashes,
                "unique_names": unique_names,
            }
    
    # Get total counts
    total_mappings = HashMapping.objects.count()
    total_unique_hashes = HashMapping.objects.values("hash_value").distinct().count()
    
    context = {
        "query": query,
        "search_type": search_type,
        "results": results,
        "stats": stats,
        "total_mappings": total_mappings,
        "total_unique_hashes": total_unique_hashes,
    }
    
    return render(request, "accounts/hash_lookup.html", context)


@login_required
def hash_compare(request):
    """Compare multiple hashes or names to find common/different entries"""
    input_text = request.POST.get("input_text", "").strip() if request.method == "POST" else ""
    compare_type = request.POST.get("compare_type", "hash")
    results = {}
    
    if input_text:
        # Split by newlines or commas
        items = [
            item.strip()
            for line in input_text.split("\n")
            for item in line.split(",")
            if item.strip()
        ]
        
        for item in items:
            if compare_type == "hash":
                matches = HashMapping.objects.filter(
                    hash_value__iexact=item
                ).values_list("display_name", flat=True)
            else:
                matches = HashMapping.objects.filter(
                    display_name__iexact=item
                ).values_list("hash_value", flat=True)
            
            results[item] = list(matches)
    
    context = {
        "input_text": input_text,
        "compare_type": compare_type,
        "results": results,
    }
    
    return render(request, "accounts/hash_compare.html", context)


@login_required
def discord_error(request):
    error = request.GET.get("error", "Unknown error occurred.")
    return render(request, "accounts/discord_error.html", {"error": error})
