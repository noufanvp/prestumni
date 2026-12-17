"""Domain services for Phase 3 Events, Reunions, Reminders, and Notifications."""

from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import (
    Event,
    EventReminder,
    EventRSVP,
    Notification,
    UserProfile,
    get_or_create_profile,
    normalize_batch_value,
)

User = get_user_model()


def send_notification_email(recipient, subject, message):
    """Best-effort email delivery; the portal remains usable without SMTP settings."""
    if not getattr(settings, "EMAIL_HOST", "") or not getattr(settings, "DEFAULT_FROM_EMAIL", "") or not recipient.email:
        return False
    body = render_to_string("portal/email/notification.txt", {"subject": subject, "message": message})
    try:
        EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient.email]).send(fail_silently=True)
        return True
    except Exception:
        return False


def format_time_12h(time_obj):
    """Format a time object as '10:30 AM' without platform-specific %-I."""
    if not time_obj:
        return ""
    formatted = time_obj.strftime("%I:%M %p")
    return formatted.lstrip("0")


def can_manage_school_events(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return get_or_create_profile(user).has_role(
        UserProfile.ROLE_PRINCIPAL,
        UserProfile.ROLE_ADMINISTRATION,
    )


def can_create_reunion(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return get_or_create_profile(user).has_role(
        UserProfile.ROLE_ALUMNI,
        UserProfile.ROLE_ADMINISTRATION,
    )


def can_delete_event(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return get_or_create_profile(user).has_role(UserProfile.ROLE_ADMINISTRATION)


def can_edit_event(user, event):
    """Admins can edit any event; Principal can edit school events; Reunion organizers can edit their reunions."""
    if not user or not user.is_authenticated:
        return False
    if can_delete_event(user):
        return True
    profile = get_or_create_profile(user)
    if event.category == Event.CATEGORY_SCHOOL and profile.is_principal:
        return True
    if event.category == Event.CATEGORY_REUNION and event.created_by_id == user.id:
        return True
    return False


def can_post_event_announcement(user, event):
    if not user or not user.is_authenticated:
        return False
    if can_edit_event(user, event):
        return True
    if event.created_by_id == user.id:
        return True
    return False


def can_manage_checkin(user, event):
    if not user or not user.is_authenticated or event.category != Event.CATEGORY_REUNION:
        return False
    return can_delete_event(user) or event.created_by_id == user.id


def matching_batch_alumni_users(event):
    """Return User objects for alumni whose batch matches this reunion's batch."""
    key = event.normalized_batch_key
    if not key:
        return []
    matched = []
    profiles = UserProfile.objects.select_related("user").filter(role=UserProfile.ROLE_ALUMNI)
    for prof in profiles:
        if normalize_batch_value(prof.batch) == key:
            matched.append(prof.user)
    return matched


def _event_interested_users(event, include_batch_alumni=False, exclude_user_id=None):
    user_ids = set(
        EventRSVP.objects.filter(
            event=event,
            status__in=(EventRSVP.STATUS_ATTENDING, EventRSVP.STATUS_INTERESTED),
        ).values_list("user_id", flat=True)
    )
    user_ids.update(
        EventReminder.objects.filter(event=event).values_list("user_id", flat=True)
    )
    if include_batch_alumni and event.category == Event.CATEGORY_REUNION:
        for u in matching_batch_alumni_users(event):
            user_ids.add(u.id)
    if exclude_user_id:
        user_ids.discard(exclude_user_id)
    if not user_ids:
        return []
    return list(User.objects.filter(id__in=user_ids))


def notify_event_schedule_change(event, previous_snapshot, actor=None):
    """Create notifications when event date, time, or venue changes."""
    changes = []
    if previous_snapshot.get("event_date") != event.event_date:
        old_d = previous_snapshot["event_date"].strftime("%b %d, %Y")
        new_d = event.event_date.strftime("%b %d, %Y")
        changes.append(f"Date changed from {old_d} to {new_d}")
    if previous_snapshot.get("event_time") != event.event_time:
        old_t = format_time_12h(previous_snapshot.get("event_time")) or "TBA"
        new_t = format_time_12h(event.event_time) or "TBA"
        changes.append(f"Time changed from {old_t} to {new_t}")
    if previous_snapshot.get("location", "") != (event.location or ""):
        old_loc = previous_snapshot.get("location") or "TBA"
        new_loc = event.location or "TBA"
        changes.append(f"Venue changed from {old_loc} to {new_loc}")

    if not changes:
        return 0

    recipients = _event_interested_users(
        event,
        include_batch_alumni=True,
        exclude_user_id=actor.id if actor and actor.is_authenticated else None,
    )
    if not recipients:
        return 0

    detail_url = reverse("event_detail", args=[event.id])
    summary = "; ".join(changes) + "."
    notifications = [
        Notification(
            recipient=user,
            event=event,
            notification_type=Notification.TYPE_SCHEDULE_UPDATE,
            title=f"Schedule Update: {event.title}",
            message=summary,
            link_url=detail_url,
        )
        for user in recipients
    ]
    Notification.objects.bulk_create(notifications)
    return len(notifications)


def notify_event_announcement(announcement, actor=None):
    """Notify attending, interested, reminder, and batch alumni users of an announcement."""
    event = announcement.event
    recipients = _event_interested_users(
        event,
        include_batch_alumni=True,
        exclude_user_id=actor.id if actor and actor.is_authenticated else None,
    )
    if not recipients:
        return 0

    detail_url = reverse("event_detail", args=[event.id])
    notifications = [
        Notification(
            recipient=user,
            event=event,
            notification_type=Notification.TYPE_ANNOUNCEMENT,
            title=f"{event.title}: {announcement.title}",
            message=announcement.message[:260],
            link_url=detail_url,
        )
        for user in recipients
    ]
    Notification.objects.bulk_create(notifications)
    return len(notifications)


def notify_batch_reunion_created(event, actor=None):
    """Notify alumni of the matching batch when a new batch reunion is published."""
    if event.category != Event.CATEGORY_REUNION:
        return 0
    recipients = matching_batch_alumni_users(event)
    if actor and actor.is_authenticated:
        recipients = [u for u in recipients if u.id != actor.id]
    if not recipients:
        return 0

    detail_url = reverse("event_detail", args=[event.id])
    date_label = event.event_date.strftime("%b %d, %Y")
    batch_label = event.batch or event.passing_out_year or "your batch"
    notifications = [
        Notification(
            recipient=user,
            event=event,
            notification_type=Notification.TYPE_NEW_EVENT,
            title=f"New Reunion for {batch_label}: {event.title}",
            message=f"Scheduled on {date_label} at {event.location or 'Campus'}.",
            link_url=detail_url,
        )
        for user in recipients
    ]
    Notification.objects.bulk_create(notifications)
    return len(notifications)


def sync_upcoming_event_reminders(user):
    """Idempotently generate due reminder notifications for an authenticated user."""
    if not user or not user.is_authenticated:
        return

    now = timezone.localtime()
    today = now.date()

    # 1. Explicit reminders set by the user
    reminders = EventReminder.objects.select_related("event").filter(
        user=user,
        notified=False,
        event__event_date__gte=today,
    )
    for rem in reminders:
        ev = rem.event
        event_time = ev.event_time or datetime.min.time().replace(hour=9)
        event_dt = timezone.make_aware(
            datetime.combine(ev.event_date, event_time),
            timezone.get_current_timezone(),
        )
        trigger_dt = event_dt - timedelta(hours=rem.hours_before)
        if now >= trigger_dt:
            dedupe = f"reminder:custom:{user.id}:{ev.id}:{ev.event_date.isoformat()}:{rem.hours_before}"
            if not Notification.objects.filter(recipient=user, dedupe_key=dedupe).exists():
                time_part = f" at {format_time_12h(ev.event_time)}" if ev.event_time else ""
                Notification.objects.create(
                    recipient=user,
                    event=ev,
                    notification_type=Notification.TYPE_REMINDER,
                    title=f"Upcoming Reminder: {ev.title}",
                    message=f"Starts on {ev.event_date.strftime('%b %d, %Y')}{time_part} at {ev.location or 'Campus'}.",
                    link_url=reverse("event_detail", args=[ev.id]),
                    dedupe_key=dedupe,
                )
            rem.notified = True
            rem.save(update_fields=["notified"])

    # 2. Automatic 48-hour reminders for Attending / Interested RSVPs
    window_end = today + timedelta(days=2)
    rsvps = EventRSVP.objects.select_related("event").filter(
        user=user,
        status__in=(EventRSVP.STATUS_ATTENDING, EventRSVP.STATUS_INTERESTED),
        event__event_date__gte=today,
        event__event_date__lte=window_end,
    )
    for rsvp in rsvps:
        ev = rsvp.event
        dedupe = f"reminder:rsvp:{user.id}:{ev.id}:{ev.event_date.isoformat()}"
        if not Notification.objects.filter(recipient=user, dedupe_key=dedupe).exists():
            days_left = (ev.event_date - today).days
            when_text = "Today" if days_left == 0 else ("Tomorrow" if days_left == 1 else f"In {days_left} days")
            time_part = f" at {format_time_12h(ev.event_time)}" if ev.event_time else ""
            Notification.objects.create(
                recipient=user,
                event=ev,
                notification_type=Notification.TYPE_REMINDER,
                title=f"Event Reminder ({when_text}): {ev.title}",
                message=f"{ev.event_date.strftime('%b %d, %Y')}{time_part} · {ev.location or 'Campus'}",
                link_url=reverse("event_detail", args=[ev.id]),
                dedupe_key=dedupe,
            )
