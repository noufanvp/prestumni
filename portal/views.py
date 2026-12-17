import csv
import io
import secrets
from decimal import Decimal

import openpyxl
from django.contrib import messages
from django.contrib.auth import get_user_model, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse, HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.http import Http404
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import role_required
from .services import send_notification_email
from .forms import (
    AdminAlumniProfileForm,
    AlumniBatchForm,
    AlumniInvitationForm,
    DemoAuthenticationForm,
    FundraisingEventForm,
    ChatGroupForm,
    JobPostForm,
    AdminBroadcastForm,
    NotificationPreferenceForm,
    MemoryForm,
    ReelPostForm,
    ReunionEventForm,
    SchoolAnnouncementForm,
    SchoolEventForm,
    SchoolPublicationForm,
    AlumniCreateForm,
    BulkAccountUploadForm,
    PrincipalCreateForm,
    PrincipalProfileEditForm,
    TeacherCreateForm,
    TeacherProfileForm,
    UserProfileForm,
)
from .models import (
    AdminActivity,
    AlumniBatch,
    AlumniInvitation,
    ChatGroup,
    ChatGroupRead,
    ChatMessage,
    Event,
    JobPost,
    JobApplication,
    Memory,
    Notification,
    NotificationPreference,
    AdminBroadcast,
    ReelComment,
    ReelFollow,
    ReelLike,
    ReelPost,
    ReelSave,
    SchoolAnnouncement,
    SchoolPublication,
    SharedReel,
    Story,
    UserProfile,
    VerificationHistory,
    get_or_create_profile,
    generate_one_time_password,
    generate_serial_username,
    split_full_name,
    sync_alumni_group_memberships,
)

User = get_user_model()


class PortalLoginView(LoginView):
    authentication_form = DemoAuthenticationForm
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.session.set_expiry(
            None if form.cleaned_data.get("remember_me") else 0
        )
        return response

    def get_success_url(self):
        profile = get_or_create_profile(self.request.user)
        if profile.must_change_password:
            messages.info(
                self.request,
                "Please update your one-time password before continuing.",
            )
            return reverse("change_password")
        redirect_to = self.get_redirect_url()
        if redirect_to:
            return redirect_to
        if self.request.user.is_superuser or profile.has_role(UserProfile.ROLE_ADMINISTRATION):
            return reverse("administration")
        return reverse("home")


TEACHERS = [
    {
        "id": "teacher-1",
        "name": "Dr. Ananya Sharma",
        "phone": "+91 98765 43210",
        "avatar_initials": "AS",
        "avatar_bg": "linear-gradient(135deg, #4f46e5, #6366f1)",
        "photo": "",
    },
    {
        "id": "teacher-2",
        "name": "Prof. Rajesh Menon",
        "phone": "+91 98230 11456",
        "avatar_initials": "RM",
        "avatar_bg": "linear-gradient(135deg, #0ea5e9, #0284c7)",
        "photo": "",
    },
    {
        "id": "teacher-3",
        "name": "Dr. Meera Nair",
        "phone": "+91 98450 77821",
        "avatar_initials": "MN",
        "avatar_bg": "linear-gradient(135deg, #10b981, #059669)",
        "photo": "",
    },
]

ALUMNI = [
    {
        "id": "alumni-1",
        "name": "Arjun Verma",
        "batch": "2018",
        "phone": "+91 98111 22334",
        "work_place": "Google India, Bengaluru",
        "job": "Senior Software Engineer",
        "avatar_initials": "AV",
        "avatar_bg": "linear-gradient(135deg, #6366f1, #8b5cf6)",
        "photo": "",
    },
    {
        "id": "alumni-2",
        "name": "Priya Nair",
        "batch": "2020",
        "phone": "+91 98950 55667",
        "work_place": "Apollo Hospitals, Kochi",
        "job": "Clinical Data Specialist",
        "avatar_initials": "PN",
        "avatar_bg": "linear-gradient(135deg, #ec4899, #f43f5e)",
        "photo": "",
    },
    {
        "id": "alumni-3",
        "name": "Karthik Iyer",
        "batch": "2016",
        "phone": "+91 97400 88991",
        "work_place": "Zoho Corporation, Chennai",
        "job": "Product Manager",
        "avatar_initials": "KI",
        "avatar_bg": "linear-gradient(135deg, #f59e0b, #d97706)",
        "photo": "",
    },
]


SECTIONS = {
    "home": {
        "title": "Home",
        "subtitle": "Your alumni community feed, quick highlights, and recent updates.",
        "description": "Stay connected with classmates, upcoming reunions, career opportunities, and shared campus memories.",
        "items": [
            {"heading": "Alumni Directory", "text": "Reconnect with graduates across batches, departments, and cities."},
            {"heading": "Upcoming Events", "text": "RSVP to Homecoming, regional meetups, and webinar sessions."},
            {"heading": "Career Hub", "text": "Explore alumni job postings, referrals, and mentorship openings."},
            {"heading": "Memories & Groups", "text": "Browse campus photo archives and join interest or batch groups."},
        ],
    },
    "directory": {
        "title": "Directory",
        "subtitle": "Search and connect with fellow alumni across graduation years and industries.",
        "description": "Browse verified alumni profiles by name, batch year, location, or company.",
        "items": [
            {"heading": "Search by Batch", "text": "Filter classmates by graduation year and academic program."},
            {"heading": "Industry & Location", "text": "Find alumni working in your field or living in your city."},
        ],
    },
    "events": {
        "title": "Events",
        "subtitle": "Discover reunions, networking mixers, and alumni workshops.",
        "description": "View upcoming campus and virtual events and manage your RSVPs.",
        "items": [
            {"heading": "Annual Homecoming", "text": "Campus reunion weekend with panels, tours, and dinner."},
            {"heading": "Regional Chapter Mixers", "text": "In-person networking hosted by local alumni chapters."},
        ],
    },
    "memories": {
        "title": "Memories",
        "subtitle": "Revisit campus milestones, photo albums, and alumni stories.",
        "description": "Share throwback photos and celebrate memorable moments with your batch.",
        "items": [
            {"heading": "Campus Photo Archive", "text": "Curated albums from graduation ceremonies and campus festivals."},
            {"heading": "Class Stories", "text": "Reflections and life updates contributed by fellow alumni."},
        ],
    },
    "career_hub": {
        "title": "Career Hub",
        "subtitle": "Find alumni job referrals, internships, and career resources.",
        "description": "Connect with hiring alumni, post open roles, or explore mentorship programs.",
        "items": [
            {"heading": "Open Positions", "text": "Roles shared directly by alumni founders and hiring managers."},
            {"heading": "Resume & Interview Prep", "text": "Peer feedback and career guidance from experienced graduates."},
        ],
    },
    "messages": {
        "title": "Messages",
        "subtitle": "Direct conversations with classmates, mentors, and event organizers.",
        "description": "Send and manage private messages across your alumni network.",
        "items": [
            {"heading": "Inbox", "text": "View recent direct messages and connection requests."},
            {"heading": "Message Threads", "text": "Continue one-on-one conversations with fellow alumni."},
        ],
    },
    "groups": {
        "title": "Group",
        "subtitle": "Join batch chapters, interest clubs, and regional alumni groups.",
        "description": "Collaborate with alumni sharing similar academic backgrounds, hobbies, or professions.",
        "items": [
            {"heading": "Batch Chapters", "text": "Stay in touch with your graduating class and department."},
            {"heading": "Special Interest Groups", "text": "Connect around entrepreneurship, tech, arts, or volunteering."},
        ],
    },
    "mentorship": {
        "title": "Mentorship",
        "subtitle": "Pair with alumni mentors or volunteer to guide recent graduates.",
        "description": "Structured 1:1 mentorship for career transitions, higher studies, and leadership.",
        "items": [
            {"heading": "Find a Mentor", "text": "Match with senior alumni in your target role or industry."},
            {"heading": "Become a Mentor", "text": "Support students and early-career graduates."},
        ],
    },
    "donations": {
        "title": "Give Back",
        "subtitle": "Support student scholarships, campus initiatives, and community funds.",
        "description": "Contribute to programs that empower future cohorts and strengthen the alumni community.",
        "items": [
            {"heading": "Scholarship Fund", "text": "Help deserving students access education and research grants."},
            {"heading": "Campus Initiatives", "text": "Back student clubs, labs, and community outreach projects."},
        ],
    },
    "newsletters": {
        "title": "Newsletters",
        "subtitle": "Read quarterly alumni digests, spotlights, and institutional news.",
        "description": "Catch up on campus announcements, alumni achievements, and upcoming highlights.",
        "items": [
            {"heading": "Quarterly Digest", "text": "Top stories and milestones from across the alumni network."},
            {"heading": "Alumni Spotlights", "text": "Interviews featuring inspiring graduates around the world."},
        ],
    },
    "help": {
        "title": "Help & Support",
        "subtitle": "Answers to common questions and alumni office contact details.",
        "description": "Get assistance with profile verification, event tickets, or account settings.",
        "items": [
            {"heading": "Account & Verification", "text": "How to update your graduation details and contact info."},
            {"heading": "Contact Alumni Office", "text": "Reach our support team for technical or community inquiries."},
        ],
    },
    "notifications": {
        "title": "Notifications",
        "subtitle": "Stay up to date with messages, event reminders, and network activity.",
        "description": "Review recent alerts across your connections, groups, and events.",
        "items": [
            {"heading": "Event Reminders", "text": "Upcoming RSVPs and schedule changes for registered events."},
            {"heading": "Network Activity", "text": "New messages, mentorship matches, and group announcements."},
        ],
    },
    "profile": {
        "title": "My Profile",
        "subtitle": "Manage your alumni bio, graduation details, and career history.",
        "description": "Keep your public alumni profile accurate so classmates and recruiters can find you.",
        "items": [
            {"heading": "Personal & Batch Info", "text": "Display name, graduation year, department, and current city."},
            {"heading": "Experience & Bio", "text": "Current role, organization, skills, and mentorship availability."},
        ],
    },
    "settings": {
        "title": "Account Settings",
        "subtitle": "Control privacy, email preferences, and account security.",
        "description": "Customize directory visibility and notification channels.",
        "items": [
            {"heading": "Privacy Controls", "text": "Choose what contact details are visible in the directory."},
            {"heading": "Notification Preferences", "text": "Manage email digests and real-time alert settings."},
        ],
    },
}


def _matches_query(person, query):
    """Return True if any searchable field on the directory person matches query."""
    if not query:
        return True
    needle = query.lower()
    searchable = (
        person.get("name", ""),
        person.get("batch", ""),
        person.get("phone", ""),
        person.get("work_place", ""),
        person.get("job", ""),
    )
    return any(needle in value.lower() for value in searchable)


