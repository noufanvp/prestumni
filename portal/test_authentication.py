from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import UserProfile

User = get_user_model()


class DemoLoginTests(TestCase):
    def setUp(self):
        self.alumni = User.objects.create_user(
            username="login_alumni",
            email="alumni@example.com",
            password="Alumni-demo-Password-123!",
        )
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.save(update_fields=["role"])
        self.admin = User.objects.create_user(
            username="login_admin",
            email="admin@example.com",
            password="Admin-demo-Password-123!",
        )
        self.admin.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin.profile.save(update_fields=["role"])

    def test_alumni_can_login_and_use_member_pages(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": self.alumni.username,
                "password": "Alumni-demo-Password-123!",
            },
        )
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)
        self.assertEqual(self.client.get(reverse("career_hub")).status_code, 200)
        self.assertEqual(self.client.get(reverse("administration")).status_code, 403)

    def test_login_accepts_email_case_insensitively(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": "ALUMNI@example.com",
                "password": "Alumni-demo-Password-123!",
            },
        )
        self.assertRedirects(response, reverse("home"))
        self.assertTrue("_auth_user_id" in self.client.session)

    def test_admin_login_redirects_to_administration(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": self.admin.username,
                "password": "Admin-demo-Password-123!",
            },
        )
        self.assertRedirects(response, reverse("administration"))
        self.assertEqual(self.client.get(reverse("administration")).status_code, 200)

    def test_invalid_credentials_show_a_friendly_error(self):
        response = self.client.post(
            reverse("login"),
            {"username": self.alumni.username, "password": "incorrect"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username/email or password.")
        self.assertFalse("_auth_user_id" in self.client.session)

    def test_authenticated_user_is_redirected_away_from_login(self):
        self.client.force_login(self.alumni)
        response = self.client.get(reverse("login"))
        self.assertRedirects(response, reverse("home"))

    def test_remember_me_controls_session_expiry(self):
        self.client.post(
            reverse("login"),
            {
                "username": self.alumni.username,
                "password": "Alumni-demo-Password-123!",
                "remember_me": "on",
            },
        )
        self.assertFalse(self.client.session.get_expire_at_browser_close())

        self.client.logout()
        self.client.post(
            reverse("login"),
            {
                "username": self.alumni.username,
                "password": "Alumni-demo-Password-123!",
            },
        )
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_guest_is_redirected_from_protected_pages_and_can_logout(self):
        for page in ("notifications", "administration"):
            response = self.client.get(reverse(page))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response["Location"])

        self.client.force_login(self.alumni)
        response = self.client.get(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
        protected = self.client.get(reverse("notifications"))
        self.assertEqual(protected.status_code, 302)
        self.assertIn(reverse("login"), protected["Location"])

    def test_login_page_has_demo_details_and_password_toggle(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, 'aria-label="Quick fill account"')
        self.assertContains(response, "pres2019@001")
        self.assertContains(response, "pres@adm001")
        self.assertContains(response, 'aria-label="Show password"')
        self.assertNotContains(response, "Alumni-demo-Password-123!")


class DemoAccountCommandTests(TestCase):
    @override_settings(DEBUG=True)
    @patch(
        "portal.management.commands.setup_demo_accounts.getpass",
        side_effect=["Strong-Portal-Demo-Password-2026!", "Strong-Portal-Demo-Password-2026!"],
    )
    def test_command_creates_demo_accounts_without_printing_password(self, mocked_getpass):
        output = StringIO()
        call_command("setup_demo_accounts", stdout=output)

        alumni = User.objects.get(username="demo_alumni")
        admin = User.objects.get(username="demo_administration")
        self.assertTrue(alumni.check_password("Strong-Portal-Demo-Password-2026!"))
        self.assertTrue(admin.check_password("Strong-Portal-Demo-Password-2026!"))
        self.assertEqual(alumni.profile.role, UserProfile.ROLE_ALUMNI)
        self.assertEqual(admin.profile.role, UserProfile.ROLE_ADMINISTRATION)
        self.assertIn("demo_alumni", output.getvalue())
        self.assertIn("demo_administration", output.getvalue())
        self.assertNotIn("Strong-Portal-Demo-Password-2026!", output.getvalue())

        with patch(
            "portal.management.commands.setup_demo_accounts.getpass",
            side_effect=AssertionError("Existing passwords must not be changed by a repeat run."),
        ):
            call_command("setup_demo_accounts", stdout=StringIO())
        mocked_getpass.assert_called()

    @override_settings(DEBUG=False)
    def test_command_is_disabled_when_debug_is_off(self):
        with self.assertRaisesMessage(CommandError, "only be configured while DEBUG is enabled"):
            call_command("setup_demo_accounts", stdout=StringIO())
        self.assertFalse(User.objects.filter(username="demo_alumni").exists())
