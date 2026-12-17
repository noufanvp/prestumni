from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect
from django.urls import reverse

from .models import get_or_create_profile


class PortalLoginRequiredMiddleware:
    """Require authentication for all portal pages except login, logout, admin, and static/media."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated):
            path = request.path
            exempt_prefixes = tuple(
                prefix
                for prefix in (
                    getattr(settings, "STATIC_URL", None),
                    getattr(settings, "MEDIA_URL", None),
                    "/admin/",
                )
                if prefix
            )
            if not path.startswith(exempt_prefixes):
                login_url = reverse("login")
                exempt_paths = {
                    login_url,
                    reverse("logout"),
                }
                if path not in exempt_paths:
                    return redirect_to_login(request.get_full_path(), login_url)

        return self.get_response(request)


class ForcePasswordChangeMiddleware:
    """Redirect authenticated users with must_change_password=True to change_password."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            path = request.path
            exempt_prefixes = tuple(
                prefix
                for prefix in (
                    getattr(settings, "STATIC_URL", None),
                    getattr(settings, "MEDIA_URL", None),
                    "/admin/",
                )
                if prefix
            )
            if not path.startswith(exempt_prefixes):
                change_url = reverse("change_password")
                exempt_paths = {
                    change_url,
                    reverse("logout"),
                    reverse("login"),
                    reverse("notification_feed"),
                }

                if path not in exempt_paths:
                    profile = get_or_create_profile(user)
                    if profile.must_change_password:
                        return redirect(change_url)

        return self.get_response(request)