def home(request):
    import datetime as _dt

    today = timezone.localdate()
    events_qs = Event.objects.exclude(category=Event.CATEGORY_FUNDRAISING)

    next_event = events_qs.filter(event_date__gte=today).order_by("event_date", "event_time").first()
    countdown_target = ""
    if next_event:
        event_time = next_event.event_time or _dt.time(9, 0)
        countdown_target = f"{next_event.event_date.isoformat()}T{event_time.strftime('%H:%M:%S')}"
    upcoming_events_count = events_qs.filter(event_date__gte=today).count()

    # Memories: hero backdrop, mosaic and yearbook strip
    memory_list = list(Memory.objects.select_related("uploaded_by").order_by("-created_at")[:7])
    memories_count = Memory.objects.count()
    hero_memory = memory_list[0] if memory_list else None
    mosaic_memories = memory_list[:3]
    yearbook_memories = memory_list[3:6] or memory_list[:3]
    memories_extra = max(memories_count - len(mosaic_memories), 0)

    # Career Hub
    approved_jobs = JobPost.objects.filter(moderation_status=JobPost.STATUS_APPROVED)
    latest_jobs = list(approved_jobs.order_by("-created_at")[:3])
    jobs_count = approved_jobs.count()

    # Communities (real chat groups: All Alumni, batches, custom groups)
    group_rank = {ChatGroup.GROUP_ALL_ALUMNI: 0, ChatGroup.GROUP_BATCH: 1}
    groups_qs = list(ChatGroup.objects.annotate(member_total=Count("members")))
    groups_qs.sort(key=lambda g: (group_rank.get(g.group_type, 2), g.name))
    joined_group_ids = set()
    if request.user.is_authenticated:
        joined_group_ids = set(request.user.chat_groups.values_list("id", flat=True))
    communities = [
        {"group": g, "joined": g.id in joined_group_ids} for g in groups_qs[:4]
    ]
    communities_total = len(groups_qs)

    # Fundraising drives
    active_fundraising = list(
        Event.objects.filter(category=Event.CATEGORY_FUNDRAISING, is_hidden=False).order_by("-created_at")[:3]
    )

    # Latest updates feed built from real portal activity
    feed = []
    for ev in events_qs.order_by("-created_at")[:3]:
        feed.append({
            "kind": ev.get_category_display(),
            "title": ev.title,
            "text": ev.description[:90],
            "when": ev.created_at,
            "url": reverse("event_detail", args=[ev.id]),
            "thumb": ev.poster.url if ev.poster else "",
        })
    for job in latest_jobs[:2]:
        feed.append({
            "kind": "Job",
            "title": job.title,
            "text": f"{job.company}" + (f" · {job.location}" if job.location else ""),
            "when": job.created_at,
            "url": reverse("career_hub"),
            "thumb": "",
        })
    for mem in memory_list[:2]:
        feed.append({
            "kind": "Memory",
            "title": "New campus memory",
            "text": mem.description[:90],
            "when": mem.created_at,
            "url": reverse("memories"),
            "thumb": mem.image.url,
        })
    for drive in active_fundraising[:2]:
        feed.append({
            "kind": "Fundraising",
            "title": drive.title,
            "text": drive.fundraising_purpose[:90],
            "when": drive.created_at,
            "url": reverse("event_detail", args=[drive.id]),
            "thumb": "",
        })
    for note in SchoolAnnouncement.objects.filter(publication_date__lte=today).order_by("-created_at")[:2]:
        feed.append({
            "kind": "Announcement",
            "title": note.title,
            "text": note.description[:90],
            "when": note.created_at,
            "url": reverse("home"),
            "thumb": "",
        })
    for pub in SchoolPublication.objects.order_by("-created_at")[:2]:
        feed.append({
            "kind": pub.get_publication_type_display(),
            "title": pub.title,
            "text": f"{pub.publication_year}",
            "when": pub.created_at,
            "url": pub.file.url,
            "thumb": "",
        })
    feed.sort(key=lambda item: item["when"], reverse=True)
    latest_updates = feed[:4]

    # Recent direct conversations for the signed-in user
    recent_threads = []
    unread_total = 0
    if request.user.is_authenticated:
        seen_ids = set()
        recent = (
            ChatMessage.objects.filter(
                Q(sender=request.user) | Q(recipient=request.user),
                group__isnull=True,
                recipient__isnull=False,
            )
            .select_related("sender", "recipient")
            .order_by("-created_at")[:60]
        )
        for msg in recent:
            other = msg.recipient if msg.sender_id == request.user.id else msg.sender
            if other.id in seen_ids:
                continue
            seen_ids.add(other.id)
            recent_threads.append({
                "user": other,
                "last": msg,
                "from_me": msg.sender_id == request.user.id,
                "unread": ChatMessage.objects.filter(sender=other, recipient=request.user, is_read=False).count(),
            })
            if len(recent_threads) == 3:
                break
        unread_total = ChatMessage.objects.filter(recipient=request.user, is_read=False).count()

    profile = get_or_create_profile(request.user) if request.user.is_authenticated else None
    network_count = UserProfile.objects.filter(
        role__in=[UserProfile.ROLE_ALUMNI, UserProfile.ROLE_TEACHER, UserProfile.ROLE_PRINCIPAL]
    ).count()

    return render(
        request,
        "portal/home.html",
        {
            "section": SECTIONS["home"],
            "profile": profile,
            "next_event": next_event,
            "countdown_target": countdown_target,
            "upcoming_events_count": upcoming_events_count,
            "hero_memory": hero_memory,
            "mosaic_memories": mosaic_memories,
            "yearbook_memories": yearbook_memories,
            "memories_count": memories_count,
            "memories_extra": memories_extra,
            "latest_jobs": latest_jobs,
            "jobs_count": jobs_count,
            "communities": communities,
            "communities_total": communities_total,
            "active_fundraising": active_fundraising,
            "latest_updates": latest_updates,
            "recent_threads": recent_threads,
            "unread_total": unread_total,
            "network_count": network_count,
        },
    )


def _profile_to_directory_entry(user_profile):
    """Convert a database UserProfile into the dictionary format used by Directory cards."""
    full_name = user_profile.user.get_full_name() or user_profile.user.get_username()
    initials = "".join(part[0] for part in full_name.split()[:2]).upper() or "U"
    return {
        "id": f"user-{user_profile.user_id}",
        "name": full_name,
        "batch": user_profile.batch,
        "phone": user_profile.phone or "Not provided",
        "work_place": user_profile.work_place or "Not provided",
        "job": user_profile.job or "Alumni",
        "avatar_initials": initials,
        "avatar_bg": "linear-gradient(135deg, #4f46e5, #0ea5e9)",
        "photo": user_profile.photo.url if user_profile.photo else "",
        "tenure_label": user_profile.tenure_label,
        "is_current_principal": user_profile.is_current_principal,
        "department": user_profile.department,
        "designation": user_profile.designation,
    }


def directory(request):
    query = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "all").strip().lower()
    if role_filter == "principals":
        role_filter = "principal"
    if role_filter not in {"all", "principal", "teachers", "alumni"}:
        role_filter = "all"

    db_principals = [
        _profile_to_directory_entry(p)
        for p in UserProfile.objects.select_related("user")
        .filter(role=UserProfile.ROLE_PRINCIPAL)
        .order_by("-is_current_principal", "-tenure_start_year", "user__first_name")
    ]
    db_teachers = [
        _profile_to_directory_entry(p)
        for p in UserProfile.objects.select_related("user").filter(role=UserProfile.ROLE_TEACHER)
    ]
    db_alumni = [
        _profile_to_directory_entry(p)
        for p in UserProfile.objects.select_related("user").filter(role=UserProfile.ROLE_ALUMNI)
    ]

    all_teachers = db_teachers if db_teachers else TEACHERS
    all_alumni = db_alumni if len(db_alumni) >= 2 else (ALUMNI + db_alumni)

    batch_filter = request.GET.get("batch", "").strip()
    batch_options = sorted(
        {str(a.get("batch", "")).strip() for a in all_alumni if str(a.get("batch", "")).strip()},
        reverse=True,
    )
    if batch_filter and role_filter in {"principal", "teachers"}:
        batch_filter = ""

    merged_principals = (
        [p for p in db_principals if _matches_query(p, query)]
        if role_filter in {"all", "principal"} and not batch_filter
        else []
    )
    merged_teachers = (
        [t for t in all_teachers if _matches_query(t, query)]
        if role_filter in {"all", "teachers"} and not batch_filter
        else []
    )
    merged_alumni = [
        a
        for a in all_alumni
        if _matches_query(a, query)
        and (not batch_filter or str(a.get("batch", "")).strip() == batch_filter)
    ] if role_filter in {"all", "alumni"} else []
    combined = merged_principals + merged_teachers + merged_alumni
    if role_filter == "principal":
        combined = merged_principals
    elif role_filter == "teachers":
        combined = merged_teachers
    elif role_filter == "alumni":
        combined = merged_alumni
    page_obj = Paginator(combined, 24).get_page(request.GET.get("page", 1))
    page_roles = []
    for person in page_obj.object_list:
        if person in merged_principals:
            role_type = "principal"
        elif person in merged_teachers:
            role_type = "teacher"
        else:
            role_type = "alumni"
        page_roles.append((person, role_type))
    paged_principals = [person for person, role_type in page_roles if role_type == "principal"]
    paged_teachers = [person for person, role_type in page_roles if role_type == "teacher"]
    paged_alumni = [person for person, role_type in page_roles if role_type == "alumni"]

    can_create_principal = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(
            UserProfile.ROLE_ADMINISTRATION,
        )
    )
    can_create_teacher = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(
            UserProfile.ROLE_ADMINISTRATION,
            UserProfile.ROLE_PRINCIPAL,
        )
    )
    can_create_alumni = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(
            UserProfile.ROLE_TEACHER,
            UserProfile.ROLE_ADMINISTRATION,
        )
    )

    return render(
        request,
        "portal/directory.html",
        {
            "section": SECTIONS["directory"],
            "search_query": query,
            "role_filter": role_filter,
            "batch_filter": batch_filter,
            "batch_options": batch_options,
            "principals": paged_principals,
            "teachers": paged_teachers,
            "alumni": paged_alumni,
            "page_obj": page_obj,
            "can_create_principal": can_create_principal,
            "can_create_teacher": can_create_teacher,
            "can_create_alumni": can_create_alumni,
        },
    )


def alumni_detail(request, alumni_id):
    return render(request, "portal/alumni_detail.html", {
        "section": SECTIONS["directory"],
        "alumni_id": alumni_id,
    })


def _is_admin_user(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or get_or_create_profile(user).has_role(UserProfile.ROLE_ADMINISTRATION)
        )
    )


def _can_edit_or_delete_event(user, event):
    if not user.is_authenticated:
        return False
    if _is_admin_user(user):
        return True
    return bool(event.created_by_id and event.created_by_id == user.id)


def _can_manage_events(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return get_or_create_profile(user).has_role(
        UserProfile.ROLE_PRINCIPAL,
        UserProfile.ROLE_ADMINISTRATION,
    )


def events(request):
    query = request.GET.get("q", "").strip()
    active_tab = request.GET.get("tab", "all").strip().lower()
    if active_tab not in ("all", "school", "reunion", "fundraising"):
        active_tab = "all"

    qs = Event.objects.select_related("created_by", "created_by__profile")
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(venue__icontains=query)
            | Q(location__icontains=query)
            | Q(organizer__icontains=query)
            | Q(batch__icontains=query)
        )

    if active_tab == "school":
        qs = qs.filter(category=Event.CATEGORY_SCHOOL)
    elif active_tab == "reunion":
        qs = qs.filter(category=Event.CATEGORY_REUNION)
    elif active_tab == "fundraising":
        qs = qs.filter(category=Event.CATEGORY_FUNDRAISING)

    ordered = list(qs.order_by("event_date", "event_time", "-created_at"))
    for event in ordered:
        allowed = _can_edit_or_delete_event(request.user, event)
        event.can_edit = allowed
        event.can_remove = allowed
    is_admin_manager = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    )
    fundraising_events = [
        event
        for event in ordered
        if event.category == Event.CATEGORY_FUNDRAISING and (is_admin_manager or not event.is_hidden)
    ]
    non_fundraising = [
        event for event in ordered if event.category != Event.CATEGORY_FUNDRAISING
    ]
    upcoming_events = [
        event for event in non_fundraising if event.status != Event.STATUS_COMPLETED
    ]
    past_events = [
        event for event in reversed(non_fundraising) if event.status == Event.STATUS_COMPLETED
    ]

    return render(
        request,
        "portal/events.html",
        {
            "section": SECTIONS["events"],
            "active_tab": active_tab,
            "upcoming_events": upcoming_events,
            "fundraising_events": fundraising_events,
            "past_events": past_events,
            "can_add_school_events": _can_manage_events(request.user),
            "can_edit_school_events": _can_manage_events(request.user),
            "can_edit_reunions": (
                request.user.is_authenticated
                and (
                    request.user.is_superuser
                    or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
                )
            ),
            "can_add_reunion": (
                request.user.is_authenticated
                and (
                    request.user.is_superuser
                    or get_or_create_profile(request.user).has_role(
                        UserProfile.ROLE_ALUMNI,
                        UserProfile.ROLE_ADMINISTRATION,
                    )
                )
            ),
            "can_add_fundraising": is_admin_manager,
            "can_manage_fundraising": is_admin_manager,
            "can_remove_events": (
                request.user.is_authenticated
                and (
                    request.user.is_superuser
                    or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
                )
            ),
            "search_query": query,
        },
    )


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def add_school_event(request):
    if request.method == "POST":
        form = SchoolEventForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.category = Event.CATEGORY_SCHOOL
            event.created_by = request.user
            event.save()
            messages.success(request, f'School event "{event.title}" has been added.')
            return redirect("event_detail", event_id=event.id)
    else:
        form = SchoolEventForm()

    return render(
        request,
        "portal/upload_event.html",
        {
            "form": form,
            "event_kind": "school",
            "page_heading": "Add School Event",
            "intro_text": "Publish an official school event. Principal and Administration accounts can create, edit, and update School Events.",
            "submit_label": "Add School Event",
        },
    )


