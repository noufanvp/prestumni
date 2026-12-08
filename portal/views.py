from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import ChatGroupForm, JobPostForm, MemoryForm, ReelPostForm, ReunionEventForm, SchoolEventForm, TeacherCreateForm, UserProfileForm
from .models import ChatGroup, ChatMessage, Event, JobPost, Memory, ReelComment, ReelLike, ReelPost, SharedReel, UserProfile, get_or_create_profile

User = get_user_model()

DEMO_ROLE_ACCOUNTS = {
    UserProfile.ROLE_PRINCIPAL: {
        "username": "demo_principal",
        "first_name": "Dr. Arvind",
        "last_name": "Deshmukh",
        "phone": "+91 98100 10001",
    },
    UserProfile.ROLE_TEACHER: {
        "username": "demo_teacher",
        "first_name": "Prof. Sunita",
        "last_name": "Kulkarni",
        "phone": "+91 98100 10002",
    },
    UserProfile.ROLE_ALUMNI: {
        "username": "demo_alumni",
        "first_name": "Rohan",
        "last_name": "Mehta",
        "phone": "+91 98100 10003",
        "batch": "2019",
        "job": "Product Engineer",
        "work_place": "Infosys, Bengaluru",
    },
    UserProfile.ROLE_ADMINISTRATION: {
        "username": "demo_administration",
        "first_name": "Meenakshi",
        "last_name": "Rao",
        "phone": "+91 98100 10004",
    },
}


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


