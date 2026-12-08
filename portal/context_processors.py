from django.conf import settings

from .models import Notification, UserProfile, get_or_create_profile
from .services import sync_upcoming_event_reminders


def user_role_context(request):
    """Expose the current user's profile, role label, role choices, and notifications to templates."""
    base = {
        "portal_roles": UserProfile.ROLE_CHOICES,
        "allow_role_switch": settings.DEBUG,
        "header_notifications": [],
        "unread_notification_count": 0,
    }

    if not getattr(request, "user", None) or not request.user.is_authenticated:
        base.update(
            {
                "user_profile": None,
                "user_role_label": "Guest",
                "user_role": None,
            }
        )
        return base

    profile = get_or_create_profile(request.user)
    sync_upcoming_event_reminders(request.user)
    recent_notifications = list(
        Notification.objects.filter(recipient=request.user).select_related("event")[:8]
    )
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()

    base.update(
        {
            "user_profile": profile,
            "user_role_label": profile.get_role_display(),
            "user_role": profile.role,
            "header_notifications": recent_notifications,
            "unread_notification_count": unread_count,
        }
    )
    return base