@login_required
def edit_school_event(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    if not _can_edit_or_delete_event(request.user, event):
        return HttpResponseForbidden("You can only edit events you submitted.")
    is_reunion = event.category == Event.CATEGORY_REUNION
    is_fundraising = event.category == Event.CATEGORY_FUNDRAISING

    if is_reunion:
        form_class = ReunionEventForm
        event_kind = "reunion"
        page_heading = "Edit Reunion"
        intro_text = "Update the reunion details, schedule, scope, or poster."
        label = "Reunion"
    elif is_fundraising:
        form_class = FundraisingEventForm
        event_kind = "fundraising"
        page_heading = "Edit Fundraising Event"
        intro_text = "Update the fundraising event details, target goal, schedule, or poster."
        label = "Fundraising event"
    else:
        form_class = SchoolEventForm
        event_kind = "school"
        page_heading = "Edit School Event"
        intro_text = "Update the poster, schedule, venue, location, or other details. Changes are saved to the school database."
        label = "School event"

    previous_poster = event.poster.name if event.poster else ""

    if request.method == "POST":
        form = form_class(request.POST, request.FILES, instance=event)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.category = event.category
            if not updated.created_by_id:
                updated.created_by = request.user
            updated.save()
            if previous_poster and (not updated.poster or updated.poster.name != previous_poster):
                updated.poster.storage.delete(previous_poster)
            messages.success(request, f'{label} "{updated.title}" has been updated.')
            return redirect("event_detail", event_id=updated.id)
    else:
        form = form_class(instance=event)

    return render(
        request,
        "portal/upload_event.html",
        {
            "form": form,
            "event": event,
            "event_kind": event_kind,
            "page_heading": page_heading,
            "intro_text": intro_text,
            "submit_label": "Save Changes",
        },
    )


def event_detail(request, event_id):
    event = get_object_or_404(
        Event.objects.select_related("created_by", "created_by__profile"),
        pk=event_id,
    )
    can_manage_this_event = _can_edit_or_delete_event(request.user, event)
    can_manage_fundraising = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    )
    return render(
        request,
        "portal/event_detail.html",
        {
            "event": event,
            "can_edit_school_events": can_manage_this_event,
            "can_edit_event": can_manage_this_event,
            "can_remove_events": can_manage_this_event,
            "can_manage_fundraising": can_manage_fundraising,
        },
    )


@role_required(UserProfile.ROLE_ALUMNI, UserProfile.ROLE_ADMINISTRATION)
def add_reunion_event(request):
    user_profile = get_or_create_profile(request.user)
    if request.method == "POST":
        form = ReunionEventForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.category = Event.CATEGORY_REUNION
            event.created_by = request.user
            event.save()
            messages.success(request, f'Reunion "{event.title}" has been added.')
            return redirect(f"{redirect('events').url}?tab=reunion")
    else:
        form = ReunionEventForm(initial={"batch": user_profile.batch})

    return render(
        request,
        "portal/upload_event.html",
        {
            "form": form,
            "event_kind": "reunion",
            "page_heading": "Add Reunion",
            "intro_text": "Organize a reunion for your batch or class. Alumni and Administration accounts can add reunions.",
            "submit_label": "Add Reunion",
        },
    )


@role_required(UserProfile.ROLE_ADMINISTRATION)
def add_fundraising_event(request):
    if request.method == "POST":
        form = FundraisingEventForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.category = Event.CATEGORY_FUNDRAISING
            event.created_by = request.user
            event.save()
            messages.success(request, f'Fundraising event "{event.title}" has been added.')
            return redirect(f"{redirect('events').url}?tab=fundraising")
    else:
        form = FundraisingEventForm()

    return render(
        request,
        "portal/upload_event.html",
        {
            "form": form,
            "event_kind": "fundraising",
            "page_heading": "Add Fundraising Event",
            "intro_text": "Administration can publish a fundraising drive for event sponsorships or school initiatives with purpose, target amount, and payment QR code.",
            "submit_label": "Add Fundraising Event",
        },
    )


@role_required(UserProfile.ROLE_ADMINISTRATION)
@require_POST
def update_fundraising_collected(request, event_id):
    event = get_object_or_404(Event, pk=event_id, category=Event.CATEGORY_FUNDRAISING)
    raw_amount = (request.POST.get("fundraising_collected") or "").strip()
    try:
        amount = Decimal(raw_amount)
        if amount < 0:
            raise ValueError("Negative amount")
    except Exception:
        messages.error(request, "Please enter a valid non-negative collected amount.")
        return redirect(request.META.get("HTTP_REFERER") or f"{reverse('events')}?tab=fundraising")

    event.fundraising_collected = amount
    event.save(update_fields=["fundraising_collected", "updated_at"])
    messages.success(request, f'Updated collected amount for "{event.title}" to ₹{amount:,.0f}.')
    return redirect(request.META.get("HTTP_REFERER") or f"{reverse('events')}?tab=fundraising")


@role_required(UserProfile.ROLE_ADMINISTRATION)
@require_POST
def toggle_fundraising_visibility(request, event_id):
    event = get_object_or_404(Event, pk=event_id, category=Event.CATEGORY_FUNDRAISING)
    event.is_hidden = not event.is_hidden
    event.save(update_fields=["is_hidden", "updated_at"])
    state_label = "hidden" if event.is_hidden else "visible"
    messages.success(request, f'Fundraising "{event.title}" is now {state_label}.')
    return redirect(request.META.get("HTTP_REFERER") or f"{reverse('events')}?tab=fundraising")


@require_POST
@login_required
def delete_event(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    if not _can_edit_or_delete_event(request.user, event):
        return HttpResponseForbidden("You can only remove events you submitted.")
    title = event.title
    poster = event.poster
    event.delete()
    if poster:
        poster.delete(save=False)
    messages.success(request, f'Event "{title}" has been removed.')
    return redirect("events")


def memories(request):
    query = request.GET.get("q", "").strip()
    qs = Memory.objects.select_related("uploaded_by", "uploaded_by__profile").all()
    if query:
        qs = qs.filter(
            Q(description__icontains=query)
            | Q(uploaded_by__first_name__icontains=query)
            | Q(uploaded_by__last_name__icontains=query)
            | Q(uploaded_by__username__icontains=query)
        )

    can_admin_delete = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    )

    return render(
        request,
        "portal/memories.html",
        {
            "section": SECTIONS["memories"],
            "memories": qs,
            "can_upload_memory": request.user.is_authenticated,
            "can_admin_delete": can_admin_delete,
            "search_query": query,
        },
    )


@login_required
def upload_memory(request):
    if request.method == "POST":
        form = MemoryForm(request.POST, request.FILES)
        if form.is_valid():
            memory = form.save(commit=False)
            memory.uploaded_by = request.user
            memory.save()
            messages.success(request, "Memory photo uploaded to the gallery.")
            return redirect("memories")
    else:
        form = MemoryForm()

    return render(
        request,
        "portal/upload_memory.html",
        {
            "form": form,
        },
    )


@login_required
@require_POST
def delete_memory(request, memory_id):
    memory = get_object_or_404(Memory, pk=memory_id)
    is_admin = request.user.is_superuser or get_or_create_profile(request.user).has_role(
        UserProfile.ROLE_ADMINISTRATION
    )
    if not (is_admin or memory.uploaded_by_id == request.user.id):
        return HttpResponseForbidden("You do not have permission to remove this memory.")
    memory.delete()
    messages.success(request, "Memory removed from the gallery.")
    return redirect("memories")


def reels(request):
    active_tab = request.GET.get("tab", ReelPost.TYPE_REEL).strip().lower()
    if active_tab not in (ReelPost.TYPE_REEL, ReelPost.TYPE_POST, "stories"):
        active_tab = ReelPost.TYPE_REEL

    if active_tab == "stories":
        items = []
        page_obj = None
    else:
        items_qs = (
            ReelPost.objects.select_related("author", "author__profile")
            .prefetch_related("likes", "comments__author__profile", "shares")
            .filter(post_type=active_tab)
            .annotate(
                likes_total=Count("likes", distinct=True),
                comments_total=Count("comments", distinct=True),
            )
            .order_by("-created_at")
        )
        paginator = Paginator(items_qs, 12)
        page_obj = paginator.get_page(request.GET.get("page", 1))
        items = page_obj.object_list

    liked_ids = set()
    saved_ids = set()
    followed_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(
            ReelLike.objects.filter(user=request.user).values_list("reel_post_id", flat=True)
        )
        saved_ids = set(
            ReelSave.objects.filter(user=request.user).values_list("reel_post_id", flat=True)
        )
        followed_ids = set(
            ReelFollow.objects.filter(follower=request.user).values_list("creator_id", flat=True)
        )

    stories = Story.objects.filter(expires_at__gt=timezone.now()).select_related("author", "author__profile")

    can_add_reel_post = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(
            UserProfile.ROLE_ALUMNI,
            UserProfile.ROLE_TEACHER,
            UserProfile.ROLE_PRINCIPAL,
            UserProfile.ROLE_ADMINISTRATION,
        )
    )
    can_admin_delete = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    )

    message_recipients = []
    suggested_alumni = []
    if request.user.is_authenticated:
        message_recipients = (
            User.objects.exclude(pk=request.user.pk)
            .order_by("first_name", "username")[:25]
        )
        suggested_alumni = (
            User.objects.exclude(pk=request.user.pk)
            .filter(profile__role=UserProfile.ROLE_ALUMNI)
            .select_related("profile")
            .order_by("-date_joined")[:6]
        )

    return render(
        request,
        "portal/reels.html",
        {
            "active_tab": active_tab,
            "items": items,
            "liked_ids": liked_ids,
            "saved_ids": saved_ids,
            "followed_ids": followed_ids,
            "stories": stories,
            "page_obj": page_obj,
            "can_add_reel_post": can_add_reel_post,
            "can_admin_delete": can_admin_delete,
            "message_recipients": message_recipients,
            "suggested_alumni": suggested_alumni,
            "group_choices": ["All Alumni", "Batch Chapter", "Tech & Startups", "Cultural & Sports"],
        },
    )


@login_required
@require_POST
def toggle_reel_like(request, item_id):
    item = get_object_or_404(ReelPost, pk=item_id)
    like, created = ReelLike.objects.get_or_create(reel_post=item, user=request.user)
    if not created:
        like.delete()
        liked = False
    else:
        liked = True
        if item.author_id != request.user.id:
            dedupe = f"post-like:{item.id}:{request.user.id}"
            Notification.objects.get_or_create(
                recipient=item.author,
                dedupe_key=dedupe,
                defaults={
                    "notification_type": Notification.TYPE_POST_LIKE,
                    "title": "Someone liked your post",
                    "message": f"{request.user.get_full_name() or request.user.username} liked your {item.get_post_type_display().lower()}.",
                    "link_url": "/reels/",
                },
            )

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"liked": liked, "likes_count": item.likes.count()})
    return redirect("reels")