def _render_section(request, section_key, extra_context=None):
    """Render a portal page from the SECTIONS configuration."""
    section = SECTIONS[section_key]
    context = {
        "section_key": section_key,
        "section": section,
    }
    if extra_context:
        context.update(extra_context)
    return render(request, "portal/section.html", context)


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
    latest_event = (
        Event.objects.filter(poster__isnull=False).exclude(poster="").order_by("-created_at").first()
        or Event.objects.order_by("-created_at").first()
    )
    return render(
        request,
        "portal/home.html",
        {
            "section": SECTIONS["home"],
            "latest_jobs": JobPost.objects.order_by("-created_at")[:5],
            "latest_event": latest_event,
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
        "photo": "",
    }


def directory(request):
    query = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "all").strip().lower()
    if role_filter not in {"all", "teachers", "alumni"}:
        role_filter = "all"

    db_teachers = [
        _profile_to_directory_entry(p)
        for p in UserProfile.objects.select_related("user").filter(role=UserProfile.ROLE_TEACHER)
    ]
    db_alumni = [
        _profile_to_directory_entry(p)
        for p in UserProfile.objects.select_related("user").filter(role=UserProfile.ROLE_ALUMNI)
    ]

    all_teachers = TEACHERS + db_teachers
    all_alumni = ALUMNI + db_alumni

    teachers = [t for t in all_teachers if _matches_query(t, query)] if role_filter in {"all", "teachers"} else []
    alumni = [a for a in all_alumni if _matches_query(a, query)] if role_filter in {"all", "alumni"} else []

    return render(
        request,
        "portal/directory.html",
        {
            "section": SECTIONS["directory"],
            "search_query": query,
            "role_filter": role_filter,
            "teachers": teachers,
            "alumni": alumni,
        },
    )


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
    if active_tab not in ("all", "school", "reunion"):
        active_tab = "all"

    qs = Event.objects.select_related("created_by", "created_by__profile")
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(location__icontains=query)
            | Q(batch__icontains=query)
        )

    today = timezone.localdate()
    school_events = qs.filter(
        category=Event.CATEGORY_SCHOOL,
        event_date__gte=today,
    ).order_by("event_date", "event_time", "-created_at")
    reunion_events = qs.filter(
        category=Event.CATEGORY_REUNION,
        event_date__gte=today,
    ).order_by("event_date", "event_time", "-created_at")

    past_qs = qs.filter(event_date__lt=today)
    if active_tab == "school":
        past_qs = past_qs.filter(category=Event.CATEGORY_SCHOOL)
    elif active_tab == "reunion":
        past_qs = past_qs.filter(category=Event.CATEGORY_REUNION)
    past_events = past_qs.order_by("-event_date", "-event_time", "-created_at")

    return render(
        request,
        "portal/events.html",
        {
            "section": SECTIONS["events"],
            "active_tab": active_tab,
            "school_events": school_events,
            "reunion_events": reunion_events,
            "past_events": past_events,
            "can_add_school_events": _can_manage_events(request.user),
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
            return redirect("events")
    else:
        form = SchoolEventForm()

    return render(
        request,
        "portal/upload_event.html",
        {
            "form": form,
            "event_kind": "school",
            "page_heading": "Add School Event",
            "intro_text": "Publish an official upcoming school event. Only Principal and Administration accounts can add School Events.",
            "submit_label": "Add School Event",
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


@require_POST
@role_required(UserProfile.ROLE_ADMINISTRATION)
def delete_event(request, event_id):
    event = get_object_or_404(Event, pk=event_id)
    title = event.title
    event.delete()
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
    if active_tab not in (ReelPost.TYPE_REEL, ReelPost.TYPE_POST):
        active_tab = ReelPost.TYPE_REEL

    items = (
        ReelPost.objects.select_related("author", "author__profile")
        .prefetch_related("likes", "comments__author__profile", "shares")
        .filter(post_type=active_tab)
    )

    liked_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(
            ReelLike.objects.filter(user=request.user).values_list("reel_post_id", flat=True)
        )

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
    if request.user.is_authenticated:
        message_recipients = (
            User.objects.exclude(pk=request.user.pk)
            .order_by("first_name", "username")[:25]
        )

    return render(
        request,
        "portal/reels.html",
        {
            "active_tab": active_tab,
            "items": items,
            "liked_ids": liked_ids,
            "can_add_reel_post": can_add_reel_post,
            "can_admin_delete": can_admin_delete,
            "message_recipients": message_recipients,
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
        form = ReelPostForm()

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


def career_hub(request):
    query = request.GET.get("q", "").strip()
    qs = JobPost.objects.select_related("posted_by", "posted_by__profile").all()
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(company__icontains=query)
            | Q(location__icontains=query)
            | Q(caption__icontains=query)
            | Q(posted_by__first_name__icontains=query)
            | Q(posted_by__last_name__icontains=query)
        )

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

    return render(
        request,
        "portal/career_hub.html",
        {
            "section": SECTIONS["career_hub"],
            "jobs": qs,
            "can_add_job": can_add_job,
            "can_admin_delete": can_admin_delete,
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

    if not active_user and not active_group:
        if active_tab == "groups" and groups_list:
            active_group = groups_list[0]
        elif contacts_list:
            active_user = contacts_list[0]
        elif groups_list:
            active_group = groups_list[0]

    # Attach last message preview for left sidebar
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
        contacts_data.append({"user": contact, "last_message": last_msg})

    groups_data = []
    for grp in groups_list:
        last_msg = ChatMessage.objects.filter(group=grp).order_by("-created_at").first()
        groups_data.append({"group": grp, "last_message": last_msg})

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

    msg = None
    redirect_query = ""
    if group_id.isdigit():
        grp = get_object_or_404(ChatGroup, pk=int(group_id))
        msg = ChatMessage.objects.create(sender=request.user, group=grp, body=body[:1500])
        redirect_query = f"?group={grp.id}"
    elif recipient_id.isdigit():
        recipient = get_object_or_404(User, pk=int(recipient_id))
        msg = ChatMessage.objects.create(sender=request.user, recipient=recipient, body=body[:1500])
        redirect_query = f"?user={recipient.id}"
    else:
        return HttpResponseBadRequest("Missing recipient or group.")

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(
            {
                "id": msg.id,
                "sender_name": request.user.get_full_name() or request.user.username,
                "body": msg.body,
                "time": timezone.localtime(msg.created_at).strftime("%-I:%M %p"),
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


def mentorship(request):
    return _render_section(request, "mentorship")


def donations(request):
    return _render_section(request, "donations")


def newsletters(request):
    return _render_section(request, "newsletters")


def help_support(request):
    return _render_section(request, "help")


def notifications(request):
    return _render_section(request, "notifications")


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
            form.save()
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
    role_counts = [
        {
            "key": role_key,
            "label": role_label,
            "count": profiles.filter(role=role_key).count(),
        }
        for role_key, role_label in UserProfile.ROLE_CHOICES
    ]
    return render(
        request,
        "portal/administration.html",
        {
            "role_counts": role_counts,
            "profiles": profiles,
        },
    )


@role_required(UserProfile.ROLE_PRINCIPAL, UserProfile.ROLE_ADMINISTRATION)
def create_teacher(request):
    if request.method == "POST":
        form = TeacherCreateForm(request.POST)
        if form.is_valid():
            teacher_user = form.save()
            display_name = teacher_user.get_full_name() or teacher_user.username
            messages.success(request, f"Teacher account created for {display_name}.")
            return redirect("administration")
    else:
        form = TeacherCreateForm()

    return render(
        request,
        "portal/create_teacher.html",
        {
            "form": form,
        },
    )


@require_POST
def switch_role(request):
    """Switch the active session to a demo account for a role (DEBUG testing only)."""
    if not settings.DEBUG:
        return HttpResponseForbidden("Role switching is only available in debug mode.")

    target_role = request.POST.get("role", "").strip().lower()
    next_url = request.POST.get("next", "")
    if not next_url or not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = "/"

    if target_role == "guest":
        logout(request)
        messages.info(request, "Switched to Guest view.")
        return redirect(next_url)

    account_spec = DEMO_ROLE_ACCOUNTS.get(target_role)
    if not account_spec:
        return HttpResponseBadRequest("Invalid role selected.")

    user, created = User.objects.get_or_create(
        username=account_spec["username"],
        defaults={
            "first_name": account_spec["first_name"],
            "last_name": account_spec["last_name"],
        },
    )
    if created:
        user.set_unusable_password()
        user.save()

    profile = get_or_create_profile(user)
    profile.role = target_role
    profile.phone = profile.phone or account_spec.get("phone", "")
    profile.batch = profile.batch or account_spec.get("batch", "")
    profile.job = profile.job or account_spec.get("job", "")
    profile.work_place = profile.work_place or account_spec.get("work_place", "")
    profile.save()

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    messages.info(request, f"Switched account to {profile.get_role_display()} ({user.get_full_name() or user.username}).")
    return redirect(next_url)


def account_settings(request):
    return _render_section(request, "settings")
