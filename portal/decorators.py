from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden

from .models import get_or_create_profile


def role_required(*allowed_roles):
    """Restrict a view to authenticated users whose UserProfile.role is in allowed_roles."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
            profile = get_or_create_profile(request.user)
            if not profile.has_role(*allowed_roles):
                return HttpResponseForbidden("You do not have permission to access this page.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