@login_required
@require_POST
def add_reel_comment(request, item_id):
    item = get_object_or_404(ReelPost, pk=item_id)
    text = request.POST.get("text", "").strip()
    if not text:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"error": "Comment cannot be empty."}, status=400)
        messages.error(request, "Comment cannot be empty.")
        return redirect("reels")

    comment = ReelComment.objects.create(reel_post=item, author=request.user, text=text[:500])
    if item.author_id != request.user.id:
        dedupe = f"post-comment:{item.id}:{request.user.id}:{comment.id}"
        Notification.objects.create(
            recipient=item.author,
            dedupe_key=dedupe,
            notification_type=Notification.TYPE_POST_COMMENT,
            title="Someone commented on your post",
            message=f"{request.user.get_full_name() or request.user.username}: {comment.text[:180]}",
            link_url="/reels/",
        )
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        profile = get_or_create_profile(request.user)
        return JsonResponse(
            {
                "author": request.user.get_full_name() or request.user.username,
                "role": profile.get_role_display(),
                "text": comment.text,
                "comments_count": item.comments.count(),
            }
        )
    messages.success(request, "Comment added.")
    return redirect("reels")


@login_required
@require_POST
def share_reel_post(request, item_id):
    item = get_object_or_404(ReelPost, pk=item_id)
    target = request.POST.get("target", "").strip().lower()
    if target not in (SharedReel.TARGET_MESSAGES, SharedReel.TARGET_GROUPS):
        return HttpResponseBadRequest("Invalid share target.")

    recipient = request.POST.get("recipient", "").strip()[:150]
    note = request.POST.get("note", "").strip()[:300]
    if not recipient:
        recipient = "All Alumni" if target == SharedReel.TARGET_GROUPS else "General Inbox"

    SharedReel.objects.create(
        reel_post=item,
        shared_by=request.user,
        target=target,
        recipient=recipient,
        note=note,
    )
    if target == SharedReel.TARGET_GROUPS:
        grp, _ = ChatGroup.objects.get_or_create(name=recipient)
        ChatMessage.objects.create(
            sender=request.user,
            group=grp,
            body=note or f"Shared a {item.get_post_type_display().lower()}",
            shared_reel=item,
        )
    else:
        matched_user = User.objects.filter(username__iexact=recipient).first()
        if not matched_user:
            for candidate in User.objects.exclude(pk=request.user.pk):
                if (candidate.get_full_name() or candidate.username).lower() == recipient.lower():
                    matched_user = candidate
                    break
        if matched_user:
            ChatMessage.objects.create(
                sender=request.user,
                recipient=matched_user,
                body=note or f"Shared a {item.get_post_type_display().lower()}",
                shared_reel=item,
            )
    target_label = "Messages" if target == SharedReel.TARGET_MESSAGES else "Groups"
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(
            {
                "shared": True,
                "target": target_label,
                "recipient": recipient,
                "shares_count": item.shares.count(),
            }
        )
    messages.success(request, f"Shared to {target_label} ({recipient}).")
    return redirect("reels")


@role_required(
    UserProfile.ROLE_ALUMNI,
    UserProfile.ROLE_TEACHER,
    UserProfile.ROLE_PRINCIPAL,
    UserProfile.ROLE_ADMINISTRATION,
)
def add_reel_post(request):
    if request.method == "POST":
        form = ReelPostForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.author = request.user
            item.save()
            messages.success(request, f"Your {item.get_post_type_display().lower()} has been published.")
            return redirect(f"{redirect('reels').url}?tab={item.post_type}")
    else:
        initial_type = request.GET.get("type", "").strip().lower()
        initial = {"post_type": initial_type} if initial_type in (ReelPost.TYPE_REEL, ReelPost.TYPE_POST) else {}
        form = ReelPostForm(initial=initial)

    return render(
        request,
        "portal/add_reel_post.html",
        {
            "form": form,
        },
    )


@login_required
@require_POST
def delete_reel_post(request, item_id):
    item = get_object_or_404(ReelPost, pk=item_id)
    is_admin = request.user.is_superuser or get_or_create_profile(request.user).has_role(
        UserProfile.ROLE_ADMINISTRATION
    )
    if not (is_admin or item.author_id == request.user.id):
        return HttpResponseForbidden("You do not have permission to remove this item.")
    item.delete()
    messages.success(request, "Item removed.")
    return redirect("reels")


@role_required(
    UserProfile.ROLE_ALUMNI,
    UserProfile.ROLE_TEACHER,
    UserProfile.ROLE_PRINCIPAL,
    UserProfile.ROLE_ADMINISTRATION,
)
def edit_reel_post(request, item_id):
    item = get_object_or_404(ReelPost, pk=item_id)
    is_admin = request.user.is_superuser or get_or_create_profile(request.user).has_role(
        UserProfile.ROLE_ADMINISTRATION
    )
    if item.author_id != request.user.id and not is_admin:
        return HttpResponseForbidden("You do not have permission to edit this item.")

    if request.method == "POST":
        form = ReelPostForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, "Post updated.")
            return redirect(f"{redirect('reels').url}?tab={item.post_type}")
    else:
        form = ReelPostForm(instance=item)
    return render(request, "portal/edit_reel_post.html", {"form": form, "item": item})


@login_required
@require_POST
def toggle_reel_save(request, item_id):
    item = get_object_or_404(ReelPost, pk=item_id)
    save, created = ReelSave.objects.get_or_create(reel_post=item, user=request.user)
    if not created:
        save.delete()
        saved = False
    else:
        saved = True
    return JsonResponse({"saved": saved, "saves_count": item.saves.count()})


@login_required
@require_POST
def toggle_reel_follow(request, user_id):
    creator = get_object_or_404(User, pk=user_id)
    if creator.pk == request.user.pk:
        return JsonResponse({"error": "You cannot follow yourself."}, status=400)
    follow, created = ReelFollow.objects.get_or_create(follower=request.user, creator=creator)
    if not created:
        follow.delete()
        following = False
    else:
        following = True
        dedupe = f"follow:{creator.id}:{request.user.id}"
        Notification.objects.get_or_create(
            recipient=creator,
            dedupe_key=dedupe,
            defaults={
                "notification_type": Notification.TYPE_POST_FOLLOW,
                "title": "Someone followed you",
                "message": f"{request.user.get_full_name() or request.user.username} started following you.",
                "link_url": "/directory/",
            },
        )
    return JsonResponse({"following": following})


@role_required(
    UserProfile.ROLE_ALUMNI,
    UserProfile.ROLE_TEACHER,
    UserProfile.ROLE_PRINCIPAL,
    UserProfile.ROLE_ADMINISTRATION,
)
@require_POST
def add_story(request):
    image = request.FILES.get("image")
    video = request.FILES.get("video")
    caption = request.POST.get("caption", "").strip()[:300]
    if not image and not video:
        return JsonResponse({"error": "Choose an image or short video."}, status=400)
    if image and (image.size > 10 * 1024 * 1024 or getattr(image, "content_type", "") not in ("image/jpeg", "image/png", "image/webp")):
        return JsonResponse({"error": "Use a JPEG, PNG, or WebP image under 10 MB."}, status=400)
    if video and (video.size > 30 * 1024 * 1024 or getattr(video, "content_type", "") not in ("video/mp4", "video/webm", "video/quicktime")):
        return JsonResponse({"error": "Use an MP4, WebM, or MOV short video under 30 MB."}, status=400)
    story = Story.objects.create(
        author=request.user,
        image=image,
        video=video,
        caption=caption,
        expires_at=timezone.now() + timezone.timedelta(hours=24),
    )
    return JsonResponse({
        "created": True,
        "id": story.id,
    })


def career_hub(request):
    query = request.GET.get("q", "").strip()
    job_type = request.GET.get("type", "").strip()
    category = request.GET.get("category", "").strip()
    internship_only = request.GET.get("tab") == "internships"
    qs = JobPost.objects.select_related("posted_by", "posted_by__profile").all()
    is_admin = request.user.is_authenticated and (
        request.user.is_superuser or get_or_create_profile(request.user).has_role(
            UserProfile.ROLE_ADMINISTRATION, UserProfile.ROLE_PRINCIPAL
        )
    )
    if not is_admin:
        if request.user.is_authenticated:
            qs = qs.filter(
                Q(moderation_status=JobPost.STATUS_APPROVED)
                | Q(posted_by=request.user)
            )
        else:
            qs = qs.filter(moderation_status=JobPost.STATUS_APPROVED)
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(company__icontains=query)
            | Q(location__icontains=query)
            | Q(caption__icontains=query)
            | Q(posted_by__first_name__icontains=query)
            | Q(posted_by__last_name__icontains=query)
        )
    if job_type:
        qs = qs.filter(job_type=job_type)
    if category:
        qs = qs.filter(category=category)
    if internship_only:
        qs = qs.filter(job_type=JobPost.JOB_INTERNSHIP)

    can_add_job = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(
            UserProfile.ROLE_ALUMNI,
            UserProfile.ROLE_ADMINISTRATION,
        )
    )
    can_admin_delete = request.user.is_authenticated and (
        request.user.is_superuser
        or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    )

    applications = JobApplication.objects.none()
    if request.user.is_authenticated:
        applications = JobApplication.objects.filter(
            Q(applicant=request.user) | Q(job__posted_by=request.user)
        ).select_related("job", "applicant")
        if is_admin:
            applications = JobApplication.objects.select_related("job", "applicant").all()
    qs = qs.select_related("posted_by", "posted_by__profile")
    jobs_page = Paginator(qs, 12).get_page(request.GET.get("page", 1))
    return render(
        request,
        "portal/career_hub.html",
        {
            "section": SECTIONS["career_hub"],
            "jobs": jobs_page.object_list,
            "page_obj": jobs_page,
            "can_add_job": can_add_job,
            "can_admin_delete": can_admin_delete,
            "is_admin": is_admin,
            "applications": applications,
            "search_query": query,
        },
    )


@role_required(UserProfile.ROLE_ALUMNI, UserProfile.ROLE_ADMINISTRATION)
def add_job_post(request):
    user_profile = get_or_create_profile(request.user)
    if request.method == "POST":
        form = JobPostForm(request.POST)
        if form.is_valid():
            job = form.save(commit=False)
            job.posted_by = request.user
            if not request.user.is_superuser and not user_profile.has_role(
                UserProfile.ROLE_ADMINISTRATION, UserProfile.ROLE_PRINCIPAL
            ):
                job.moderation_status = JobPost.STATUS_PENDING
            job.save()
            messages.success(request, f'Job post "{job.title}" at {job.company} has been published.')
            return redirect("career_hub")
    else:
        form = JobPostForm(initial={"company": user_profile.work_place})

    return render(
        request,
        "portal/add_job.html",
        {
            "form": form,
        },
    )


@role_required(UserProfile.ROLE_ALUMNI, UserProfile.ROLE_ADMINISTRATION)
def edit_job_post(request, job_id):
    job = get_object_or_404(JobPost, pk=job_id)
    if job.posted_by_id != request.user.id and not (
        request.user.is_superuser or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    ):
        return HttpResponseForbidden("You can only edit your own job listing.")
    if request.method == "POST":
        form = JobPostForm(request.POST, instance=job)
        if form.is_valid():
            form.save()
            messages.success(request, "Job listing updated.")
            return redirect("career_hub")
    else:
        form = JobPostForm(instance=job)
    return render(request, "portal/edit_job.html", {"form": form, "job": job})


@login_required
@require_POST
def withdraw_job_application(request, application_id):
    application = get_object_or_404(JobApplication, pk=application_id, applicant=request.user)
    application.delete()
    messages.success(request, "Application withdrawn.")
    return redirect("career_hub")


