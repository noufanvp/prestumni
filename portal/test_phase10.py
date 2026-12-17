from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Notification, UserProfile
from .services import send_notification_email


User = get_user_model()


class NotificationCentreTests(TestCase):
    def setUp(self):
        self.alumni = User.objects.create_user(username="phase10_alumni", password="pw")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.save()
        self.other = User.objects.create_user(username="phase10_other", password="pw")
        self.client.force_login(self.alumni)

    def test_notification_is_private_and_can_be_read_deleted(self):
        own = Notification.objects.create(
            recipient=self.alumni,
            notification_type=Notification.TYPE_ADMIN_MESSAGE,
            title="Welcome",
            message="Hello",
            link_url=reverse("home"),
        )
        other = Notification.objects.create(
            recipient=self.other,
            notification_type=Notification.TYPE_ADMIN_MESSAGE,
            title="Private",
            message="Do not show",
        )
        response = self.client.get(reverse("notifications"))
        self.assertContains(response, "Welcome")
        self.assertNotContains(response, "Do not show")
        self.client.post(reverse("mark_notification_read", args=[own.id]))
        own.refresh_from_db()
        self.assertTrue(own.is_read)
        self.assertEqual(self.client.post(reverse("delete_notification", args=[other.id])).status_code, 404)
        self.client.post(reverse("delete_notification", args=[own.id]))
        self.assertFalse(Notification.objects.filter(pk=own.id).exists())

    def test_preferences_hide_optional_categories_but_not_admin_messages(self):
        Notification.objects.create(recipient=self.alumni, notification_type=Notification.TYPE_POST_LIKE, title="Like", message="Social")
        Notification.objects.create(recipient=self.alumni, notification_type=Notification.TYPE_ADMIN_MESSAGE, title="Admin", message="Important")
        self.client.post(reverse("update_notification_preferences"), {"social_enabled": "", "announcements_enabled": "on", "events_enabled": "on", "jobs_enabled": "on", "fundraising_enabled": "on"})
        response = self.client.get(reverse("notifications"))
        self.assertNotContains(response, ">Like<")
        self.assertContains(response, "Important")

    def test_admin_can_send_broadcast_but_alumni_cannot(self):
        self.assertEqual(self.client.post(reverse("administration_send_broadcast"), {"subject": "Nope", "message": "Nope", "scope": "all"}).status_code, 403)
        admin = User.objects.create_user(username="phase10_admin", password="pw")
        admin.profile.role = UserProfile.ROLE_ADMINISTRATION
        admin.profile.save()
        self.client.force_login(admin)
        response = self.client.post(reverse("administration_send_broadcast"), {"subject": "School update", "message": "Important update", "scope": "all"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Notification.objects.filter(recipient=self.alumni, title="School update").exists())

    @override_settings(EMAIL_HOST="", DEFAULT_FROM_EMAIL="")
    def test_email_fallback_is_non_blocking_when_smtp_is_not_configured(self):
        self.assertFalse(send_notification_email(self.alumni, "Test", "No SMTP configured"))
