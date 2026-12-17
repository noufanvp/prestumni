from datetime import timedelta

from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import (
    AdminActivity,
    AlumniInvitation,
    ChatGroup,
    ChatMessage,
    Event,
    JobPost,
    Memory,
    ReelComment,
    ReelLike,
    ReelPost,
    SchoolAnnouncement,
    SchoolPublication,
    SharedReel,
    UserProfile,
)

User = get_user_model()


class IsolatedMediaMixin:
    """Keep test file uploads isolated in a temporary directory."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media_tmpdir = tempfile.TemporaryDirectory()
        cls._media_override = override_settings(MEDIA_ROOT=cls._media_tmpdir.name)
        cls._media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._media_override.disable()
        cls._media_tmpdir.cleanup()
        super().tearDownClass()


class PortalRoutesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="route_user", password="pw", first_name="Rohan", last_name="Mehta")
        self.user.profile.role = UserProfile.ROLE_ALUMNI
        self.user.profile.save()

    def test_unauthenticated_users_redirected_to_standalone_login(self):
        for url_name in ("home", "directory", "events", "reels", "memories", "career_hub", "messages", "groups", "profile", "settings", "notifications"):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers["Location"].startswith(reverse("login")))

        login_resp = self.client.get(reverse("login"))
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, "Sign In")
        self.assertNotContains(login_resp, 'class="sidebar"')

    def test_all_navigation_routes_render_successfully(self):
        self.client.force_login(self.user)
        expected_pages = [
            ("home", "Home"),
            ("directory", "Directory"),
            ("events", "Events"),
            ("reels", "Reels"),
            ("memories", "Memories"),
            ("career_hub", "Career Hub"),
            ("messages", "Messages"),
            ("groups", "Group"),
            ("profile", "My Profile"),
            ("settings", "Account Settings"),
            ("notifications", "Notifications"),
        ]

        for url_name, expected_title in expected_pages:
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_title)

    def test_home_displays_welcome_back_with_user_name(self):
        self.client.force_login(self.user)
        user_home = self.client.get(reverse("home"))
        self.assertContains(user_home, "Welcome back, Rohan Mehta")
        self.assertContains(user_home, "Latest Job Vacancies")
        self.assertContains(user_home, "Upcoming Event")
        self.assertContains(user_home, "View All")

    def test_directory_renders_teacher_and_alumni_cards(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("directory"))
        self.assertEqual(response.status_code, 200)

        # Teacher card fields: profile avatar, name, phone number, chat button
        self.assertContains(response, "Dr. Ananya Sharma")
        self.assertContains(response, "+91 98765 43210")

        # Alumni card fields: profile avatar, name, batch, phone number, work place, job, chat button
        self.assertContains(response, "Arjun Verma")
        self.assertContains(response, "Batch 2018")
        self.assertContains(response, "+91 98111 22334")
        self.assertContains(response, "Google India, Bengaluru")
        self.assertContains(response, "Senior Software Engineer")
        self.assertContains(response, "Chat")

    def test_directory_filters_by_role_and_query(self):
        self.client.force_login(self.user)
        teachers_only = self.client.get(reverse("directory"), {"role": "teachers"})
        self.assertEqual(teachers_only.status_code, 200)
        self.assertContains(teachers_only, "Dr. Ananya Sharma")
        self.assertNotContains(teachers_only, "Arjun Verma")

        alumni_search = self.client.get(reverse("directory"), {"q": "Zoho"})
        self.assertEqual(alumni_search.status_code, 200)
        self.assertContains(alumni_search, "Karthik Iyer")
        self.assertNotContains(alumni_search, "Dr. Ananya Sharma")

        batch_search = self.client.get(reverse("directory"), {"q": "2020"})
        self.assertEqual(batch_search.status_code, 200)
        self.assertContains(batch_search, "Priya Nair")
        self.assertNotContains(batch_search, "Arjun Verma")

    def test_chat_link_opens_messages_with_recipient(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("messages"), {"to": "Arjun Verma"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Starting conversation with: Arjun Verma")

    def test_logout_redirects_to_login(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("logout"))
        self.assertRedirects(response, reverse("login"))


class UserRoleTests(TestCase):
    def setUp(self):
        self.principal = User.objects.create_user(username="principal_user", password="pw")
        self.principal.profile.role = UserProfile.ROLE_PRINCIPAL
        self.principal.profile.save()

        self.teacher = User.objects.create_user(username="teacher_user", password="pw", first_name="Kiran", last_name="Rao")
        self.teacher.profile.role = UserProfile.ROLE_TEACHER
        self.teacher.profile.phone = "+91 90000 11111"
        self.teacher.profile.save()

        self.alumni = User.objects.create_user(username="alumni_user", password="pw", first_name="Sneha", last_name="Das")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.batch = "2019"
        self.alumni.profile.phone = "+91 90000 22222"
        self.alumni.profile.job = "Data Analyst"
        self.alumni.profile.work_place = "TCS, Pune"
        self.alumni.profile.save()

        self.admin_staff = User.objects.create_user(username="admin_staff", password="pw")
        self.admin_staff.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin_staff.profile.save()

    def test_four_roles_defined(self):
        role_keys = [choice[0] for choice in UserProfile.ROLE_CHOICES]
        self.assertEqual(
            role_keys,
            [
                UserProfile.ROLE_PRINCIPAL,
                UserProfile.ROLE_TEACHER,
                UserProfile.ROLE_ALUMNI,
                UserProfile.ROLE_ADMINISTRATION,
            ],
        )

    def test_topbar_and_profile_display_user_role(self):
        for user, expected_label in [
            (self.principal, "Principal"),
            (self.teacher, "Teacher"),
            (self.alumni, "Alumni"),
            (self.admin_staff, "Administration"),
        ]:
            with self.subTest(role=expected_label):
                self.client.force_login(user)
                response = self.client.get(reverse("profile"))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_label)

    def test_administration_panel_permissions(self):
        # Guest redirected to login
        guest_resp = self.client.get(reverse("administration"))
        self.assertEqual(guest_resp.status_code, 302)

        # Principal & Administration allowed
        for allowed_user in (self.principal, self.admin_staff):
            self.client.force_login(allowed_user)
            resp = self.client.get(reverse("administration"))
            self.assertEqual(resp.status_code, 200)

        # Teacher & Alumni forbidden
        for restricted_user in (self.teacher, self.alumni):
            self.client.force_login(restricted_user)
            resp = self.client.get(reverse("administration"))
            self.assertEqual(resp.status_code, 403)

    def test_db_teacher_and_alumni_appear_in_directory(self):
        self.client.force_login(self.alumni)
        response = self.client.get(reverse("directory"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Kiran Rao")
        self.assertContains(response, "Sneha Das")
        self.assertContains(response, "Batch 2019")
        self.assertContains(response, "TCS, Pune")

    def test_administration_and_principal_can_create_teacher_account(self):
        # Unauthenticated redirected to login
        self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 302)

        # Teacher & Alumni forbidden
        for restricted_user in (self.teacher, self.alumni):
            self.client.force_login(restricted_user)
            self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 403)
            self.assertEqual(
                self.client.post(reverse("create_teacher"), {"full_name": "Blocked Teacher"}).status_code,
                403,
            )

        # Principal can access teacher creation page
        self.client.force_login(self.principal)
        self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 200)

        # Administration creates teacher accounts with auto-generated serial User IDs & OTP
        self.client.force_login(self.admin_staff)
        create_get_resp = self.client.get(reverse("create_teacher"))
        self.assertEqual(create_get_resp.status_code, 200)
        self.assertNotContains(create_get_resp, "Photo url")
        resp_admin_1 = self.client.post(
            reverse("create_teacher"),
            {
                "full_name": "Vikram Joshi",
                "email": "vikram@college.edu",
                "phone": "+91 91234 56789",
                "department": "Mathematics",
                "designation": "Senior Lecturer",
            },
        )
        self.assertRedirects(resp_admin_1, reverse("administration"))
        created_1 = User.objects.get(email="vikram@college.edu")
        self.assertTrue(created_1.username.startswith("pres@tch"))
        self.assertEqual(created_1.profile.role, UserProfile.ROLE_TEACHER)
        self.assertEqual(created_1.profile.phone, "+91 91234 56789")
        self.assertEqual(created_1.profile.department, "Mathematics")
        self.assertEqual(created_1.profile.designation, "Senior Lecturer")
        self.assertTrue(created_1.profile.must_change_password)

        resp_admin_2 = self.client.post(
            reverse("create_teacher"),
            {
                "full_name": "Neha Kulkarni",
                "email": "neha@college.edu",
                "phone": "+91 99887 76655",
            },
        )
        self.assertRedirects(resp_admin_2, reverse("administration"))
        created_2 = User.objects.get(email="neha@college.edu")
        self.assertTrue(created_2.username.startswith("pres@tch"))
        self.assertNotEqual(created_1.username, created_2.username)
        self.assertEqual(created_2.profile.role, UserProfile.ROLE_TEACHER)
        self.assertTrue(created_2.profile.must_change_password)

        # Both created teachers appear in Directory under Teachers
        directory_resp = self.client.get(reverse("directory"), {"role": "teachers"})
        self.assertContains(directory_resp, "Vikram Joshi")
        self.assertContains(directory_resp, "Neha Kulkarni")

    def test_directory_account_creation_permissions(self):
        # Unauthenticated redirected to login
        self.assertEqual(self.client.get(reverse("create_alumni")).status_code, 302)
        self.assertEqual(self.client.get(reverse("directory")).status_code, 302)

        # Alumni forbidden from all 3 creation routes and sees no creation buttons
        self.client.force_login(self.alumni)
        self.assertEqual(self.client.get(reverse("create_principal")).status_code, 403)
        self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 403)
        self.assertEqual(self.client.get(reverse("create_alumni")).status_code, 403)
        alumni_dir = self.client.get(reverse("directory"))
        self.assertNotContains(alumni_dir, "+ Create Principal")
        self.assertNotContains(alumni_dir, "+ Create Teacher")
        self.assertNotContains(alumni_dir, "+ Create Alumni")

        # Principal sees + Create Teacher only, forbidden from create_principal & create_alumni
        self.client.force_login(self.principal)
        self.assertEqual(self.client.get(reverse("create_principal")).status_code, 403)
        self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 200)
        self.assertEqual(self.client.get(reverse("create_alumni")).status_code, 403)
        principal_dir = self.client.get(reverse("directory"))
        self.assertNotContains(principal_dir, "+ Create Principal")
        self.assertContains(principal_dir, "+ Create Teacher")
        self.assertNotContains(principal_dir, "+ Create Alumni")

        # Teacher sees + Create Alumni only and can create an alumni account
        self.client.force_login(self.teacher)
        teacher_dir = self.client.get(reverse("directory"))
        self.assertNotContains(teacher_dir, "+ Create Principal")
        self.assertNotContains(teacher_dir, "+ Create Teacher")
        self.assertContains(teacher_dir, "+ Create Alumni")
        self.assertEqual(self.client.get(reverse("create_alumni")).status_code, 200)
        resp_teacher_create = self.client.post(
            reverse("create_alumni"),
            {
                "first_name": "Aarav",
                "last_name": "Sharma",
                "email": "aarav@example.com",
                "phone": "+91 98765 11111",
                "batch": "2020",
                "job": "Product Designer",
                "work_place": "Bengaluru",
            },
        )
        self.assertRedirects(resp_teacher_create, f"{reverse('directory')}?role=alumni")
        created_alumni = User.objects.get(email="aarav@example.com")
        self.assertEqual(created_alumni.username, "pres2020@001")
        self.assertEqual(created_alumni.profile.role, UserProfile.ROLE_ALUMNI)
        self.assertEqual(created_alumni.profile.batch, "2020")
        self.assertTrue(created_alumni.profile.must_change_password)

        # Administration sees + Create Principal, + Create Teacher, and + Create Alumni
        self.client.force_login(self.admin_staff)
        admin_dir = self.client.get(reverse("directory"))
        self.assertContains(admin_dir, "+ Create Principal")
        self.assertContains(admin_dir, "+ Create Teacher")
        self.assertContains(admin_dir, "+ Create Alumni")
        resp_admin_alumni = self.client.post(
            reverse("create_alumni"),
            {
                "first_name": "Meera",
                "last_name": "Iyer",
                "email": "meera@example.com",
                "phone": "+91 98765 22222",
                "batch": "2018",
            },
        )
        self.assertRedirects(resp_admin_alumni, f"{reverse('directory')}?role=alumni")
        created_meera = User.objects.get(email="meera@example.com")
        self.assertEqual(created_meera.username, "pres2018@001")
        self.assertEqual(created_meera.profile.role, UserProfile.ROLE_ALUMNI)

    def test_default_password_first_login_redirect_and_bulk_excel_upload(self):
        import io
        import openpyxl

        # 1. Bulk upload teachers via Excel (auto-generated pres@tch<serial> & 8-char OTP)
        wb_teachers = openpyxl.Workbook()
        ws_t = wb_teachers.active
        ws_t.append(["full_name", "phone", "email", "department", "designation"])
        ws_t.append(["Suresh Nair", "+91 90000 11111", "suresh@college.edu", "Physics", "HOD"])
        buf_t = io.BytesIO()
        wb_teachers.save(buf_t)
        buf_t.seek(0)

        self.client.force_login(self.admin_staff)
        resp_bulk_t = self.client.post(
            reverse("bulk_create_teachers"),
            {"excel_file": SimpleUploadedFile("teachers.xlsx", buf_t.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        self.assertEqual(resp_bulk_t.status_code, 200)
        t_created = resp_bulk_t.context["created_accounts"]
        self.assertEqual(len(t_created), 1)
        self.assertTrue(t_created[0]["username"].startswith("pres@tch"))
        self.assertEqual(len(t_created[0]["password"]), 8)
        bulk_teacher = User.objects.get(username=t_created[0]["username"])
        self.assertEqual(bulk_teacher.profile.role, UserProfile.ROLE_TEACHER)
        self.assertEqual(bulk_teacher.profile.department, "Physics")
        self.assertTrue(bulk_teacher.check_password(t_created[0]["password"]))
        self.assertTrue(bulk_teacher.profile.must_change_password)

        # 2. Bulk upload alumni via Excel (auto-generated pres<batch>@<serial> & 8-char OTP)
        wb_alumni = openpyxl.Workbook()
        ws_a = wb_alumni.active
        ws_a.append(["full_name", "batch", "phone", "email"])
        ws_a.append(["Divya Patel", "2021", "+91 90000 22222", "divya@example.com"])
        buf_a = io.BytesIO()
        wb_alumni.save(buf_a)
        buf_a.seek(0)

        self.client.force_login(self.teacher)
        resp_bulk_a = self.client.post(
            reverse("bulk_create_alumni"),
            {"excel_file": SimpleUploadedFile("alumni.xlsx", buf_a.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        self.assertEqual(resp_bulk_a.status_code, 200)
        a_created = resp_bulk_a.context["created_accounts"]
        self.assertEqual(len(a_created), 1)
        self.assertEqual(a_created[0]["username"], "pres2021@001")
        self.assertEqual(len(a_created[0]["password"]), 8)
        bulk_alumni = User.objects.get(username=a_created[0]["username"])
        self.assertEqual(bulk_alumni.profile.role, UserProfile.ROLE_ALUMNI)
        self.assertEqual(bulk_alumni.profile.batch, "2021")
        self.assertTrue(bulk_alumni.check_password(a_created[0]["password"]))
        self.assertTrue(bulk_alumni.profile.must_change_password)

        # 3. Sample Excel downloads return 200 for authorized roles
        self.assertEqual(self.client.get(reverse("download_alumni_sample_excel")).status_code, 200)
        self.client.force_login(self.principal)
        self.assertEqual(self.client.get(reverse("download_teacher_sample_excel")).status_code, 200)
        self.client.force_login(self.admin_staff)
        self.assertEqual(self.client.get(reverse("download_teacher_sample_excel")).status_code, 200)

        # 4. Logging in with OTP redirects to change_password before `next`, middleware blocks other pages until changed
        self.client.logout()
        otp = a_created[0]["password"]
        login_resp = self.client.post(
            f"{reverse('login')}?next={reverse('directory')}",
            {"username": "pres2021@001", "password": otp},
        )
        self.assertRedirects(login_resp, reverse("change_password"))
        self.assertRedirects(self.client.get(reverse("directory")), reverse("change_password"))

        change_resp = self.client.post(
            reverse("change_password"),
            {
                "old_password": otp,
                "new_password1": "NewPersonalPass#99",
                "new_password2": "NewPersonalPass#99",
            },
        )
        self.assertRedirects(change_resp, reverse("home"))
        bulk_alumni.refresh_from_db()
        self.assertFalse(bulk_alumni.profile.must_change_password)
        self.assertTrue(bulk_alumni.check_password("NewPersonalPass#99"))

    def test_principal_account_creation_tenure_and_reset_otp(self):
        import re
        from django.contrib.messages import get_messages

        for restricted in (self.principal, self.teacher, self.alumni):
            self.client.force_login(restricted)
            self.assertEqual(self.client.get(reverse("create_principal")).status_code, 403)
            self.assertEqual(
                self.client.post(reverse("administration_reset_otp", args=[self.alumni.profile.id])).status_code,
                403,
            )

        self.client.force_login(self.admin_staff)
        resp_p1 = self.client.post(
            reverse("create_principal"),
            {
                "first_name": "Dr. Mohan",
                "last_name": "Rao",
                "phone": "+91 98111 00001",
                "tenure_start_year": 2018,
                "is_current_principal": True,
            },
        )
        self.assertRedirects(resp_p1, reverse("administration"))
        p1 = User.objects.get(username="pres@prn001")
        self.assertEqual(p1.profile.role, UserProfile.ROLE_PRINCIPAL)
        self.assertEqual(p1.profile.tenure_label, "2018 – Present")
        self.assertTrue(p1.profile.is_current_principal)
        self.assertTrue(p1.profile.must_change_password)

        resp_p2 = self.client.post(
            reverse("create_principal"),
            {
                "first_name": "Dr. Asha",
                "last_name": "Nair",
                "phone": "+91 98111 00002",
                "tenure_start_year": 2023,
                "is_current_principal": True,
            },
        )
        self.assertRedirects(resp_p2, reverse("administration"))
        p2 = User.objects.get(username="pres@prn002")
        p1.profile.refresh_from_db()
        self.assertFalse(p1.profile.is_current_principal)
        self.assertTrue(p2.profile.is_current_principal)
        self.assertEqual(p2.profile.tenure_label, "2023 – Present")

        # Reset OTP for alumni user
        self.alumni.profile.must_change_password = False
        self.alumni.profile.save(update_fields=["must_change_password"])
        resp_reset = self.client.post(
            reverse("administration_reset_otp", args=[self.alumni.profile.id]),
            follow=True,
        )
        self.assertEqual(resp_reset.status_code, 200)
        self.alumni.refresh_from_db()
        self.assertTrue(self.alumni.profile.must_change_password)
        msgs = [str(m) for m in get_messages(resp_reset.wsgi_request)]
        otp_match = re.search(r": ([A-Za-z0-9]{8})$", msgs[-1])
        self.assertIsNotNone(otp_match)
        self.assertTrue(self.alumni.check_password(otp_match.group(1)))

    def test_role_based_login_and_inactive_profile_blocked(self):
        # Administration redirects to administration panel
        resp_admin = self.client.post(reverse("login"), {"username": "admin_staff", "password": "pw"})
        self.assertRedirects(resp_admin, reverse("administration"))
        self.client.logout()

        # Principal, Teacher, Alumni redirect to home
        for uname in ("principal_user", "teacher_user", "alumni_user"):
            resp = self.client.post(reverse("login"), {"username": uname, "password": "pw"})
            self.assertRedirects(resp, reverse("home"))
            self.client.logout()

        # Deactivated profile is blocked
        self.alumni.profile.is_active_profile = False
        self.alumni.profile.save(update_fields=["is_active_profile"])
        try:
            blocked_resp = self.client.post(reverse("login"), {"username": "alumni_user", "password": "pw"})
            self.assertEqual(blocked_resp.status_code, 200)
            self.assertContains(blocked_resp, "This account is currently deactivated.")
        finally:
            self.alumni.profile.is_active_profile = True
            self.alumni.profile.save(update_fields=["is_active_profile"])


class RoleSwitchRemovedTests(TestCase):
    @override_settings(DEBUG=True)
    def test_role_toggle_bar_and_route_are_removed(self):
        user = User.objects.create_user(username="toggle_check", password="pw")
        self.client.force_login(user)
        home_resp = self.client.get(reverse("home"))
        self.assertEqual(home_resp.status_code, 200)
        self.assertNotContains(home_resp, "Switch testing role")
        self.assertNotContains(home_resp, "role-toggle-bar")
        self.assertEqual(self.client.post("/switch-role/", {"role": UserProfile.ROLE_PRINCIPAL}).status_code, 404)


class EventUploadTests(IsolatedMediaMixin, TestCase):
    def setUp(self):
        self.principal = User.objects.create_user(username="event_principal", password="pw", first_name="Dr. Meera")
        self.principal.profile.role = UserProfile.ROLE_PRINCIPAL
        self.principal.profile.save()

        self.admin_staff = User.objects.create_user(username="event_admin", password="pw", first_name="Office Staff")
        self.admin_staff.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin_staff.profile.save()

        self.teacher = User.objects.create_user(username="event_teacher", password="pw")
        self.teacher.profile.role = UserProfile.ROLE_TEACHER
        self.teacher.profile.save()

        self.alumni = User.objects.create_user(username="event_alumni", password="pw", first_name="Riya")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.batch = "2019"
        self.alumni.profile.save()

        self.other_alumni = User.objects.create_user(username="other_alumni", password="pw")
        self.other_alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.other_alumni.profile.batch = "2020"
        self.other_alumni.profile.save()

    def test_event_add_buttons_visibility(self):
        school_url = reverse("add_school_event")
        reunion_url = reverse("add_reunion_event")

        # Unauthenticated redirected to login; Teacher sees no + Add Event dropdown
        self.assertEqual(self.client.get(reverse("events")).status_code, 302)

        self.client.force_login(self.teacher)
        teacher_resp = self.client.get(reverse("events"))
        self.assertEqual(teacher_resp.status_code, 200)
        self.assertNotContains(teacher_resp, "+ Add Event")
        self.assertNotContains(teacher_resp, school_url)
        self.assertNotContains(teacher_resp, reunion_url)

        # Alumni sees + Add Event dropdown with Reunion option only
        self.client.force_login(self.alumni)
        alumni_resp = self.client.get(reverse("events"))
        self.assertEqual(alumni_resp.status_code, 200)
        self.assertContains(alumni_resp, "+ Add Event")
        self.assertNotContains(alumni_resp, school_url)
        self.assertContains(alumni_resp, reunion_url)

        # Principal sees + Add Event dropdown with School Event option only
        self.client.force_login(self.principal)
        principal_resp = self.client.get(reverse("events"))
        self.assertEqual(principal_resp.status_code, 200)
        self.assertContains(principal_resp, "+ Add Event")
        self.assertContains(principal_resp, school_url)
        self.assertNotContains(principal_resp, reunion_url)

        # Administration sees + Add Event dropdown with both School Event and Reunion options
        self.client.force_login(self.admin_staff)
        admin_resp = self.client.get(reverse("events"))
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, "+ Add Event")
        self.assertContains(admin_resp, school_url)
        self.assertContains(admin_resp, reunion_url)

    def test_school_event_permissions(self):
        # Guest redirected to login
        self.assertEqual(self.client.get(reverse("add_school_event")).status_code, 302)

        # Teacher & Alumni get 403 Forbidden on GET and POST
        future_date = (timezone.localdate() + timedelta(days=10)).isoformat()
        for user in (self.teacher, self.alumni):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("add_school_event")).status_code, 403)
            post_resp = self.client.post(
                reverse("add_school_event"),
                {
                    "title": "Unauthorized Event",
                    "location": "Hall",
                    "event_date": future_date,
                    "description": "Should not be created",
                },
            )
            self.assertEqual(post_resp.status_code, 403)
        self.assertEqual(Event.objects.count(), 0)

    def test_principal_and_administration_can_add_and_delete_school_events(self):
        future_date = (timezone.localdate() + timedelta(days=14)).isoformat()

        # Principal adds a school event
        self.client.force_login(self.principal)
        resp = self.client.post(
            reverse("add_school_event"),
            {
                "title": "Annual Alumni Meet 2026",
                "venue": "Main Auditorium",
                "location": "Main Auditorium",
                "event_time": "10:30",
                "end_time": "12:30",
                "organizer": "Alumni Association",
                "event_date": future_date,
                "description": "Welcome back alumni for keynote talks and campus tour.",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Annual Alumni Meet 2026")
        self.assertContains(resp, "Venue: Main Auditorium")

        # Administration adds a school event
        self.client.force_login(self.admin_staff)
        resp2 = self.client.post(
            reverse("add_school_event"),
            {
                "title": "Founders Day Celebration",
                "venue": "School Courtyard",
                "location": "School Courtyard",
                "event_time": "09:00",
                "end_time": "11:00",
                "organizer": "School Administration",
                "event_date": future_date,
                "description": "Celebrating 50 years of excellence.",
            },
            follow=True,
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Founders Day Celebration")
        self.assertEqual(Event.objects.filter(category=Event.CATEGORY_SCHOOL).count(), 2)

        # Non-creators (other than Administration) cannot delete another user's school event
        admin_event = Event.objects.get(title="Founders Day Celebration")
        principal_event = Event.objects.get(title="Annual Alumni Meet 2026")
        for other_user in (self.principal, self.teacher, self.alumni):
            self.client.force_login(other_user)
            self.assertEqual(self.client.post(reverse("delete_event", args=[admin_event.id])).status_code, 403)
            self.assertEqual(self.client.get(reverse("edit_school_event", args=[admin_event.id])).status_code, 403)

        # Teacher & Alumni see no Remove on school events they didn't create
        for non_creator in (self.teacher, self.alumni):
            self.client.force_login(non_creator)
            self.assertNotContains(self.client.get(reverse("events")), "Remove")

        # Principal CAN edit/delete their own school event, but not Administration's
        self.client.force_login(self.principal)
        self.assertContains(self.client.get(reverse("events")), f'aria-label="Edit {principal_event.title}"')
        self.assertNotContains(self.client.get(reverse("events")), f'aria-label="Edit {admin_event.title}"')

        # Administration can delete any school event
        self.client.force_login(self.admin_staff)
        self.assertContains(self.client.get(reverse("events")), "Remove")
        del_resp = self.client.post(reverse("delete_event", args=[principal_event.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Event.objects.count(), 1)

    def test_school_event_validation_preview_details_and_edit(self):
        self.client.force_login(self.principal)
        event_date = (timezone.localdate() + timedelta(days=7)).isoformat()
        valid_data = {
            "title": "Cultural Evening",
            "description": "Music, performances, and campus memories.",
            "event_date": event_date,
            "event_time": "18:00",
            "end_time": "20:00",
            "venue": "Main Auditorium",
            "location": "Prestige Public School, Indore",
            "organizer": "Alumni Association",
        }
        invalid = dict(valid_data, end_time="17:00")
        invalid_response = self.client.post(reverse("add_school_event"), invalid)
        self.assertEqual(invalid_response.status_code, 200)
        self.assertContains(invalid_response, "End time must be after start time.")
        self.assertEqual(Event.objects.count(), 0)

        image_bytes = BytesIO()
        Image.new("RGB", (32, 24), color="indigo").save(image_bytes, format="PNG")
        poster = SimpleUploadedFile("poster.png", image_bytes.getvalue(), content_type="image/png")
        created = self.client.post(
            reverse("add_school_event"),
            {**valid_data, "poster": poster},
        )
        event = Event.objects.get(title="Cultural Evening")
        self.assertRedirects(created, reverse("event_detail", args=[event.id]))
        self.assertTrue(event.poster)
        self.assertContains(self.client.get(reverse("event_detail", args=[event.id])), "Prestige Public School, Indore")
        self.assertContains(self.client.get(reverse("events")), "Cultural Evening")

        edited = self.client.post(
            reverse("edit_school_event", args=[event.id]),
            {**valid_data, "title": "Cultural Evening Updated"},
        )
        self.assertRedirects(edited, reverse("event_detail", args=[event.id]))
        event.refresh_from_db()
        self.assertEqual(event.title, "Cultural Evening Updated")

    def test_past_and_upcoming_events_are_separated(self):
        today = timezone.localdate()
        past = Event.objects.create(
            title="Past Assembly", description="Earlier gathering", event_date=today - timedelta(days=1)
        )
        upcoming = Event.objects.create(
            title="Future Assembly", description="Next gathering", event_date=today + timedelta(days=1)
        )
        self.client.force_login(self.alumni)
        response = self.client.get(reverse("events"))
        self.assertContains(response, "Future Assembly")
        self.assertContains(response, "Past Assembly")
        self.assertEqual(response.context["upcoming_events"], [upcoming])
        self.assertEqual(response.context["past_events"], [past])

    def test_alumni_and_administration_can_add_reunion_with_scope(self):
        # Guest redirected to login
        self.assertEqual(self.client.get(reverse("add_reunion_event")).status_code, 302)

        # Teacher and Principal get 403 on add_reunion_event
        for restricted_user in (self.teacher, self.principal):
            self.client.force_login(restricted_user)
            self.assertEqual(self.client.get(reverse("add_reunion_event")).status_code, 403)

        # Administration can access add_reunion_event
        self.client.force_login(self.admin_staff)
        self.assertEqual(self.client.get(reverse("add_reunion_event")).status_code, 200)

        future_date = (timezone.localdate() + timedelta(days=20)).isoformat()
        self.client.force_login(self.alumni)
        get_resp = self.client.get(reverse("add_reunion_event"))
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "Batch Only")
        self.assertContains(get_resp, "Class Ways")

        post_resp = self.client.post(
            reverse("add_reunion_event"),
            {
                "title": "2019 Batch Dinner",
                "location": "City Club",
                "event_time": "19:00",
                "event_date": future_date,
                "reunion_scope": Event.SCOPE_BATCH_ONLY,
                "batch": "Batch 2019",
                "description": "Dinner meetup for the 2019 batch.",
            },
            follow=True,
        )
        self.assertEqual(post_resp.status_code, 200)
        self.assertContains(post_resp, "2019 Batch Dinner")
        self.assertContains(post_resp, "Batch Only")
        self.assertContains(post_resp, "Batch 2019")

        reunion = Event.objects.get(title="2019 Batch Dinner")
        self.assertEqual(reunion.category, Event.CATEGORY_REUNION)
        self.assertEqual(reunion.reunion_scope, Event.SCOPE_BATCH_ONLY)

        # Other non-administration users cannot edit or delete someone else's reunion
        for other_user in (self.other_alumni, self.principal, self.teacher):
            self.client.force_login(other_user)
            self.assertEqual(self.client.post(reverse("delete_event", args=[reunion.id])).status_code, 403)
            self.assertEqual(self.client.get(reverse("edit_school_event", args=[reunion.id])).status_code, 403)

        # Creator (self.alumni) CAN see edit & remove for their own reunion
        self.client.force_login(self.alumni)
        self.assertContains(self.client.get(reverse("events")), f'aria-label="Edit {reunion.title}"')
        self.assertContains(self.client.get(reverse("event_detail", args=[reunion.id])), "Edit Event")
        self.assertContains(self.client.get(reverse("event_detail", args=[reunion.id])), "Remove Event")

        # Administration can edit and delete any reunion
        self.client.force_login(self.admin_staff)
        self.assertContains(self.client.get(reverse("events")), f'aria-label="Edit {reunion.title}"')
        self.assertContains(self.client.get(reverse("event_detail", args=[reunion.id])), "Edit Event")
        edit_resp = self.client.post(
            reverse("edit_school_event", args=[reunion.id]),
            {
                "title": "2019 Batch Dinner Updated",
                "location": "City Club",
                "event_time": "19:30",
                "event_date": future_date,
                "reunion_scope": Event.SCOPE_BATCH_ONLY,
                "batch": "Batch 2019",
                "description": "Updated dinner meetup.",
            },
            follow=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.assertContains(edit_resp, "2019 Batch Dinner Updated")

        del_resp = self.client.post(reverse("delete_event", args=[reunion.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Event.objects.count(), 0)


class ReelPostTests(IsolatedMediaMixin, TestCase):
    def setUp(self):
        self.alumni = User.objects.create_user(username="reel_alumni", password="pw", first_name="Riya")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.batch = "2019"
        self.alumni.profile.save()

        self.teacher = User.objects.create_user(username="reel_teacher", password="pw", first_name="Prof. Rao")
        self.teacher.profile.role = UserProfile.ROLE_TEACHER
        self.teacher.profile.save()

        self.principal = User.objects.create_user(username="reel_principal", password="pw", first_name="Dr. Sen")
        self.principal.profile.role = UserProfile.ROLE_PRINCIPAL
        self.principal.profile.save()

        self.admin_staff = User.objects.create_user(username="reel_admin", password="pw", first_name="Office")
        self.admin_staff.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin_staff.profile.save()

    def test_all_authenticated_roles_can_upload_reels_and_posts(self):
        # Unauthenticated redirected on /reels/ and /reels/add/
        self.assertEqual(self.client.get(reverse("reels")).status_code, 302)
        self.assertEqual(self.client.get(reverse("add_reel_post")).status_code, 302)

        for user in (self.alumni, self.teacher, self.principal, self.admin_staff):
            self.client.force_login(user)
            resp = self.client.get(reverse("reels"))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "+ Upload Reel")
            self.assertEqual(self.client.get(reverse("add_reel_post")).status_code, 200)

        # Alumni uploads a video reel
        self.client.force_login(self.alumni)
        video_file = SimpleUploadedFile("campus.mp4", b"fake-video-bytes", content_type="video/mp4")
        reel_resp = self.client.post(
            reverse("add_reel_post"),
            {
                "post_type": ReelPost.TYPE_REEL,
                "video": video_file,
                "caption": "Campus walk memory!",
            },
            follow=True,
        )
        self.assertEqual(reel_resp.status_code, 200)
        self.assertContains(reel_resp, "Campus walk memory!")

        # Teacher uploads a post
        self.client.force_login(self.teacher)
        post_resp = self.client.post(
            reverse("add_reel_post"),
            {
                "post_type": ReelPost.TYPE_POST,
                "caption": "Proud of our 2019 batch!",
            },
            follow=True,
        )
        self.assertEqual(post_resp.status_code, 200)
        self.assertContains(post_resp, "Proud of our 2019 batch!")
        self.assertEqual(ReelPost.objects.count(), 2)

        # Filter tabs work (only Reels and Posts tabs, no All tab)
        reels_only = self.client.get(reverse("reels"), {"tab": "reel"})
        self.assertNotContains(reels_only, ">All<")
        self.assertContains(reels_only, "Campus walk memory!")
        self.assertNotContains(reels_only, "Proud of our 2019 batch!")

        posts_only = self.client.get(reverse("reels"), {"tab": "post"})
        self.assertContains(posts_only, "Proud of our 2019 batch!")
        self.assertNotContains(posts_only, "Campus walk memory!")

        stories_only = self.client.get(reverse("reels"), {"tab": "stories"})
        self.assertEqual(stories_only.status_code, 200)
        self.assertContains(stories_only, "Active 24-Hour Stories")
        self.assertNotContains(stories_only, "Campus walk memory!")
        self.assertNotContains(stories_only, "Proud of our 2019 batch!")

        # Principal cannot delete Teacher's post, but Administration can
        teacher_post = ReelPost.objects.get(author=self.teacher)
        self.client.force_login(self.principal)
        self.assertEqual(self.client.post(reverse("delete_reel_post", args=[teacher_post.id])).status_code, 403)

        self.client.force_login(self.admin_staff)
        del_resp = self.client.post(reverse("delete_reel_post", args=[teacher_post.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(ReelPost.objects.count(), 1)

    def test_like_comment_share_and_owner_removal(self):
        item = ReelPost.objects.create(
            author=self.alumni,
            post_type=ReelPost.TYPE_POST,
            caption="Alumni reunion highlight!",
        )

        # Guest cannot like, comment, or share
        self.assertEqual(self.client.post(reverse("toggle_reel_like", args=[item.id])).status_code, 302)
        self.assertEqual(self.client.post(reverse("add_reel_comment", args=[item.id]), {"text": "Nice!"}).status_code, 302)
        self.assertEqual(self.client.post(reverse("share_reel_post", args=[item.id]), {"target": "messages"}).status_code, 302)

        # Teacher likes, comments, and shares to Messages and Groups
        self.client.force_login(self.teacher)
        like_resp = self.client.post(
            reverse("toggle_reel_like", args=[item.id]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(like_resp.status_code, 200)
        self.assertEqual(like_resp.json()["likes_count"], 1)
        self.assertTrue(like_resp.json()["liked"])

        # Toggle unlike
        unlike_resp = self.client.post(
            reverse("toggle_reel_like", args=[item.id]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(unlike_resp.json()["likes_count"], 0)
        self.assertFalse(unlike_resp.json()["liked"])

        # Add comment
        comment_resp = self.client.post(
            reverse("add_reel_comment", args=[item.id]),
            {"text": "Great memories!"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(comment_resp.status_code, 200)
        self.assertEqual(comment_resp.json()["comments_count"], 1)
        self.assertEqual(ReelComment.objects.count(), 1)

        # Share to Messages
        msg_share = self.client.post(
            reverse("share_reel_post", args=[item.id]),
            {"target": SharedReel.TARGET_MESSAGES, "recipient": "Riya", "note": "Check this out"},
            follow=True,
        )
        self.assertEqual(msg_share.status_code, 200)

        # Share to Groups
        grp_share = self.client.post(
            reverse("share_reel_post", args=[item.id]),
            {"target": SharedReel.TARGET_GROUPS, "recipient": "All Alumni", "note": "Sharing with batch"},
            follow=True,
        )
        self.assertEqual(grp_share.status_code, 200)

        # Verify shared items appear in /messages/ (Riya's chat) and /groups/ (All Alumni)
        messages_page = self.client.get(reverse("messages"), {"user": self.alumni.id})
        self.assertContains(messages_page, "Alumni reunion highlight!")
        self.assertContains(messages_page, "Check this out")

        all_alumni_group = ChatGroup.objects.get(name="All Alumni")
        groups_page = self.client.get(reverse("groups"), {"group": all_alumni_group.id})
        self.assertContains(groups_page, "Alumni reunion highlight!")
        self.assertContains(groups_page, "All Alumni")

        # Uploader (alumni) can remove their own post
        self.client.force_login(self.alumni)
        owner_del = self.client.post(reverse("delete_reel_post", args=[item.id]), follow=True)
        self.assertEqual(owner_del.status_code, 200)
        self.assertEqual(ReelPost.objects.count(), 0)


class SchoolAdministrationTests(IsolatedMediaMixin, TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="school_admin", password="pw", first_name="School")
        self.admin.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin.profile.save()
        self.alumni = User.objects.create_user(username="admin_test_alumni", password="pw", first_name="Riya")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.batch = "2019"
        self.alumni.profile.save()

    def test_admin_panel_permission_and_alumni_search(self):
        self.client.force_login(self.alumni)
        self.assertEqual(self.client.get(reverse("administration")).status_code, 403)
        self.client.force_login(self.admin)
        response = self.client.get(reverse("administration"), {"q": "Riya", "batch": "2019"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Riya")

    def test_assign_unique_id_suspend_and_verification_log(self):
        self.client.force_login(self.admin)
        profile = self.alumni.profile
        assign = self.client.post(reverse("administration_assign_id", args=[profile.id]), {"alumni_id": ""})
        self.assertEqual(assign.status_code, 302)
        profile.refresh_from_db()
        self.assertTrue(profile.alumni_id.startswith("pres2019@"))

        toggle = self.client.post(reverse("administration_toggle_account", args=[profile.id]))
        self.assertEqual(toggle.status_code, 302)
        self.alumni.refresh_from_db()
        self.assertFalse(self.alumni.is_active)

        verify = self.client.post(
            reverse("administration_verify", args=[profile.id]),
            {"decision": "verified", "reason": ""},
        )
        self.assertEqual(verify.status_code, 302)
        profile.refresh_from_db()
        self.assertEqual(profile.verification_status, "verified")
        self.assertTrue(AdminActivity.objects.filter(action="Alumni verification").exists())

    def test_edit_announcement_save_and_cancel(self):
        self.client.force_login(self.admin)
        announcement = SchoolAnnouncement.objects.create(
            title="Original title",
            description="Original description",
            publication_date=timezone.now().date(),
            author=self.admin,
        )
        edit_url = reverse("administration_edit_announcement", args=[announcement.id])
        page = self.client.get(edit_url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Original title")
        self.assertContains(page, reverse("administration"))

        saved = self.client.post(
            edit_url,
            {
                "title": "Updated title",
                "description": "Updated description",
                "publication_date": timezone.now().date().isoformat(),
                "is_pinned": "on",
            },
        )
        self.assertEqual(saved.status_code, 302)
        announcement.refresh_from_db()
        self.assertEqual(announcement.title, "Updated title")
        self.assertEqual(announcement.description, "Updated description")
        self.assertTrue(announcement.is_pinned)
        self.assertTrue(AdminActivity.objects.filter(action="Announcement edited").exists())

        self.client.force_login(self.alumni)
        self.assertEqual(self.client.get(edit_url).status_code, 403)

    def test_edit_publication_save_and_cancel(self):
        self.client.force_login(self.admin)
        pdf = SimpleUploadedFile(
            "annual-report.pdf",
            b"%PDF-1.4\nDemo publication",
            content_type="application/pdf",
        )
        publication = SchoolPublication.objects.create(
            title="Annual Report",
            description="Original description",
            publication_type=SchoolPublication.TYPE_MAGAZINE,
            publication_year="2025",
            publication_date=timezone.now().date(),
            file=pdf,
            author=self.admin,
        )
        edit_url = reverse("administration_edit_publication", args=[publication.id])
        page = self.client.get(edit_url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Annual Report")
        self.assertContains(page, reverse("administration"))

        saved = self.client.post(
            edit_url,
            {
                "title": "Annual Report 2026",
                "description": "Updated publication description",
                "publication_type": SchoolPublication.TYPE_NEWS,
                "publication_year": "2026",
                "publication_date": timezone.now().date().isoformat(),
            },
        )
        self.assertEqual(saved.status_code, 302)
        publication.refresh_from_db()
        self.assertEqual(publication.title, "Annual Report 2026")
        self.assertEqual(publication.publication_type, SchoolPublication.TYPE_NEWS)
        self.assertEqual(publication.publication_year, "2026")
        self.assertTrue(AdminActivity.objects.filter(action="Publication edited").exists())

        self.client.force_login(self.alumni)
        self.assertEqual(self.client.get(edit_url).status_code, 403)

    def test_create_and_revoke_invitation(self):
        self.client.force_login(self.admin)
        create = self.client.post(
            reverse("administration_create_invitation"),
            {"full_name": "New Student", "email": "student@example.com", "pass_out_year": "2024"},
        )
        self.assertEqual(create.status_code, 302)
        invitation = AlumniInvitation.objects.get(full_name="New Student")
        self.assertTrue(invitation.code)
        revoke = self.client.post(reverse("administration_revoke_invitation", args=[invitation.id]))
        self.assertEqual(revoke.status_code, 302)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, AlumniInvitation.STATUS_REVOKED)


class MemoryGalleryTests(IsolatedMediaMixin, TestCase):
    def setUp(self):
        self.alumni = User.objects.create_user(username="mem_alumni", password="pw", first_name="Riya")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.save()

        self.teacher = User.objects.create_user(username="mem_teacher", password="pw", first_name="Prof. Rao")
        self.teacher.profile.role = UserProfile.ROLE_TEACHER
        self.teacher.profile.save()

        self.principal = User.objects.create_user(username="mem_principal", password="pw", first_name="Dr. Sen")
        self.principal.profile.role = UserProfile.ROLE_PRINCIPAL
        self.principal.profile.save()

        self.admin_staff = User.objects.create_user(username="mem_admin", password="pw", first_name="Office")
        self.admin_staff.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin_staff.profile.save()

    def _make_test_image(self, name="memory.jpg"):
        buf = BytesIO()
        Image.new("RGB", (64, 64), (79, 70, 229)).save(buf, format="JPEG")
        return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")

    def test_all_authenticated_roles_can_upload_memories_with_description(self):
        # Unauthenticated redirected on /memories/ and /memories/upload/
        self.assertEqual(self.client.get(reverse("memories")).status_code, 302)
        self.assertEqual(self.client.get(reverse("upload_memory")).status_code, 302)

        for user in (self.alumni, self.teacher, self.principal, self.admin_staff):
            self.client.force_login(user)
            resp = self.client.get(reverse("memories"))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "+ Upload Photo")
            self.assertEqual(self.client.get(reverse("upload_memory")).status_code, 200)

        # Alumni uploads a memory photo with description
        self.client.force_login(self.alumni)
        upload_resp = self.client.post(
            reverse("upload_memory"),
            {
                "image": self._make_test_image("convocation.jpg"),
                "description": "Convocation day with classmates on the main lawn.",
            },
            follow=True,
        )
        self.assertEqual(upload_resp.status_code, 200)
        self.assertContains(upload_resp, "Convocation day with classmates on the main lawn.")
        self.assertEqual(Memory.objects.count(), 1)

        memory = Memory.objects.first()

        # Teacher cannot remove alumni's memory
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.post(reverse("delete_memory", args=[memory.id])).status_code, 403)

        # Uploader (alumni) can remove their own memory
        self.client.force_login(self.alumni)
        del_resp = self.client.post(reverse("delete_memory", args=[memory.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Memory.objects.count(), 0)


class CareerHubTests(TestCase):
    def setUp(self):
        self.alumni = User.objects.create_user(username="job_alumni", password="pw", first_name="Arjun", last_name="Verma")
        self.alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.alumni.profile.batch = "2018"
        self.alumni.profile.work_place = "Google India, Bengaluru"
        self.alumni.profile.save()

        self.other_alumni = User.objects.create_user(username="other_job_alumni", password="pw", first_name="Sneha")
        self.other_alumni.profile.role = UserProfile.ROLE_ALUMNI
        self.other_alumni.profile.save()

        self.teacher = User.objects.create_user(username="job_teacher", password="pw")
        self.teacher.profile.role = UserProfile.ROLE_TEACHER
        self.teacher.profile.save()

        self.principal = User.objects.create_user(username="job_principal", password="pw")
        self.principal.profile.role = UserProfile.ROLE_PRINCIPAL
        self.principal.profile.save()

        self.admin_staff = User.objects.create_user(username="job_admin", password="pw")
        self.admin_staff.profile.role = UserProfile.ROLE_ADMINISTRATION
        self.admin_staff.profile.save()

    def test_only_alumni_can_post_jobs_and_chat_button_renders(self):
        # Unauthenticated redirected
        self.assertEqual(self.client.get(reverse("add_job_post")).status_code, 302)
        self.assertEqual(self.client.get(reverse("career_hub")).status_code, 302)

        # Teacher and Principal cannot post jobs
        for user in (self.teacher, self.principal):
            self.client.force_login(user)
            self.assertNotContains(self.client.get(reverse("career_hub")), "+ Post Job")
            self.assertEqual(self.client.get(reverse("add_job_post")).status_code, 403)

        # Administration can also post jobs
        self.client.force_login(self.admin_staff)
        self.assertContains(self.client.get(reverse("career_hub")), "+ Post Job")
        self.assertEqual(self.client.get(reverse("add_job_post")).status_code, 200)

        # Alumni can post a job
        self.client.force_login(self.alumni)
        self.assertContains(self.client.get(reverse("career_hub")), "+ Post Job")
        post_resp = self.client.post(
            reverse("add_job_post"),
            {
                "title": "Backend Engineer",
                "company": "Google India, Bengaluru",
                "job_type": JobPost.JOB_FULL_TIME,
                "location": "Bengaluru",
                "caption": "2+ years Python/Django experience. Ping me for a referral!",
            },
            follow=True,
        )
        self.assertEqual(post_resp.status_code, 200)
        self.assertContains(post_resp, "Backend Engineer")
        self.assertContains(post_resp, "Google India, Bengaluru")
        self.assertContains(post_resp, "2+ years Python/Django experience. Ping me for a referral!")
        self.assertEqual(JobPost.objects.count(), 1)

        job = JobPost.objects.first()
        self.assertEqual(job.moderation_status, JobPost.STATUS_PENDING)
        job.moderation_status = JobPost.STATUS_APPROVED
        job.save(update_fields=["moderation_status"])
        approved_resp = self.client.get(reverse("career_hub"))
        self.assertContains(approved_resp, "Chat")

        # Other alumni, teacher, principal cannot remove; uploader & administration can
        for restricted in (self.other_alumni, self.teacher, self.principal):
            self.client.force_login(restricted)
            self.assertEqual(self.client.post(reverse("delete_job_post", args=[job.id])).status_code, 403)

        # Uploader removes their job post
        self.client.force_login(self.alumni)
        del_resp = self.client.post(reverse("delete_job_post", args=[job.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(JobPost.objects.count(), 0)

        # Administration can also remove any job post
        job2 = JobPost.objects.create(
            title="Data Analyst",
            company="TCS",
            caption="SQL & Python role.",
            posted_by=self.alumni,
        )
        self.client.force_login(self.admin_staff)
        admin_del = self.client.post(reverse("delete_job_post", args=[job2.id]), follow=True)
        self.assertEqual(admin_del.status_code, 200)
        self.assertEqual(JobPost.objects.count(), 0)


class MessagesAndGroupsChatTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username="chat_a", password="pw", first_name="Rohan", last_name="Mehta")
        self.user_a.profile.role = UserProfile.ROLE_ALUMNI
        self.user_a.profile.batch = "2019"
        self.user_a.profile.save()

        self.user_b = User.objects.create_user(username="chat_b", password="pw", first_name="Arjun", last_name="Verma")
        self.user_b.profile.role = UserProfile.ROLE_ALUMNI
        self.user_b.profile.save()

        self.group = ChatGroup.objects.get(name="Batch 2019")

    def test_whatsapp_style_direct_and_group_chat(self):
        # Guest redirected on send
        self.assertEqual(
            self.client.post(reverse("send_chat_message"), {"recipient_id": self.user_b.id, "body": "Hi"}).status_code,
            302,
        )

        self.client.force_login(self.user_a)
        page = self.client.get(reverse("messages"), {"user": self.user_b.id})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Search for people...")
        self.assertContains(page, "Arjun Verma")

        # Send direct message via AJAX
        dm_resp = self.client.post(
            reverse("send_chat_message"),
            {"recipient_id": self.user_b.id, "body": "Hello Arjun!"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(dm_resp.status_code, 200)
        self.assertEqual(dm_resp.json()["body"], "Hello Arjun!")

        # Send group message
        grp_resp = self.client.post(
            reverse("send_chat_message"),
            {"group_id": self.group.id, "body": "Welcome to Batch 2019!"},
            follow=True,
        )
        self.assertEqual(grp_resp.status_code, 200)
        self.assertContains(grp_resp, "Welcome to Batch 2019!")
        self.assertEqual(ChatMessage.objects.count(), 2)

    def test_any_authenticated_user_can_create_group(self):
        # Unauthenticated redirected
        self.assertEqual(self.client.get(reverse("create_chat_group")).status_code, 302)
        self.assertEqual(self.client.get(reverse("messages")).status_code, 302)

        # Signed-in user can see + Create Group and create a new group
        self.client.force_login(self.user_a)
        self.assertContains(self.client.get(reverse("messages")), "+ Create Group")
        create_resp = self.client.post(
            reverse("create_chat_group"),
            {"name": "Photography Club", "description": "Campus photography enthusiasts"},
            follow=True,
        )
        self.assertEqual(create_resp.status_code, 200)
        self.assertContains(create_resp, "Photography Club")
        self.assertTrue(ChatGroup.objects.filter(name="Photography Club").exists())

    def test_auto_all_alumni_and_batch_groups_and_custom_invites(self):
        # All Alumni and Batch 2019 groups are automatically created with user_a as member
        all_alumni = ChatGroup.objects.get(name="All Alumni")
        batch_2019 = ChatGroup.objects.get(name="Batch 2019")
        self.assertEqual(all_alumni.group_type, ChatGroup.GROUP_ALL_ALUMNI)
        self.assertEqual(batch_2019.group_type, ChatGroup.GROUP_BATCH)
        self.assertTrue(all_alumni.members.filter(pk=self.user_a.pk).exists())
        self.assertTrue(batch_2019.members.filter(pk=self.user_a.pk).exists())
        # user_b has no batch set yet, so in All Alumni but not Batch 2019
        self.assertTrue(all_alumni.members.filter(pk=self.user_b.pk).exists())
        self.assertFalse(batch_2019.members.filter(pk=self.user_b.pk).exists())

        # Teacher is NOT auto-added to All Alumni
        teacher = User.objects.create_user(username="chat_teacher", password="pw")
        teacher.profile.role = UserProfile.ROLE_TEACHER
        teacher.profile.save()
        self.assertFalse(all_alumni.members.filter(pk=teacher.pk).exists())

        # Custom group supports adding member directly and sending invitation as message
        self.client.force_login(self.user_a)
        self.client.post(reverse("create_chat_group"), {"name": "Music Club", "description": "Jam sessions"})
        music_club = ChatGroup.objects.get(name="Music Club")
        self.assertTrue(music_club.members.filter(pk=self.user_a.pk).exists())

        # Add teacher directly
        add_resp = self.client.post(
            reverse("add_group_member", args=[music_club.id]),
            {"user_id": teacher.id},
            follow=True,
        )
        self.assertEqual(add_resp.status_code, 200)
        self.assertTrue(music_club.members.filter(pk=teacher.pk).exists())

        # Send invitation as message to user_b
        inv_resp = self.client.post(
            reverse("invite_to_group", args=[music_club.id]),
            {"recipient_id": self.user_b.id, "note": "Join our Music Club!"},
            follow=True,
        )
        self.assertEqual(inv_resp.status_code, 200)

        # user_b sees invitation in direct messages and accepts it
        self.client.force_login(self.user_b)
        dm_page = self.client.get(reverse("messages"), {"user": self.user_a.id})
        self.assertContains(dm_page, "Group Invitation:")
        self.assertContains(dm_page, "Music Club")
        self.assertContains(dm_page, "Accept &amp; Join Group")

        join_resp = self.client.post(reverse("join_group", args=[music_club.id]), follow=True)
        self.assertEqual(join_resp.status_code, 200)
        self.assertTrue(music_club.members.filter(pk=self.user_b.pk).exists())