@role_required(UserProfile.ROLE_ALUMNI, UserProfile.ROLE_ADMINISTRATION)
@login_required
@require_POST
def update_job_application(request, application_id):
    application = get_object_or_404(JobApplication, pk=application_id)
    if application.job.posted_by_id != request.user.id and not (
        request.user.is_superuser or get_or_create_profile(request.user).has_role(UserProfile.ROLE_ADMINISTRATION)
    ):
        return HttpResponseForbidden("Only the job poster or an administrator can update this application.")
    status = request.POST.get("status", "")
    if status not in dict(JobApplication.STATUS_CHOICES):
        return HttpResponseBadRequest("Invalid application status.")
    application.status = status
    application.save(update_fields=["status", "updated_at"])
    Notification.objects.create(
        recipient=application.applicant,
        notification_type=Notification.TYPE_APPLICATION_STATUS,
        title="Application status changed",
        message=f"Your application for {application.job.title} is now {application.get_status_display()}.",
        link_url="/career-hub/",
        dedupe_key=f"job-status:{application.id}:{status}",
    )
    messages.success(request, "Application status updated.")
    return redirect("career_hub")


@login_required
def download_job_resume(request, application_id):
    """Serve a CV only to its applicant, the job poster, or an administrator."""
    application = get_object_or_404(JobApplication.objects.select_related("job"), pk=application_id)
    profile = get_or_create_profile(request.user)
    allowed = (
        request.user.is_superuser
        or profile.has_role(UserProfile.ROLE_ADMINISTRATION, UserProfile.ROLE_PRINCIPAL)
        or application.applicant_id == request.user.id
        or application.job.posted_by_id == request.user.id
    )
    if not allowed:
        return HttpResponseForbidden("You do not have permission to view this CV.")
    response = FileResponse(application.resume.open("rb"), content_type="application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="{application.resume.name.rsplit("/", 1)[-1]}"'
    return response


@login_required
@require_POST
def delete_job_post(request, job_id):
    job = get_object_or_404(JobPost, pk=job_id)
    is_admin = request.user.is_superuser or get_or_create_profile(request.user).has_role(
        UserProfile.ROLE_ADMINISTRATION
    )
    if not (is_admin or job.posted_by_id == request.user.id):
        return HttpResponseForbidden("You do not have permission to remove this job post.")
    title = job.title
    job.delete()
    messages.success(request, f'Job post "{title}" has been removed.')
    return redirect("career_hub")
    job = get_object_or_404(JobPost, pk=job_id)
    is_admin = request.user.is_superuser or get_or_create_profile(request.user).has_role(
        UserProfile.ROLE_ADMINISTRATION
    )
    if not (is_admin or job.posted_by_id == request.user.id):
        return HttpResponseForbidden("You do not have permission to remove this job post.")
    title = job.title
    job.delete()
    messages.success(request, f'Job post "{title}" has been removed.')
    return redirect("career_hub")


def _render_messages_and_groups(request, default_tab="messages"):
    active_tab = request.GET.get("tab", default_tab).strip().lower()
    if active_tab not in ("messages", "groups"):
        active_tab = default_tab

    recipient_param = request.GET.get("to", "").strip()
    user_id_param = request.GET.get("user", "").strip()
    group_id_param = request.GET.get("group", "").strip()

    all_users_qs = User.objects.select_related("profile").order_by("first_name", "last_name", "username")
    if request.user.is_authenticated:
        all_users_qs = all_users_qs.exclude(pk=request.user.pk)
    contacts_list = list(all_users_qs)
    groups_list = list(ChatGroup.objects.prefetch_related("members").all())

    active_user = None
    active_group = None

    if group_id_param.isdigit():
        active_group = next((g for g in groups_list if g.id == int(group_id_param)), None)
        if active_group:
            active_tab = "groups"
    elif user_id_param.isdigit():
        active_user = next((u for u in contacts_list if u.id == int(user_id_param)), None)
        if active_user:
            active_tab = "messages"
    elif recipient_param:
        active_tab = "messages"
        for u in contacts_list:
            full_name = (u.get_full_name() or u.username).strip()
            if u.username.lower() == recipient_param.lower() or full_name.lower() == recipient_param.lower():
                active_user = u
                break

    # Build contacts and groups with last message + unread counts, sorted with latest messages first
    contacts_data = []
    for contact in contacts_list:
        if request.user.is_authenticated:
            last_msg = (
                ChatMessage.objects.filter(
                    Q(sender=request.user, recipient=contact)
                    | Q(sender=contact, recipient=request.user)
                )
                .order_by("-created_at")
                .first()
            )
        else:
            last_msg = (
                ChatMessage.objects.filter(
                    Q(sender=contact) | Q(recipient=contact),
                    group__isnull=True,
                )
                .order_by("-created_at")
                .first()
            )
        contacts_data.append({"user": contact, "last_message": last_msg, "unread_count": 0})

    contacts_data.sort(
        key=lambda item: (
            1 if item["last_message"] else 0,
            item["last_message"].created_at.timestamp() if item["last_message"] else 0,
        ),
        reverse=True,
    )

    groups_data = []
    for grp in groups_list:
        last_msg = ChatMessage.objects.filter(group=grp).order_by("-created_at").first()
        groups_data.append({"group": grp, "last_message": last_msg, "unread_count": 0})

    groups_data.sort(
        key=lambda item: (
            1 if item["last_message"] else 0,
            item["last_message"].created_at.timestamp() if item["last_message"] else 0,
        ),
        reverse=True,
    )

    # Mark active direct thread as read when explicitly opened (or viewed)
    if request.user.is_authenticated and active_user and active_tab == "messages":
        ChatMessage.objects.filter(
            sender=active_user, recipient=request.user, is_read=False
        ).update(is_read=True)
        Notification.objects.filter(
            recipient=request.user,
            notification_type=Notification.TYPE_MESSAGE,
            link_url=f"/messages/?user={active_user.id}",
            is_read=False,
        ).update(is_read=True)

    # Mark active group thread as read when explicitly opened
    if request.user.is_authenticated and active_group and active_tab == "groups":
        ChatGroupRead.objects.update_or_create(
            group=active_group,
            user=request.user,
            defaults={"last_read_at": timezone.now()},
        )
        Notification.objects.filter(
            recipient=request.user,
            notification_type=Notification.TYPE_MESSAGE,
            link_url=f"/messages/?group={active_group.id}",
            is_read=False,
        ).update(is_read=True)

    if request.user.is_authenticated:
        for item in contacts_data:
            item["unread_count"] = ChatMessage.objects.filter(
                sender=item["user"],
                recipient=request.user,
                is_read=False,
            ).count()

        member_group_ids = set(request.user.chat_groups.values_list("id", flat=True))
        read_map = dict(
            ChatGroupRead.objects.filter(user=request.user).values_list("group_id", "last_read_at")
        )
        for item in groups_data:
            grp = item["group"]
            if grp.id not in member_group_ids:
                continue
            qs_grp = ChatMessage.objects.filter(group=grp).exclude(sender=request.user)
            last_read = read_map.get(grp.id)
            if last_read:
                qs_grp = qs_grp.filter(created_at__gt=last_read)
            item["unread_count"] = qs_grp.count()

    thread_messages = []
    if active_group:
        thread_messages = list(
            ChatMessage.objects.filter(group=active_group).select_related(
                "sender", "sender__profile", "shared_reel", "invited_group"
            )
        )
    elif active_user:
        if request.user.is_authenticated:
            thread_messages = list(
                ChatMessage.objects.filter(
                    Q(sender=request.user, recipient=active_user)
                    | Q(sender=active_user, recipient=request.user)
                ).select_related("sender", "sender__profile", "shared_reel", "invited_group")
            )
        else:
            thread_messages = list(
                ChatMessage.objects.filter(
                    Q(sender=active_user) | Q(recipient=active_user),
                    group__isnull=True,
                ).select_related("sender", "sender__profile", "shared_reel", "invited_group")
            )

    active_group_members = []
    non_member_users = []
    is_active_group_member = False
    if active_group:
        active_group_members = list(
            active_group.members.select_related("profile").order_by("first_name", "username")
        )
        non_member_users = list(
            User.objects.exclude(pk__in=active_group.members.values_list("pk", flat=True))
            .select_related("profile")
            .order_by("first_name", "username")
        )
        if request.user.is_authenticated:
            is_active_group_member = active_group.members.filter(pk=request.user.pk).exists()

    user_group_ids = set()
    if request.user.is_authenticated:
        user_group_ids = set(request.user.chat_groups.values_list("id", flat=True))

    shared_qs = SharedReel.objects.select_related(
        "reel_post", "reel_post__author", "shared_by", "shared_by__profile"
    )

    return render(
        request,
        "portal/messages.html",
        {
            "section": SECTIONS[active_tab],
            "active_tab": active_tab,
            "chat_recipient": recipient_param,
            "contacts_data": contacts_data,
            "groups_data": groups_data,
            "chats_unread_total": sum(item["unread_count"] for item in contacts_data),
            "groups_unread_total": sum(item["unread_count"] for item in groups_data),
            "active_user": active_user,
            "active_group": active_group,
            "active_group_members": active_group_members,
            "non_member_users": non_member_users,
            "is_active_group_member": is_active_group_member,
            "user_group_ids": user_group_ids,
            "thread_messages": thread_messages,
            "shared_messages": shared_qs.filter(target=SharedReel.TARGET_MESSAGES),
            "shared_groups": shared_qs.filter(target=SharedReel.TARGET_GROUPS),
        },
    )


def messages_inbox(request):
    return _render_messages_and_groups(request, default_tab="messages")


def groups(request):
    return _render_messages_and_groups(request, default_tab="groups")


@login_required
@require_POST
def send_chat_message(request):
    body = request.POST.get("body", "").strip()
    recipient_id = request.POST.get("recipient_id", "").strip()
    group_id = request.POST.get("group_id", "").strip()

    if not body:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"error": "Message cannot be empty."}, status=400)
        return redirect("messages")

    sender_name = request.user.get_full_name() or request.user.username
    msg = None
    redirect_query = ""
    if group_id.isdigit():
        grp = get_object_or_404(ChatGroup, pk=int(group_id))
        msg = ChatMessage.objects.create(sender=request.user, group=grp, body=body[:1500])
        member_ids = list(grp.members.exclude(id=request.user.id).values_list("id", flat=True))
        if member_ids:
            Notification.objects.bulk_create([
                Notification(
                    recipient_id=uid,
                    notification_type=Notification.TYPE_MESSAGE,
                    title=f"New message in {grp.name}",
                    message=f"{sender_name}: {msg.body[:160]}",
                    link_url=f"/messages/?group={grp.id}",
                )
                for uid in member_ids
            ])
        redirect_query = f"?group={grp.id}"
    elif recipient_id.isdigit():
        recipient = get_object_or_404(User, pk=int(recipient_id))
        msg = ChatMessage.objects.create(sender=request.user, recipient=recipient, body=body[:1500])
        if recipient.id != request.user.id:
            Notification.objects.create(
                recipient=recipient,
                notification_type=Notification.TYPE_MESSAGE,
                title=f"New message from {sender_name}",
                message=msg.body[:180],
                link_url=f"/messages/?user={request.user.id}",
            )
        redirect_query = f"?user={recipient.id}"
    else:
        return HttpResponseBadRequest("Missing recipient or group.")

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(
            {
                "id": msg.id,
                "sender_name": request.user.get_full_name() or request.user.username,
                "body": msg.body,
                "time": timezone.localtime(msg.created_at).strftime("%I:%M %p").lstrip("0"),
            }
        )

    return redirect(f"{redirect('messages').url}{redirect_query}")


@login_required
def create_chat_group(request):
    if request.method == "POST":
        form = ChatGroupForm(request.POST)
        if form.is_valid():
            group = form.save(commit=False)
            group.group_type = ChatGroup.GROUP_CUSTOM
            group.created_by = request.user
            group.save()
            group.members.add(request.user)
            messages.success(request, f'Group "{group.name}" has been created.')
            return redirect(f"{redirect('messages').url}?group={group.id}")
    else:
        form = ChatGroupForm()

    return render(
        request,
        "portal/create_group.html",
        {
            "form": form,
        },
    )


