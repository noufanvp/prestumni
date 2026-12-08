from datetime import timedelta

from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import ChatGroup, ChatMessage, Event, JobPost, Memory, ReelComment, ReelLike, ReelPost, SharedReel, UserProfile

User = get_user_model()


class PortalRoutesTests(TestCase):
    def test_all_navigation_routes_render_successfully(self):
        expected_pages = [
            ("home", "Home"),
            ("directory", "Directory"),
            ("events", "Events"),
            ("reels", "Reels"),
            ("memories", "Memories"),
            ("career_hub", "Career Hub"),
            ("messages", "Messages"),
            ("groups", "Group"),
            ("mentorship", "Mentorship"),
            ("donations", "Give Back"),
            ("newsletters", "Newsletters"),
            ("help", "Help &amp; Support"),
            ("notifications", "Notifications"),
            ("profile", "My Profile"),
            ("settings", "Account Settings"),
            ("login", "Sign In"),
        ]

        for url_name, expected_title in expected_pages:
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_title)

    def test_home_displays_welcome_back_with_user_name(self):
        guest_home = self.client.get(reverse("home"))
        self.assertContains(guest_home, "Welcome back, Guest")

        user = User.objects.create_user(username="home_user", password="pw", first_name="Rohan", last_name="Mehta")
        self.client.force_login(user)
        user_home = self.client.get(reverse("home"))
        self.assertContains(user_home, "Welcome back, Rohan Mehta")
        self.assertContains(user_home, "Latest Job Vacancies")
        self.assertContains(user_home, "Latest Event")
        self.assertContains(user_home, "View All")

    def test_directory_renders_teacher_and_alumni_cards(self):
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
        response = self.client.get(reverse("messages"), {"to": "Arjun Verma"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Starting conversation with: Arjun Verma")

    def test_logout_redirects_home(self):
        response = self.client.get(reverse("logout"))
        self.assertRedirects(response, reverse("home"))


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
                self.assertContains(response, f"Role: {expected_label}")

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
        response = self.client.get(reverse("directory"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Kiran Rao")
        self.assertContains(response, "Sneha Das")
        self.assertContains(response, "Batch 2019")
        self.assertContains(response, "TCS, Pune")

    def test_principal_and_administration_can_create_teacher_account(self):
        # Guest redirected to login
        self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 302)

        # Teacher & Alumni forbidden
        for restricted_user in (self.teacher, self.alumni):
            self.client.force_login(restricted_user)
            self.assertEqual(self.client.get(reverse("create_teacher")).status_code, 403)
            self.assertEqual(
                self.client.post(reverse("create_teacher"), {"username": "blocked_teacher"}).status_code,
                403,
            )

        # Principal creates a teacher account
        self.client.force_login(self.principal)
        create_get_resp = self.client.get(reverse("create_teacher"))
        self.assertEqual(create_get_resp.status_code, 200)
        self.assertNotContains(create_get_resp, "Photo url")
        resp_principal = self.client.post(
            reverse("create_teacher"),
            {
                "username": "new_teacher_1",
                "first_name": "Vikram",
                "last_name": "Joshi",
                "email": "vikram@college.edu",
                "phone": "+91 91234 56789",
                "password1": "StrongPass#2026",
                "password2": "StrongPass#2026",
            },
        )
        self.assertRedirects(resp_principal, reverse("administration"))
        created_1 = User.objects.get(username="new_teacher_1")
        self.assertEqual(created_1.profile.role, UserProfile.ROLE_TEACHER)
        self.assertEqual(created_1.profile.phone, "+91 91234 56789")

        # Administration creates a teacher account
        self.client.force_login(self.admin_staff)
        resp_admin = self.client.post(
            reverse("create_teacher"),
            {
                "username": "new_teacher_2",
                "first_name": "Neha",
                "last_name": "Kulkarni",
                "email": "neha@college.edu",
                "phone": "+91 99887 76655",
                "password1": "StrongPass#2026",
                "password2": "StrongPass#2026",
            },
        )
        self.assertRedirects(resp_admin, reverse("administration"))
        created_2 = User.objects.get(username="new_teacher_2")
        self.assertEqual(created_2.profile.role, UserProfile.ROLE_TEACHER)

        # Both created teachers appear in Directory under Teachers
        directory_resp = self.client.get(reverse("directory"), {"role": "teachers"})
        self.assertContains(directory_resp, "Vikram Joshi")
        self.assertContains(directory_resp, "Neha Kulkarni")


class RoleSwitchTests(TestCase):
    @override_settings(DEBUG=True)
    def test_switch_role_dropdown_visible_and_switches_roles_in_debug(self):
        home_resp = self.client.get(reverse("home"))
        self.assertContains(home_resp, "Test Role Switch")
        self.assertNotContains(home_resp, "Search alumni, events, jobs...")

        # Switch to Principal -> can access administration & create_teacher button
        resp_principal = self.client.post(
            reverse("switch_role"),
            {"role": UserProfile.ROLE_PRINCIPAL, "next": reverse("directory")},
            follow=True,
        )
        self.assertEqual(resp_principal.status_code, 200)
        self.assertContains(resp_principal, "Switch: Principal")
        self.assertContains(resp_principal, "+ Create Teacher Account")
        self.assertEqual(self.client.get(reverse("administration")).status_code, 200)

        # Switch to Teacher -> blocked from administration
        resp_teacher = self.client.post(
            reverse("switch_role"),
            {"role": UserProfile.ROLE_TEACHER, "next": reverse("directory")},
            follow=True,
        )
        self.assertContains(resp_teacher, "Switch: Teacher")
        self.assertNotContains(resp_teacher, "+ Create Teacher Account")
        self.assertEqual(self.client.get(reverse("administration")).status_code, 403)

        # Switch to Alumni -> blocked from administration
        resp_alumni = self.client.post(
            reverse("switch_role"),
            {"role": UserProfile.ROLE_ALUMNI, "next": reverse("home")},
            follow=True,
        )
        self.assertContains(resp_alumni, "Switch: Alumni")
        self.assertEqual(self.client.get(reverse("administration")).status_code, 403)

        # Switch to Administration -> allowed in administration
        resp_admin = self.client.post(
            reverse("switch_role"),
            {"role": UserProfile.ROLE_ADMINISTRATION, "next": reverse("administration")},
            follow=True,
        )
        self.assertEqual(resp_admin.status_code, 200)
        self.assertContains(resp_admin, "Switch: Administration")

        # Switch to Guest -> logs out
        resp_guest = self.client.post(
            reverse("switch_role"),
            {"role": "guest", "next": reverse("home")},
            follow=True,
        )
        self.assertContains(resp_guest, "Switch: Guest")

    @override_settings(DEBUG=False)
    def test_switch_role_disabled_when_debug_false(self):
        home_resp = self.client.get(reverse("home"))
        self.assertNotContains(home_resp, "Test Role Switch")

        resp = self.client.post(reverse("switch_role"), {"role": UserProfile.ROLE_PRINCIPAL})
        self.assertEqual(resp.status_code, 403)


class EventUploadTests(TestCase):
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

        # Guest & Teacher see no + Add Event dropdown
        guest_resp = self.client.get(reverse("events"))
        self.assertEqual(guest_resp.status_code, 200)
        self.assertNotContains(guest_resp, "+ Add Event")
        self.assertNotContains(guest_resp, school_url)
        self.assertNotContains(guest_resp, reunion_url)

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
                "location": "Main Auditorium",
                "event_time": "10:30",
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
                "location": "School Courtyard",
                "event_date": future_date,
                "description": "Celebrating 50 years of excellence.",
            },
            follow=True,
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "Founders Day Celebration")
        self.assertEqual(Event.objects.filter(category=Event.CATEGORY_SCHOOL).count(), 2)

        # Principal & Teacher cannot delete a school event
        event = Event.objects.first()
        for non_admin in (self.principal, self.teacher, self.alumni):
            self.client.force_login(non_admin)
            self.assertEqual(self.client.post(reverse("delete_event", args=[event.id])).status_code, 403)
            self.assertNotContains(self.client.get(reverse("events")), "Remove")

        # Administration can delete a school event
        self.client.force_login(self.admin_staff)
        self.assertContains(self.client.get(reverse("events")), "Remove")
        del_resp = self.client.post(reverse("delete_event", args=[event.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Event.objects.count(), 1)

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

        # Non-administration users (including reunion creator) cannot delete reunions; only Administration can
        for non_admin in (self.alumni, self.other_alumni, self.principal, self.teacher):
            self.client.force_login(non_admin)
            self.assertEqual(self.client.post(reverse("delete_event", args=[reunion.id])).status_code, 403)

        self.client.force_login(self.admin_staff)
        del_resp = self.client.post(reverse("delete_event", args=[reunion.id]), follow=True)
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(Event.objects.count(), 0)


class ReelPostTests(TestCase):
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
        # Guest cannot see upload button and is redirected on /reels/add/
        guest_resp = self.client.get(reverse("reels"))
        self.assertEqual(guest_resp.status_code, 200)
        self.assertNotContains(guest_resp, "+ Add Reel / Post")
        self.assertEqual(self.client.get(reverse("add_reel_post")).status_code, 302)

        for user in (self.alumni, self.teacher, self.principal, self.admin_staff):
            self.client.force_login(user)
            resp = self.client.get(reverse("reels"))
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, "+ Add Reel / Post")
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

        groups_page = self.client.get(reverse("groups"))
        self.assertContains(groups_page, "Alumni reunion highlight!")
        self.assertContains(groups_page, "All Alumni")

        # Uploader (alumni) can remove their own post
        self.client.force_login(self.alumni)
        owner_del = self.client.post(reverse("delete_reel_post", args=[item.id]), follow=True)
        self.assertEqual(owner_del.status_code, 200)
        self.assertEqual(ReelPost.objects.count(), 0)


class MemoryGalleryTests(TestCase):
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
        # Guest cannot see upload button and is redirected on /memories/upload/
        guest_resp = self.client.get(reverse("memories"))
        self.assertEqual(guest_resp.status_code, 200)
        self.assertNotContains(guest_resp, "+ Upload Photo")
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
        # Guest redirected
        self.assertEqual(self.client.get(reverse("add_job_post")).status_code, 302)
        self.assertNotContains(self.client.get(reverse("career_hub")), "+ Post Job")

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
        self.assertContains(post_resp, f"{reverse('messages')}?to=Arjun%20Verma")
        self.assertEqual(JobPost.objects.count(), 1)

        job = JobPost.objects.first()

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
        # Guest redirected
        self.assertEqual(self.client.get(reverse("create_chat_group")).status_code, 302)
        self.assertNotContains(self.client.get(reverse("messages")), "+ Create Group")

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
