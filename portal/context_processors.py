from .models import ChatGroupRead, ChatMessage, Notification, NotificationPreference, UserProfile, get_or_create_profile
from .services import sync_upcoming_event_reminders


def user_role_context(request):
    """Expose the current user's profile, role label, role choices, and notifications to templates."""
    base = {
        "portal_roles": UserProfile.ROLE_CHOICES,
        "header_notifications": [],
        "unread_notification_count": 0,
        "unread_messages_count": 0,
    }

    if not getattr(request, "user", None) or not request.user.is_authenticated:
        base.update(
            {
                "user_profile": None,
                "user_role_label": "",
                "user_role": None,
            }
        )
        return base

    profile = get_or_create_profile(request.user)
    sync_upcoming_event_reminders(request.user)
    preferences, _ = NotificationPreference.objects.get_or_create(user=request.user)
    disabled = []
    if not preferences.announcements_enabled:
        disabled.append(Notification.TYPE_ANNOUNCEMENT)
    if not preferences.events_enabled:
        disabled.extend([Notification.TYPE_REMINDER, Notification.TYPE_SCHEDULE_UPDATE, Notification.TYPE_NEW_EVENT, Notification.TYPE_CHECKIN])
    if not preferences.social_enabled:
        disabled.extend([Notification.TYPE_POST_LIKE, Notification.TYPE_POST_COMMENT, Notification.TYPE_POST_FOLLOW, Notification.TYPE_REEL_INTERACTION])
    if not preferences.jobs_enabled:
        disabled.extend([Notification.TYPE_JOB_APPLICATION, Notification.TYPE_APPLICATION_STATUS, Notification.TYPE_JOB_APPROVAL])
    if not preferences.fundraising_enabled:
        disabled.extend([Notification.TYPE_SPONSORSHIP, Notification.TYPE_CAMPAIGN, Notification.TYPE_VOLUNTEER])
    visible = Notification.objects.filter(recipient=request.user).exclude(notification_type__in=disabled)
    recent_notifications = list(visible.select_related("event")[:8])
    unread_count = visible.filter(is_read=False).count()
    unread_messages_count = ChatMessage.objects.filter(recipient=request.user, is_read=False).count()
    read_map = dict(
        ChatGroupRead.objects.filter(user=request.user).values_list("group_id", "last_read_at")
    )
    for grp_id in request.user.chat_groups.values_list("id", flat=True):
        grp_qs = ChatMessage.objects.filter(group_id=grp_id).exclude(sender=request.user)
        last_read = read_map.get(grp_id)
        if last_read:
            grp_qs = grp_qs.filter(created_at__gt=last_read)
        unread_messages_count += grp_qs.count()

    base.update(
        {
            "user_profile": profile,
            "user_role_label": profile.get_role_display(),
            "user_role": profile.role,
            "header_notifications": recent_notifications,
            "unread_notification_count": unread_count,
            "unread_messages_count": unread_messages_count,
        }
    )
    return base