@login_required
@require_POST
def add_group_member(request, group_id):
    group = get_object_or_404(ChatGroup, pk=group_id)
    if group.group_type != ChatGroup.GROUP_CUSTOM:
        return HttpResponseBadRequest("Members are managed automatically for this group.")

    user_id = request.POST.get("user_id", "").strip()
    if not user_id.isdigit():
        return HttpResponseBadRequest("Select a valid user.")

    member = get_object_or_404(User, pk=int(user_id))
    group.members.add(member)
    messages.success(
        request,
        f"{member.get_full_name() or member.username} added to {group.name}.",
    )
    return redirect(f"{redirect('messages').url}?group={group.id}")


@login_required
@require_POST
def invite_to_group(request, group_id):
    group = get_object_or_404(ChatGroup, pk=group_id)
    if group.group_type != ChatGroup.GROUP_CUSTOM:
        return HttpResponseBadRequest("Invitations are only for custom groups.")

    recipient_id = request.POST.get("recipient_id", "").strip()
    note = request.POST.get("note", "").strip()[:300]
    if not recipient_id.isdigit():
        return HttpResponseBadRequest("Select a valid recipient.")

    recipient = get_object_or_404(User, pk=int(recipient_id))
    ChatMessage.objects.create(
        sender=request.user,
        recipient=recipient,
        body=note or f'Invited you to join the group "{group.name}".',
        invited_group=group,
    )
    messages.success(
        request,
        f"Group invitation sent to {recipient.get_full_name() or recipient.username}.",
    )
    return redirect(f"{redirect('messages').url}?group={group.id}")


@login_required
@require_POST
def join_group(request, group_id):
    group = get_object_or_404(ChatGroup, pk=group_id)
    group.members.add(request.user)
    messages.success(request, f'You joined "{group.name}".')
    return redirect(f"{redirect('messages').url}?group={group.id}")


def _notification_queryset_for_user(user):
    qs = Notification.objects.filter(recipient=user)
    prefs, _ = NotificationPreference.objects.get_or_create(user=user)
    disabled = []
    if not prefs.announcements_enabled:
        disabled.append(Notification.TYPE_ANNOUNCEMENT)
    if not prefs.events_enabled:
        disabled.extend([Notification.TYPE_REMINDER, Notification.TYPE_SCHEDULE_UPDATE, Notification.TYPE_NEW_EVENT, Notification.TYPE_CHECKIN])
    if not prefs.social_enabled:
        disabled.extend([Notification.TYPE_POST_LIKE, Notification.TYPE_POST_COMMENT, Notification.TYPE_POST_FOLLOW, Notification.TYPE_REEL_INTERACTION])
    if not prefs.jobs_enabled:
        disabled.extend([Notification.TYPE_JOB_APPLICATION, Notification.TYPE_APPLICATION_STATUS, Notification.TYPE_JOB_APPROVAL])
    if not prefs.fundraising_enabled:
        disabled.extend([Notification.TYPE_SPONSORSHIP, Notification.TYPE_CAMPAIGN, Notification.TYPE_VOLUNTEER])
    return qs.exclude(notification_type__in=disabled)


@login_required
def notifications(request):
    preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
    active_tab = request.GET.get("tab", "all").strip().lower()
    if active_tab not in ("all", "unread", "messages"):
        active_tab = "all"

    base_qs = _notification_queryset_for_user(request.user)
    unread_count = base_qs.filter(is_read=False).count()
    message_unread_count = base_qs.filter(is_read=False, notification_type=Notification.TYPE_MESSAGE).count()

    filtered_qs = base_qs
    if active_tab == "unread":
        filtered_qs = base_qs.filter(is_read=False)
    elif active_tab == "messages":
        filtered_qs = base_qs.filter(notification_type=Notification.TYPE_MESSAGE)

    return render(request, "portal/notifications.html", {
        "section": SECTIONS["notifications"],
        "notifications": filtered_qs,
        "active_tab": active_tab,
        "unread_count": unread_count,
        "message_unread_count": message_unread_count,
        "preferences_form": NotificationPreferenceForm(instance=preference),
    })


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, recipient=request.user)
    notification.is_read = True
    notification.save(update_fields=["is_read"])
    target = notification.link_url or reverse("notifications")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = reverse("notifications")
    return redirect(target)


@login_required
@require_POST
def mark_all_notifications_read(request):
    _notification_queryset_for_user(request.user).filter(is_read=False).update(is_read=True)
    return redirect("notifications")


@login_required
@require_POST
def delete_notification(request, notification_id):
    get_object_or_404(Notification, pk=notification_id, recipient=request.user).delete()
    return redirect("notifications")


@login_required
@require_POST
def update_notification_preferences(request):
    preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
    form = NotificationPreferenceForm(request.POST, instance=preference)
    if form.is_valid():
        form.save()
        messages.success(request, "Notification preferences updated.")
    else:
        messages.error(request, "Please check your notification preferences.")
    return redirect("notifications")


@login_required
def notification_feed(request):
    visible = _notification_queryset_for_user(request.user)
    qs = visible[:8]
    return JsonResponse({"unread_count": visible.filter(is_read=False).count(), "notifications": [
        {"id": item.id, "title": item.title, "message": item.message, "is_read": item.is_read,
         "created_at": timezone.localtime(item.created_at).isoformat(), "url": item.link_url or reverse("notifications")}
        for item in qs
    ]})


def profile(request):
    role_definitions = [
        {"key": UserProfile.ROLE_PRINCIPAL, "label": "Principal", "summary": "Institution head with oversight across directory, announcements, and administration."},
        {"key": UserProfile.ROLE_TEACHER, "label": "Teacher", "summary": "Faculty member listed in the Teachers directory with direct messaging and event access."},
        {"key": UserProfile.ROLE_ALUMNI, "label": "Alumni", "summary": "Graduate member with batch, job, workplace profile, career hub, and groups access."},
        {"key": UserProfile.ROLE_ADMINISTRATION, "label": "Administration", "summary": "Staff role managing alumni records, user roles, events, and portal operations."},
    ]

    if not request.user.is_authenticated:
        return render(
            request,
            "portal/profile.html",
            {
                "section": SECTIONS["profile"],
                "role_definitions": role_definitions,
                "form": None,
            },
        )

    user_profile = get_or_create_profile(request.user)
    if request.method == "POST":
        form = UserProfileForm(request.POST, instance=user_profile)
        if form.is_valid():
            saved_profile = form.save()
            if request.FILES.get("verification_document"):
                saved_profile.verification_status = "pending"
                saved_profile.verification_submitted_at = timezone.now()
                saved_profile.verification_rejection_reason = ""
                saved_profile.save(update_fields=["verification_status", "verification_submitted_at", "verification_rejection_reason"])
            messages.success(request, "Your profile has been updated.")
            return redirect("profile")
    else:
        form = UserProfileForm(instance=user_profile)

    return render(
        request,
        "portal/profile.html",
        {
            "section": SECTIONS["profile"],
            "role_definitions": role_definitions,
            "form": form,
        },
    )


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def administration_panel(request):
    profiles = UserProfile.objects.select_related("user").order_by("role", "user__username")
    alumni_profiles = profiles.filter(role=UserProfile.ROLE_ALUMNI)

    query = request.GET.get("q", "").strip()
    batch_filter = request.GET.get("batch", "").strip()
    year_filter = request.GET.get("year", "").strip()
    verification_filter = request.GET.get("verification", "").strip()
    if query:
        alumni_profiles = alumni_profiles.filter(
            Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(alumni_id__icontains=query)
        )
    if batch_filter:
        alumni_profiles = alumni_profiles.filter(batch__iexact=batch_filter)
    if year_filter:
        alumni_profiles = alumni_profiles.filter(batch__icontains=year_filter)
    if verification_filter:
        alumni_profiles = alumni_profiles.filter(verification_status=verification_filter)

    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="alumni-list.csv"'
        writer = csv.writer(response)
        writer.writerow(["Name", "Username", "Alumni ID", "Pass-out year", "Verification", "Active", "Registration date"])
        for profile in alumni_profiles:
            writer.writerow([
                profile.user.get_full_name() or profile.user.username,
                profile.user.username,
                profile.alumni_id or "",
                profile.batch,
                profile.verification_status,
                "Yes" if profile.user.is_active else "No",
                profile.user.date_joined.isoformat(),
            ])
        return response

    role_counts = [
        {"key": role_key, "label": role_label, "count": profiles.filter(role=role_key).count()}
        for role_key, role_label in UserProfile.ROLE_CHOICES
    ]
    pending_verifications = profiles.filter(role=UserProfile.ROLE_ALUMNI, verification_status="pending").count()
    verified_count = profiles.filter(role=UserProfile.ROLE_ALUMNI, verification_status="verified").count()
    total_alumni = profiles.filter(role=UserProfile.ROLE_ALUMNI).count()
    batch_years = sorted(set(p.batch for p in profiles.filter(role=UserProfile.ROLE_ALUMNI) if p.batch))
    upcoming_events = Event.objects.filter(event_date__gte=timezone.now().date()).order_by("event_date")[:6]
    recent_registrations = alumni_profiles.order_by("-user__date_joined")[:8]
    recent_activity = AdminActivity.objects.select_related("actor").all()[:12]
    batches = AlumniBatch.objects.all()
    invitations = AlumniInvitation.objects.all()
    announcements = SchoolAnnouncement.objects.all()
    publications = SchoolPublication.objects.all()
    teachers = profiles.filter(role=UserProfile.ROLE_TEACHER).order_by("user__first_name")
    verification_profiles = alumni_profiles.filter(
        Q(verification_status="pending") | Q(verification_status="rejected")
    ).order_by("-verification_submitted_at")
    phase9_jobs = JobPost.objects.filter(moderation_status=JobPost.STATUS_PENDING)
    principals = UserProfile.objects.filter(role=UserProfile.ROLE_PRINCIPAL).select_related("user").order_by(
        "-is_current_principal", "-tenure_start_year", "user__first_name"
    )
    broadcast_form = AdminBroadcastForm()
    broadcasts = AdminBroadcast.objects.select_related("sender").all()[:10]

    return render(
        request,
        "portal/administration.html",
        {
            "role_counts": role_counts,
            "profiles": alumni_profiles,
            "alumni_profiles": alumni_profiles,
            "alumni_count": total_alumni,
            "verified_count": verified_count,
            "pending_verifications": pending_verifications,
            "batch_years": batch_years,
            "upcoming_events": upcoming_events,
            "recent_registrations": recent_registrations,
            "recent_activity": recent_activity,
            "batches": batches,
            "invitations": invitations,
            "announcements": announcements,
            "publications": publications,
            "teachers": teachers,
            "principals": principals,
            "verification_profiles": verification_profiles,
            "phase9_jobs": phase9_jobs,
            "broadcast_form": broadcast_form,
            "broadcasts": broadcasts,
            "search_query": query,
        },
    )


@role_required(UserProfile.ROLE_ADMINISTRATION)
def create_principal(request):
    next_target = request.GET.get("next", "").strip() or request.POST.get("next", "").strip()
    if request.method == "POST":
        form = PrincipalCreateForm(request.POST, request.FILES)
        if form.is_valid():
            principal_user = form.save()
            display_name = principal_user.get_full_name() or principal_user.username
            _log_admin_action(
                request,
                "Principal account created",
                f"Created principal account {principal_user.username} for {display_name}.",
            )
            messages.success(
                request,
                f"Principal account created for {display_name} — User ID: {principal_user.username} | One-Time Password: {form.generated_password}",
            )
            if next_target == "directory":
                return redirect(f"{redirect('directory').url}?role=principals")
            return redirect("administration")
    else:
        form = PrincipalCreateForm()

    return render(
        request,
        "portal/create_principal.html",
        {
            "form": form,
            "next_target": next_target,
        },
    )


@role_required(UserProfile.ROLE_ADMINISTRATION, UserProfile.ROLE_PRINCIPAL)
def create_teacher(request):
    next_target = request.GET.get("next", "").strip() or request.POST.get("next", "").strip()
    if request.method == "POST":
        form = TeacherCreateForm(request.POST, request.FILES)
        if form.is_valid():
            teacher_user = form.save()
            display_name = teacher_user.get_full_name() or teacher_user.username
            messages.success(
                request,
                f"Teacher account created for {display_name} — User ID: {teacher_user.username} | One-Time Password: {form.generated_password}",
            )
            if next_target == "directory":
                return redirect(f"{redirect('directory').url}?role=teachers")
            return redirect("administration")
    else:
        form = TeacherCreateForm()

    return render(
        request,
        "portal/create_teacher.html",
        {
            "form": form,
            "bulk_form": BulkAccountUploadForm(),
            "next_target": next_target,
        },
    )


@role_required(UserProfile.ROLE_TEACHER, UserProfile.ROLE_ADMINISTRATION)
def create_alumni(request):
    if request.method == "POST":
        form = AlumniCreateForm(request.POST, request.FILES)
        if form.is_valid():
            alumni_user = form.save()
            display_name = alumni_user.get_full_name() or alumni_user.username
            messages.success(
                request,
                f"Alumni account created for {display_name} — User ID: {alumni_user.username} | One-Time Password: {form.generated_password}",
            )
            return redirect(f"{redirect('directory').url}?role=alumni")
    else:
        form = AlumniCreateForm()

    return render(
        request,
        "portal/create_alumni.html",
        {
            "form": form,
            "bulk_form": BulkAccountUploadForm(),
        },
    )


def _normalize_excel_header(value):
    return str(value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _cell_str(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _parse_and_bulk_create_accounts(uploaded_file, target_role):
    """Create Teacher or Alumni accounts from an uploaded .xlsx workbook."""
    wb = openpyxl.load_workbook(uploaded_file, read_only=True, data_only=True)
    try:
        sheet = wb.active
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        wb.close()

    if not rows:
        return [], ["The uploaded Excel file is empty."]

    raw_headers = [_normalize_excel_header(h) for h in rows[0]]
    alias_map = {
        "name": "full_name",
        "fullname": "full_name",
        "student_name": "full_name",
        "teacher_name": "full_name",
        "firstname": "first_name",
        "lastname": "last_name",
        "email_address": "email",
        "phone_number": "phone",
        "mobile": "phone",
        "passing_out_year": "batch",
        "pass_out_year": "batch",
        "batch_year": "batch",
        "subject": "department",
        "dept": "department",
    }
    headers = [alias_map.get(h, h) for h in raw_headers]
    header_set = set(headers)

    missing_cols = []
    if "full_name" not in header_set and "first_name" not in header_set:
        missing_cols.append("full_name")
    for col in ("phone", "email"):
        if col not in header_set:
            missing_cols.append(col)
    if target_role == UserProfile.ROLE_ALUMNI and "batch" not in header_set:
        missing_cols.append("batch")
    missing_cols.sort()
    if missing_cols:
        return [], [f"Missing required column(s): {', '.join(missing_cols)}."]

    created_accounts = []
    errors = []
    seen_lower = {u.lower() for u in User.objects.values_list("username", flat=True)}

    for row_idx, raw_row in enumerate(rows[1:], start=2):
        if not any(v is not None and str(v).strip() != "" for v in raw_row):
            continue

        row_data = {
            headers[idx]: _cell_str(raw_row[idx])
            for idx in range(min(len(headers), len(raw_row)))
            if headers[idx]
        }

        full_name = row_data.get("full_name", "")
        if full_name:
            first_name, last_name = split_full_name(full_name)
        else:
            first_name = row_data.get("first_name", "")
            last_name = row_data.get("last_name", "")

        email = row_data.get("email", "")
        phone = row_data.get("phone", "")
        batch = row_data.get("batch", "")
        department = row_data.get("department", "")
        designation = row_data.get("designation", "")

        missing_vals = []
        if not first_name:
            missing_vals.append("full_name")
        if not phone:
            missing_vals.append("phone")
        if not email:
            missing_vals.append("email")
        if target_role == UserProfile.ROLE_ALUMNI and not batch:
            missing_vals.append("batch")
        if missing_vals:
            errors.append(f"Row {row_idx}: missing {', '.join(sorted(missing_vals))}.")
            continue

        if target_role == UserProfile.ROLE_TEACHER:
            username = generate_serial_username("pres@tch", existing_usernames=seen_lower)
        else:
            batch_digits = "".join(ch for ch in batch if ch.isdigit())[:4] or "0000"
            username = generate_serial_username(f"pres{batch_digits}@", existing_usernames=seen_lower)

        otp = generate_one_time_password(8)

        with transaction.atomic():
            user = User(
                username=username,
                first_name=first_name,
                last_name=last_name,
                email=email,
            )
            user.set_password(otp)
            user.save()

            profile = get_or_create_profile(user)
            profile.role = target_role
            profile.phone = phone
            profile.must_change_password = True
            if target_role == UserProfile.ROLE_TEACHER:
                profile.department = department
                profile.designation = designation
            elif target_role == UserProfile.ROLE_ALUMNI:
                profile.batch = batch
            profile.save()

        seen_lower.add(username.lower())
        created_accounts.append(
            {
                "name": user.get_full_name() or username,
                "username": username,
                "password": otp,
                "email": email,
            }
        )

    return created_accounts, errors


def _build_sample_excel_response(filename, headers, sample_rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Accounts"
    ws.append(headers)
    for row in sample_rows:
        ws.append(row)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    response = HttpResponse(
        buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@role_required(UserProfile.ROLE_ADMINISTRATION, UserProfile.ROLE_PRINCIPAL)
@require_POST
def bulk_create_teachers(request):
    next_target = request.POST.get("next", "").strip()
    bulk_form = BulkAccountUploadForm(request.POST, request.FILES)
    created_accounts = []
    if bulk_form.is_valid():
        try:
            created_accounts, row_errors = _parse_and_bulk_create_accounts(
                bulk_form.cleaned_data["excel_file"],
                UserProfile.ROLE_TEACHER,
            )
        except Exception:
            created_accounts, row_errors = [], ["Unable to read the Excel workbook. Ensure it is a valid .xlsx file."]

        if created_accounts:
            creds_preview = ", ".join(
                f"{acc['username']} / {acc['password']}" for acc in created_accounts[:5]
            )
            extra = f" (+{len(created_accounts) - 5} more)" if len(created_accounts) > 5 else ""
            messages.success(
                request,
                f"Created {len(created_accounts)} teacher account(s) — {creds_preview}{extra}",
            )
        if row_errors:
            preview = " ".join(row_errors[:5])
            extra = f" (+{len(row_errors) - 5} more)" if len(row_errors) > 5 else ""
            messages.warning(request, f"Some rows were skipped: {preview}{extra}")
    else:
        for err in bulk_form.errors.get("excel_file", []):
            messages.error(request, err)

    return render(
        request,
        "portal/create_teacher.html",
        {
            "form": TeacherCreateForm(),
            "bulk_form": bulk_form,
            "next_target": next_target,
            "active_mode": "bulk",
            "created_accounts": created_accounts,
        },
    )


@role_required(UserProfile.ROLE_TEACHER, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def bulk_create_alumni(request):
    bulk_form = BulkAccountUploadForm(request.POST, request.FILES)
    created_accounts = []
    if bulk_form.is_valid():
        try:
            created_accounts, row_errors = _parse_and_bulk_create_accounts(
                bulk_form.cleaned_data["excel_file"],
                UserProfile.ROLE_ALUMNI,
            )
        except Exception:
            created_accounts, row_errors = [], ["Unable to read the Excel workbook. Ensure it is a valid .xlsx file."]

        if created_accounts:
            creds_preview = ", ".join(
                f"{acc['username']} / {acc['password']}" for acc in created_accounts[:5]
            )
            extra = f" (+{len(created_accounts) - 5} more)" if len(created_accounts) > 5 else ""
            messages.success(
                request,
                f"Created {len(created_accounts)} alumni account(s) — {creds_preview}{extra}",
            )
        if row_errors:
            preview = " ".join(row_errors[:5])
            extra = f" (+{len(row_errors) - 5} more)" if len(row_errors) > 5 else ""
            messages.warning(request, f"Some rows were skipped: {preview}{extra}")
    else:
        for err in bulk_form.errors.get("excel_file", []):
            messages.error(request, err)

    return render(
        request,
        "portal/create_alumni.html",
        {
            "form": AlumniCreateForm(),
            "bulk_form": bulk_form,
            "active_mode": "bulk",
            "created_accounts": created_accounts,
        },
    )


@role_required(UserProfile.ROLE_ADMINISTRATION, UserProfile.ROLE_PRINCIPAL)
def download_teacher_sample_excel(request):
    return _build_sample_excel_response(
        "teacher_bulk_upload_sample.xlsx",
        ["full_name", "phone", "email", "department", "designation"],
        [
            ["Dr. Ananya Rao", "+91 98765 10001", "ananya@prestigepublic.edu", "Mathematics", "Senior Lecturer"],
            ["Prof. Rahul Verma", "+91 98765 10002", "rahul@prestigepublic.edu", "Computer Science", "HOD"],
        ],
    )


@role_required(UserProfile.ROLE_TEACHER, UserProfile.ROLE_ADMINISTRATION)
def download_alumni_sample_excel(request):
    return _build_sample_excel_response(
        "alumni_bulk_upload_sample.xlsx",
        ["full_name", "batch", "phone", "email"],
        [
            ["Riya Menon", "2019", "+91 98765 20001", "riya@example.com"],
            ["Arjun Nair", "2018", "+91 98765 20002", "arjun@example.com"],
        ],
    )


@login_required
def change_password(request):
    profile = get_or_create_profile(request.user)
    if request.method == "POST":
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            if profile.must_change_password:
                profile.must_change_password = False
                profile.save(update_fields=["must_change_password"])
            messages.success(request, "Your password has been updated.")
            return redirect("home")
    else:
        form = PasswordChangeForm(request.user)

    return render(
        request,
        "portal/change_password.html",
        {
            "form": form,
            "must_change_password": profile.must_change_password,
        },
    )


def _log_admin_action(request, action, description):
    AdminActivity.objects.create(actor=request.user, action=action, description=description)


@role_required(UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_reset_otp(request, profile_id):
    profile = get_object_or_404(UserProfile.objects.select_related("user"), pk=profile_id)
    target_user = profile.user
    otp = generate_one_time_password(8)
    target_user.set_password(otp)
    target_user.save(update_fields=["password"])
    if not profile.must_change_password:
        profile.must_change_password = True
        profile.save(update_fields=["must_change_password"])
    display_name = target_user.get_full_name() or target_user.username
    _log_admin_action(
        request,
        "One-time password reset",
        f"Reset OTP for {target_user.username} ({profile.get_role_display()}).",
    )
    messages.success(
        request,
        f"New One-Time Password for {display_name} ({target_user.username}): {otp}",
    )
    return redirect("administration")


def _generate_alumni_id(pass_out_year):
    year_match = __import__("re").search(r"(19|20)\d{2}", pass_out_year or "")
    year = year_match.group(0) if year_match else timezone.now().strftime("%Y")
    prefix = f"pres{year}@"
    with transaction.atomic():
        existing = list(
            UserProfile.objects.select_for_update()
            .exclude(alumni_id__isnull=True)
            .filter(alumni_id__startswith=prefix)
            .values_list("alumni_id", flat=True)
        )
        used = set(existing)
        sequence = 1
        while f"{prefix}{sequence:03d}" in used:
            sequence += 1
        return f"{prefix}{sequence:03d}"


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_assign_id(request, profile_id):
    profile = get_object_or_404(UserProfile, pk=profile_id)
    supplied = request.POST.get("alumni_id", "").strip().upper()
    if supplied:
        if UserProfile.objects.exclude(pk=profile.pk).filter(alumni_id__iexact=supplied).exists():
            messages.error(request, "That alumni ID is already assigned.")
            return redirect("administration")
        profile.alumni_id = supplied
    else:
        profile.alumni_id = _generate_alumni_id(profile.batch)
    profile.save(update_fields=["alumni_id"])
    _log_admin_action(request, "ID assignment", f"Assigned {profile.alumni_id} to {profile.user.get_full_name() or profile.user.username}.")
    messages.success(request, f"Alumni ID assigned: {profile.alumni_id}")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_toggle_account(request, profile_id):
    profile = get_object_or_404(UserProfile, pk=profile_id)
    profile.user.is_active = not profile.user.is_active
    profile.user.save(update_fields=["is_active"])
    profile.is_active_profile = profile.user.is_active
    profile.save(update_fields=["is_active_profile"])
    action = "Account reactivated" if profile.user.is_active else "Account suspended"
    _log_admin_action(request, action, f"{action}: {profile.user.get_full_name() or profile.user.username}.")
    messages.success(request, f"{action} successfully.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def administration_edit_alumni(request, profile_id):
    profile = get_object_or_404(UserProfile, pk=profile_id)
    if request.method == "POST":
        form = AdminAlumniProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            _log_admin_action(request, "Alumni profile edit", f"Updated profile for {profile.user.get_full_name() or profile.user.username}.")
            messages.success(request, "Alumni profile updated.")
            return redirect("administration")
    else:
        form = AdminAlumniProfileForm(instance=profile)
    return render(request, "portal/admin_edit_alumni.html", {"profile": profile, "form": form})


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_verify(request, profile_id):
    profile = get_object_or_404(UserProfile, pk=profile_id)
    decision = request.POST.get("decision", "").strip()
    if decision not in ("verified", "rejected"):
        return HttpResponseBadRequest("Invalid verification decision.")
    reason = request.POST.get("reason", "").strip()[:500]
    if decision == "rejected" and not reason:
        messages.error(request, "A rejection reason is required.")
        return redirect("administration")
    profile.verification_status = decision
    profile.verification_rejection_reason = reason if decision == "rejected" else ""
    profile.save(update_fields=["verification_status", "verification_rejection_reason"])
    VerificationHistory.objects.create(
        profile=profile,
        status=decision,
        reason=reason,
        acted_by=request.user,
    )
    Notification.objects.create(
        recipient=profile.user,
        notification_type=Notification.TYPE_ADMIN_MESSAGE,
        title="Account verification updated",
        message=f"Your alumni verification request was {decision}.",
        link_url=reverse("profile"),
    )
    _log_admin_action(request, "Alumni verification", f"{decision.title()} {profile.user.get_full_name() or profile.user.username}.")
    messages.success(request, f"Verification request {decision}.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def administration_verification_document(request, profile_id):
    profile = get_object_or_404(UserProfile, pk=profile_id)
    if not profile.verification_document:
        raise Http404("No verification document has been uploaded.")
    with profile.verification_document.open("rb") as handle:
        response = HttpResponse(handle.read(), content_type="application/octet-stream")
        response["Content-Disposition"] = f'inline; filename="{profile.verification_document.name.rsplit("/", 1)[-1]}"'
        return response


@role_required(UserProfile.ROLE_ADMINISTRATION)
def administration_edit_principal(request, profile_id):
    profile = get_object_or_404(UserProfile.objects.select_related("user"), pk=profile_id, role=UserProfile.ROLE_PRINCIPAL)
    if request.method == "POST":
        form = PrincipalProfileEditForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            _log_admin_action(
                request,
                "Principal profile updated",
                f"Updated principal {profile.user.get_full_name() or profile.user.username}.",
            )
            messages.success(request, "Principal profile updated.")
            return redirect("administration")
    else:
        form = PrincipalProfileEditForm(instance=profile)
    return render(request, "portal/admin_edit_principal.html", {"profile": profile, "form": form})


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def administration_edit_teacher(request, profile_id):
    profile = get_object_or_404(UserProfile, pk=profile_id, role=UserProfile.ROLE_TEACHER)
    if request.method == "POST":
        form = TeacherProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            teacher_profile = form.save()
            teacher_profile.user.is_active = form.cleaned_data.get("active", teacher_profile.is_active_profile)
            teacher_profile.user.save(update_fields=["is_active"])
            _log_admin_action(request, "Teacher profile change", f"Updated teacher {profile.user.get_full_name() or profile.user.username}.")
            messages.success(request, "Teacher profile updated.")
            return redirect("administration")
    else:
        form = TeacherProfileForm(instance=profile)
    return render(request, "portal/admin_edit_teacher.html", {"profile": profile, "form": form})


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_create_batch(request):
    form = AlumniBatchForm(request.POST)
    if form.is_valid():
        batch = form.save()
        for profile in UserProfile.objects.filter(role=UserProfile.ROLE_ALUMNI, batch__icontains=batch.pass_out_year):
            sync_alumni_group_memberships(profile)
        _log_admin_action(request, "Batch created", f"Created batch {batch.name}.")
        messages.success(request, "Batch created.")
    else:
        messages.error(request, "Please check the batch details.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_create_invitation(request):
    form = AlumniInvitationForm(request.POST)
    if form.is_valid():
        invitation = form.save(commit=False)
        while True:
            code = secrets.token_urlsafe(10).upper().replace("_", "").replace("-", "")
            if not AlumniInvitation.objects.filter(code=code).exists():
                invitation.code = code[:12]
                break
        invitation.created_by = request.user
        invitation.save()
        _log_admin_action(request, "Invitation created", f"Created demo invitation for {invitation.full_name}.")
        messages.success(request, f"Invitation generated: {invitation.code}. No email or SMS was sent.")
    else:
        messages.error(request, "Please check the invitation details.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_revoke_invitation(request, invitation_id):
    invitation = get_object_or_404(AlumniInvitation, pk=invitation_id)
    if invitation.status == AlumniInvitation.STATUS_ACCEPTED:
        messages.error(request, "Accepted invitations cannot be revoked.")
    else:
        invitation.status = AlumniInvitation.STATUS_REVOKED
        invitation.save(update_fields=["status", "updated_at"])
        _log_admin_action(request, "Invitation revoked", f"Revoked demo invitation for {invitation.full_name}.")
        messages.success(request, "Invitation revoked.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_create_announcement(request):
    form = SchoolAnnouncementForm(request.POST, request.FILES)
    if form.is_valid():
        announcement = form.save(commit=False)
        announcement.author = request.user
        announcement.save()
        recipients = User.objects.filter(profile__role=UserProfile.ROLE_ALUMNI, is_active=True)
        Notification.objects.bulk_create([
            Notification(recipient=user, notification_type=Notification.TYPE_ANNOUNCEMENT,
                         title=f"New school announcement: {announcement.title}",
                         message=announcement.description[:260], link_url=reverse("home"))
            for user in recipients
        ])
        _log_admin_action(request, "Announcement published", f"Published announcement {announcement.title}.")
        messages.success(request, "School announcement published.")
    else:
        messages.error(request, "Please check the announcement fields.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_send_broadcast(request):
    form = AdminBroadcastForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please check the broadcast fields.")
        return redirect("administration")
    data = form.cleaned_data
    alumni = User.objects.filter(profile__role=UserProfile.ROLE_ALUMNI, is_active=True)
    if data["scope"] == "batch":
        alumni = alumni.filter(profile__batch__iexact=data["batch"].strip())
    elif data["scope"] == "selected":
        ids = [value.strip() for value in data["recipient_ids"].split(",") if value.strip().isdigit()]
        alumni = alumni.filter(id__in=ids)
    recipients = list(alumni)
    AdminBroadcast.objects.create(sender=request.user, subject=data["subject"], message=data["message"], scope=data["scope"], batch=data["batch"], recipient_count=len(recipients))
    Notification.objects.bulk_create([
        Notification(recipient=user, notification_type=Notification.TYPE_ADMIN_MESSAGE,
                     title=data["subject"], message=data["message"], link_url=reverse("notifications"))
        for user in recipients
    ])
    for user in recipients:
        send_notification_email(user, data["subject"], data["message"])
    messages.success(request, f"Administrative message sent to {len(recipients)} alumni.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_create_publication(request):
    form = SchoolPublicationForm(request.POST, request.FILES)
    if form.is_valid():
        publication = form.save(commit=False)
        publication.author = request.user
        publication.save()
        _log_admin_action(request, "Publication uploaded", f"Uploaded {publication.publication_type} {publication.title}.")
        messages.success(request, "School publication uploaded.")
    else:
        messages.error(request, "Please check the publication file and fields.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def administration_edit_announcement(request, announcement_id):
    announcement = get_object_or_404(SchoolAnnouncement, pk=announcement_id)
    if request.method == "POST":
        form = SchoolAnnouncementForm(request.POST, request.FILES, instance=announcement)
        if form.is_valid():
            form.save()
            _log_admin_action(request, "Announcement edited", f"Edited announcement {announcement.title}.")
            messages.success(request, "Announcement updated.")
            return redirect("administration")
    else:
        form = SchoolAnnouncementForm(instance=announcement)
    return render(
        request,
        "portal/admin_edit_announcement.html",
        {"announcement": announcement, "form": form},
    )


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def administration_edit_publication(request, publication_id):
    publication = get_object_or_404(SchoolPublication, pk=publication_id)
    if request.method == "POST":
        form = SchoolPublicationForm(request.POST, request.FILES, instance=publication)
        if form.is_valid():
            updated = form.save(commit=False)
            updated.author = publication.author or request.user
            updated.save()
            _log_admin_action(
                request,
                "Publication edited",
                f"Edited {updated.publication_type} {updated.title}.",
            )
            messages.success(request, "School publication updated.")
            return redirect("administration")
    else:
        form = SchoolPublicationForm(instance=publication)
    return render(
        request,
        "portal/admin_edit_publication.html",
        {"publication": publication, "form": form},
    )


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_delete_announcement(request, announcement_id):
    announcement = get_object_or_404(SchoolAnnouncement, pk=announcement_id)
    title = announcement.title
    announcement.delete()
    _log_admin_action(request, "Announcement deleted", f"Deleted announcement {title}.")
    messages.success(request, "Announcement deleted.")
    return redirect("administration")


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
@require_POST
def administration_moderate_job(request, job_id):
    job = get_object_or_404(JobPost, pk=job_id)
    decision = request.POST.get("decision")
    if decision not in (JobPost.STATUS_APPROVED, JobPost.STATUS_REJECTED):
        return HttpResponseBadRequest("Invalid job moderation decision.")
    job.moderation_status = decision
    job.save(update_fields=["moderation_status"])
    Notification.objects.create(
        recipient=job.posted_by,
        notification_type=Notification.TYPE_JOB_APPROVAL,
        title="Job listing moderation update",
        message=f'Your job listing "{job.title}" was {decision}.',
        link_url="/career-hub/",
        dedupe_key=f"job-moderation:{job.id}:{decision}",
    )
    _log_admin_action(request, "Job listing moderated", f"{decision.title()} job listing {job.title}.")
    return redirect("administration")


def portal_logout(request):
    """Log out from either navigation links or standard POST logout forms."""
    logout(request)
    return redirect("login")


def account_settings(request):
    preferences_form = None
    user_profile = None
    if request.user.is_authenticated:
        preference, _ = NotificationPreference.objects.get_or_create(user=request.user)
        preferences_form = NotificationPreferenceForm(instance=preference)
        user_profile = get_or_create_profile(request.user)

    return render(
        request,
        "portal/settings.html",
        {
            "section": SECTIONS["settings"],
            "preferences_form": preferences_form,
            "user_profile": user_profile,
        },
    )
