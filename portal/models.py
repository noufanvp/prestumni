import re
import secrets

from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


DEFAULT_PRINCIPAL_PASSWORD = "Principal@2026"
DEFAULT_TEACHER_PASSWORD = "Teacher@2026"
DEFAULT_ALUMNI_PASSWORD = "Alumni@2026"
DEFAULT_ACCOUNT_PASSWORD = DEFAULT_ALUMNI_PASSWORD


def default_password_for_role(role):
    """Return the role-specific default password for newly provisioned accounts."""
    return {
        "principal": DEFAULT_PRINCIPAL_PASSWORD,
        "teacher": DEFAULT_TEACHER_PASSWORD,
        "alumni": DEFAULT_ALUMNI_PASSWORD,
    }.get(role, DEFAULT_ACCOUNT_PASSWORD)


OTP_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"


def generate_one_time_password(length=8):
    """Generate an unambiguous 8-character one-time password."""
    return "".join(secrets.choice(OTP_ALPHABET) for _ in range(length))


def generate_serial_username(prefix, existing_usernames=None):
    """Generate the next unique serial username such as pres@prn001, pres@tch001, or pres2019@001."""
    from django.contrib.auth import get_user_model

    UserModel = get_user_model()
    taken = set(
        u.lower()
        for u in UserModel.objects.filter(username__istartswith=prefix).values_list("username", flat=True)
    )
    if existing_usernames:
        taken.update(u.lower() for u in existing_usernames)
    seq = 1
    while True:
        candidate = f"{prefix}{seq:03d}"
        if candidate.lower() not in taken:
            return candidate
        seq += 1


def split_full_name(full_name):
    """Split a full name into (first_name, last_name)."""
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


class UserProfile(models.Model):
    ROLE_PRINCIPAL = "principal"
    ROLE_TEACHER = "teacher"
    ROLE_ALUMNI = "alumni"
    ROLE_ADMINISTRATION = "administration"

    ROLE_CHOICES = (
        (ROLE_PRINCIPAL, "Principal"),
        (ROLE_TEACHER, "Teacher"),
        (ROLE_ALUMNI, "Alumni"),
        (ROLE_ADMINISTRATION, "Administration"),
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default=ROLE_ALUMNI,
        db_index=True,
    )
    phone = models.CharField(max_length=30, blank=True)
    batch = models.CharField(max_length=20, blank=True, db_index=True)
    job = models.CharField(max_length=120, blank=True)
    work_place = models.CharField(max_length=150, blank=True)
    alumni_id = models.CharField(max_length=30, blank=True, unique=True, null=True)
    verification_status = models.CharField(
        max_length=20,
        choices=(("pending", "Pending"), ("verified", "Verified"), ("rejected", "Rejected")),
        default="pending",
        db_index=True,
    )
    verification_document = models.FileField(upload_to="verification_documents/", blank=True, null=True)
    verification_submitted_at = models.DateTimeField(blank=True, null=True)
    verification_rejection_reason = models.CharField(max_length=500, blank=True)
    photo = models.ImageField(upload_to="profile_photos/", blank=True, null=True)
    department = models.CharField(max_length=120, blank=True)
    designation = models.CharField(max_length=120, blank=True)
    tenure_start_year = models.PositiveSmallIntegerField(blank=True, null=True)
    tenure_end_year = models.PositiveSmallIntegerField(blank=True, null=True)
    is_current_principal = models.BooleanField(default=False, db_index=True)
    is_active_profile = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=False)

    class Meta:
        verbose_name = "User Profile"
        verbose_name_plural = "User Profiles"

    def __str__(self):
        return f"{self.user.get_username()} ({self.get_role_display()})"

    def has_role(self, *roles):
        return self.role in roles

    @property
    def is_principal(self):
        return self.role == self.ROLE_PRINCIPAL

    @property
    def is_teacher(self):
        return self.role == self.ROLE_TEACHER

    @property
    def is_alumni(self):
        return self.role == self.ROLE_ALUMNI

    @property
    def is_administration(self):
        return self.role == self.ROLE_ADMINISTRATION

    @property
    def tenure_label(self):
        """Return formatted principal tenure span such as '2022 – Present' or '2018 – 2022'."""
        if not self.tenure_start_year:
            return ""
        if self.is_current_principal or not self.tenure_end_year:
            return f"{self.tenure_start_year} – Present"
        return f"{self.tenure_start_year} – {self.tenure_end_year}"


def get_or_create_profile(user):
    """Return the UserProfile for an authenticated user, creating one if missing."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)
        if instance.is_active:
            alumni_ids = UserProfile.objects.filter(role=UserProfile.ROLE_ALUMNI).exclude(user=instance).values_list("user_id", flat=True)
            Notification.objects.bulk_create([
                Notification(recipient_id=user_id, notification_type=Notification.TYPE_NEW_ALUMNI,
                             title="New alumni member", message=f"{instance.get_full_name() or instance.username} joined the alumni community.", link_url="/directory/")
                for user_id in alumni_ids
            ])


def normalize_batch_value(value):
    """Extract a canonical batch/year key (e.g. '2005-2006', '2019') for matching."""
    raw = (value or "").strip()
    if not raw:
        return ""
    cleaned = raw.replace("–", "-").replace("—", "-")
    year_range = re.search(r"(19\d{2}|20\d{2})\s*-\s*(19\d{2}|20\d{2})", cleaned)
    if year_range:
        return f"{year_range.group(1)}-{year_range.group(2)}"
    single_year = re.search(r"(19\d{2}|20\d{2})", cleaned)
    if single_year:
        return single_year.group(1)
    cleaned = re.sub(r"^(pps\s*)?batch\s*", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned.lower()


class Event(models.Model):
    CATEGORY_SCHOOL = "school"
    CATEGORY_REUNION = "reunion"
    CATEGORY_FUNDRAISING = "fundraising"
    CATEGORY_CHOICES = (
        (CATEGORY_SCHOOL, "School Event"),
        (CATEGORY_REUNION, "Reunion"),
        (CATEGORY_FUNDRAISING, "Fundraising"),
    )

    SCOPE_BATCH_ONLY = "batch_only"
    SCOPE_CLASS_WAYS = "class_ways"
    REUNION_SCOPE_CHOICES = (
        (SCOPE_BATCH_ONLY, "Batch Only"),
        (SCOPE_CLASS_WAYS, "Class Ways"),
    )

    STATUS_UPCOMING = "upcoming"
    STATUS_ONGOING = "ongoing"
    STATUS_COMPLETED = "completed"
    STATUS_LABELS = {
        STATUS_UPCOMING: "Upcoming",
        STATUS_ONGOING: "Ongoing",
        STATUS_COMPLETED: "Completed",
    }

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default=CATEGORY_SCHOOL,
        db_index=True,
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    event_date = models.DateField(db_index=True, null=True, blank=True)
    event_time = models.TimeField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    venue = models.CharField(max_length=200, blank=True)
    location = models.CharField(max_length=200, blank=True)
    organizer = models.CharField(max_length=160, blank=True)
    fundraising_purpose = models.CharField(max_length=200, blank=True)
    fundraising_goal = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    fundraising_collected = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_hidden = models.BooleanField(default=False, db_index=True)
    payment_qr_code = models.ImageField(upload_to="event_payment_qrs/", blank=True, null=True)
    poster = models.ImageField(upload_to="event_posters/", blank=True, null=True)
    reunion_scope = models.CharField(
        max_length=20,
        choices=REUNION_SCOPE_CHOICES,
        blank=True,
    )
    batch = models.CharField(max_length=60, blank=True)
    passing_out_year = models.CharField(max_length=40, blank=True)
    reunion_milestone = models.CharField(max_length=80, blank=True)
    batch_group = models.ForeignKey(
        "ChatGroup",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reunion_events",
    )
    qr_token = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["event_date", "event_time", "-created_at"]

    def __str__(self):
        return f"{self.title} ({self.get_category_display()} - {self.event_date})"

    @property
    def status(self):
        """Compute live status: upcoming, ongoing, or completed."""
        if not self.event_date:
            return self.STATUS_UPCOMING
        today = timezone.localdate()
        if self.event_date > today:
            return self.STATUS_UPCOMING
        if self.event_date < today:
            return self.STATUS_COMPLETED
        now_time = timezone.localtime().time()
        if self.event_time and now_time < self.event_time:
            return self.STATUS_UPCOMING
        if self.end_time and now_time > self.end_time:
            return self.STATUS_COMPLETED
        return self.STATUS_ONGOING

    @property
    def status_label(self):
        return self.STATUS_LABELS[self.status]

    @property
    def fundraising_progress_pct(self):
        if not self.fundraising_goal or self.fundraising_goal <= 0:
            return 0
        pct = int(min(100, (self.fundraising_collected / self.fundraising_goal) * 100))
        return max(0, pct)

    @property
    def organizer_display(self):
        if (self.organizer or "").strip():
            return self.organizer.strip()
        if self.created_by:
            return self.created_by.get_full_name() or self.created_by.username
        return "Prestige Public School Administration"

    @property
    def venue_display(self):
        """Hall or room name, falling back to location for older events."""
        return (self.venue or "").strip() or (self.location or "").strip()

    @property
    def has_distinct_location(self):
        venue = (self.venue or "").strip()
        location = (self.location or "").strip()
        return bool(venue and location and venue.lower() != location.lower())

    @property
    def time_range_display(self):
        def _fmt(value):
            return value.strftime("%I:%M %p").lstrip("0")

        if self.event_time and self.end_time:
            return f"{_fmt(self.event_time)} – {_fmt(self.end_time)}"
        if self.event_time:
            return _fmt(self.event_time)
        if self.end_time:
            return f"Until {_fmt(self.end_time)}"
        return ""

    @property
    def normalized_batch_key(self):
        return normalize_batch_value(self.passing_out_year or self.batch)

    @property
    def attending_count(self):
        return self.rsvps.filter(status=EventRSVP.STATUS_ATTENDING).count()

    @property
    def interested_count(self):
        return self.rsvps.filter(status=EventRSVP.STATUS_INTERESTED).count()

    @property
    def not_attending_count(self):
        return self.rsvps.filter(status=EventRSVP.STATUS_NOT_ATTENDING).count()

    @property
    def checked_in_count(self):
        return self.checkins.count()

    def ensure_qr_token(self):
        if self.category == self.CATEGORY_REUNION and not self.qr_token:
            token = secrets.token_urlsafe(24)
            while Event.objects.filter(qr_token=token).exists():
                token = secrets.token_urlsafe(24)
            self.qr_token = token

    def save(self, *args, **kwargs):
        if self.category == self.CATEGORY_REUNION:
            if not self.passing_out_year and self.batch:
                self.passing_out_year = normalize_batch_value(self.batch)
            self.ensure_qr_token()
            if not self.batch_group_id:
                key = self.normalized_batch_key
                if key:
                    matched_group = ChatGroup.objects.filter(
                        group_type=ChatGroup.GROUP_BATCH,
                        batch_year__iexact=key,
                    ).first()
                    if matched_group:
                        self.batch_group = matched_group
        super().save(*args, **kwargs)


class EventRSVP(models.Model):
    STATUS_ATTENDING = "attending"
    STATUS_INTERESTED = "interested"
    STATUS_NOT_ATTENDING = "not_attending"
    STATUS_CHOICES = (
        (STATUS_ATTENDING, "Attending"),
        (STATUS_INTERESTED, "Interested"),
        (STATUS_NOT_ATTENDING, "Not Attending"),
    )

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="rsvps",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="event_rsvps",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_ATTENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("event", "user")
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.user.username} - {self.event.title} ({self.get_status_display()})"


class EventAnnouncement(models.Model):
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="announcements",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="event_announcements",
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    is_pinned = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_pinned", "-created_at"]

    def __str__(self):
        return f"{self.title} ({self.event.title})"


class EventReminder(models.Model):
    REMIND_1H = 1
    REMIND_24H = 24
    REMIND_48H = 48
    REMIND_168H = 168
    HOURS_CHOICES = (
        (REMIND_1H, "1 hour before"),
        (REMIND_24H, "1 day before"),
        (REMIND_48H, "2 days before"),
        (REMIND_168H, "1 week before"),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="event_reminders",
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="reminders",
    )
    hours_before = models.PositiveIntegerField(choices=HOURS_CHOICES, default=REMIND_24H)
    notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "event")
        ordering = ["event__event_date"]

    def __str__(self):
        return f"Reminder for {self.user.username} -> {self.event.title}"


class Notification(models.Model):
    TYPE_REMINDER = "reminder"
    TYPE_ANNOUNCEMENT = "announcement"
    TYPE_SCHEDULE_UPDATE = "schedule_update"
    TYPE_NEW_EVENT = "new_event"
    TYPE_CHECKIN = "checkin"
    TYPE_POST_LIKE = "post_like"
    TYPE_POST_COMMENT = "post_comment"
    TYPE_POST_FOLLOW = "post_follow"
    TYPE_REEL_INTERACTION = "reel_interaction"
    TYPE_JOB_APPLICATION = "job_application"
    TYPE_APPLICATION_STATUS = "application_status"
    TYPE_JOB_APPROVAL = "job_approval"
    TYPE_BUSINESS_APPROVAL = "business_approval"
    TYPE_SPONSORSHIP = "sponsorship"
    TYPE_CAMPAIGN = "campaign"
    TYPE_VOLUNTEER = "volunteer"
    TYPE_ADMIN_MESSAGE = "admin_message"
    TYPE_MESSAGE = "message"
    TYPE_NEW_ALUMNI = "new_alumni"
    TYPE_CHOICES = (
        (TYPE_REMINDER, "Event Reminder"),
        (TYPE_ANNOUNCEMENT, "Event Announcement"),
        (TYPE_SCHEDULE_UPDATE, "Schedule Update"),
        (TYPE_NEW_EVENT, "New Event"),
        (TYPE_CHECKIN, "Reunion Check-In"),
        (TYPE_POST_LIKE, "Post Like"),
        (TYPE_POST_COMMENT, "Post Comment"),
        (TYPE_POST_FOLLOW, "New Follower"),
        (TYPE_REEL_INTERACTION, "Reel Interaction"),
        (TYPE_JOB_APPLICATION, "New Job Application"),
        (TYPE_APPLICATION_STATUS, "Application Status"),
        (TYPE_JOB_APPROVAL, "Job Listing Approval"),
        (TYPE_BUSINESS_APPROVAL, "Business Listing Approval"),
        (TYPE_SPONSORSHIP, "Sponsorship Update"),
        (TYPE_CAMPAIGN, "Campaign Update"),
        (TYPE_VOLUNTEER, "Volunteer Registration"),
        (TYPE_ADMIN_MESSAGE, "Administrator Message"),
        (TYPE_MESSAGE, "New Message"),
        (TYPE_NEW_ALUMNI, "New Alumni Member"),
    )

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    notification_type = models.CharField(
        max_length=30,
        choices=TYPE_CHOICES,
        default=TYPE_REMINDER,
        db_index=True,
    )
    title = models.CharField(max_length=180)
    message = models.TextField()
    link_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    dedupe_key = models.CharField(max_length=120, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.get_notification_type_display()}] {self.recipient.username}: {self.title}"


class NotificationPreference(models.Model):
    """Per-user optional notification controls; security notifications are never disabled."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences")
    announcements_enabled = models.BooleanField(default=True)
    events_enabled = models.BooleanField(default=True)
    social_enabled = models.BooleanField(default=True)
    jobs_enabled = models.BooleanField(default=True)
    fundraising_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)


class AdminBroadcast(models.Model):
    SCOPE_ALL = "all"
    SCOPE_BATCH = "batch"
    SCOPE_SELECTED = "selected"
    SCOPE_CHOICES = ((SCOPE_ALL, "All alumni"), (SCOPE_BATCH, "Selected batch"), (SCOPE_SELECTED, "Selected alumni"))
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="admin_broadcasts")
    subject = models.CharField(max_length=180)
    message = models.TextField()
    scope = models.CharField(max_length=20, choices=SCOPE_CHOICES)
    batch = models.CharField(max_length=60, blank=True)
    recipient_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class ReunionCheckIn(models.Model):
    METHOD_QR = "qr"
    METHOD_ORGANIZER = "organizer"
    METHOD_CHOICES = (
        (METHOD_QR, "QR Code Scan"),
        (METHOD_ORGANIZER, "Organizer Desk"),
    )

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="checkins",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reunion_checkins",
    )
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="performed_checkins",
    )
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_QR)
    checked_in_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("event", "user")
        ordering = ["-checked_in_at"]

    def __str__(self):
        return f"{self.user.username} checked in to {self.event.title}"


class ReelPost(models.Model):
    TYPE_REEL = "reel"
    TYPE_POST = "post"
    TYPE_CHOICES = (
        (TYPE_REEL, "Reel"),
        (TYPE_POST, "Post"),
    )

    post_type = models.CharField(
        max_length=10,
        choices=TYPE_CHOICES,
        default=TYPE_REEL,
    )
    caption = models.TextField(blank=True)
    video = models.FileField(upload_to="reels/videos/", blank=True, null=True)
    image = models.ImageField(upload_to="reels/images/", blank=True, null=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reel_posts",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_post_type_display()} by {self.author.username}"


class ReelSave(models.Model):
    reel_post = models.ForeignKey(ReelPost, on_delete=models.CASCADE, related_name="saves")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_reels")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("reel_post", "user")
        ordering = ["-created_at"]


class ReelFollow(models.Model):
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="following")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("follower", "creator")
        ordering = ["-created_at"]


class Story(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="stories")
    image = models.ImageField(upload_to="stories/images/", blank=True, null=True)
    video = models.FileField(upload_to="stories/videos/", blank=True, null=True)
    caption = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at"]

    def is_live(self):
        return self.expires_at > timezone.now()


class ReelLike(models.Model):
    reel_post = models.ForeignKey(
        ReelPost,
        on_delete=models.CASCADE,
        related_name="likes",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reel_likes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("reel_post", "user")

    def __str__(self):
        return f"{self.user.username} liked {self.reel_post_id}"


class ReelComment(models.Model):
    reel_post = models.ForeignKey(
        ReelPost,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reel_comments",
    )
    text = models.TextField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.author.username} on {self.reel_post_id}"


class SharedReel(models.Model):
    TARGET_MESSAGES = "messages"
    TARGET_GROUPS = "groups"
    TARGET_CHOICES = (
        (TARGET_MESSAGES, "Messages"),
        (TARGET_GROUPS, "Group"),
    )

    reel_post = models.ForeignKey(
        ReelPost,
        on_delete=models.CASCADE,
        related_name="shares",
    )
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shared_reels",
    )
    target = models.CharField(max_length=20, choices=TARGET_CHOICES)
    recipient = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reel_post_id} shared to {self.target} by {self.shared_by.username}"


class Memory(models.Model):
    image = models.ImageField(upload_to="memories/")
    batch = models.CharField(max_length=60, blank=True, default="")
    description = models.TextField()
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memories",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Memories"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Memory #{self.id} by {self.uploaded_by.username}"


class JobPost(models.Model):
    JOB_FULL_TIME = "full_time"
    JOB_INTERNSHIP = "internship"
    JOB_PART_TIME = "part_time"
    JOB_CONTRACT = "contract"
    JOB_REMOTE = "remote"
    JOB_TYPE_CHOICES = (
        (JOB_FULL_TIME, "Full-Time"),
        (JOB_INTERNSHIP, "Internship"),
        (JOB_PART_TIME, "Part-Time"),
        (JOB_REMOTE, "Remote"),
        (JOB_CONTRACT, "Contract"),
    )
    CATEGORY_CHOICES = (
        ("technology", "Technology"),
        ("finance", "Finance"),
        ("education", "Education"),
        ("healthcare", "Healthcare"),
        ("business", "Business"),
        ("other", "Other"),
    )
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    MODERATION_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    )

    title = models.CharField(max_length=160)
    company = models.CharField(max_length=160)
    location = models.CharField(max_length=160, blank=True)
    job_type = models.CharField(
        max_length=20,
        choices=JOB_TYPE_CHOICES,
        default=JOB_FULL_TIME,
    )
    caption = models.TextField()
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default="other")
    salary_range = models.CharField(max_length=120, blank=True)
    requirements = models.TextField(blank=True)
    application_deadline = models.DateField(blank=True, null=True)
    duration = models.CharField(max_length=120, blank=True)
    moderation_status = models.CharField(
        max_length=20,
        choices=MODERATION_CHOICES,
        default=STATUS_APPROVED,
        db_index=True,
    )
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="job_posts",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} at {self.company}"


class JobApplication(models.Model):
    STATUS_SUBMITTED = "submitted"
    STATUS_UNDER_REVIEW = "under_review"
    STATUS_SHORTLISTED = "shortlisted"
    STATUS_REJECTED = "rejected"
    STATUS_ACCEPTED = "accepted"
    STATUS_CHOICES = (
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_UNDER_REVIEW, "Under Review"),
        (STATUS_SHORTLISTED, "Shortlisted"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_ACCEPTED, "Accepted"),
    )
    job = models.ForeignKey(JobPost, on_delete=models.CASCADE, related_name="applications")
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_applications")
    resume = models.FileField(upload_to="job_applications/cv/")
    cover_letter = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("job", "applicant")
        ordering = ["-created_at"]


class AlumniBusiness(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    )
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="businesses")
    name = models.CharField(max_length=180)
    category = models.CharField(max_length=100)
    description = models.TextField()
    website = models.URLField(blank=True)
    contact = models.CharField(max_length=180)
    location = models.CharField(max_length=180)
    logo = models.ImageField(upload_to="businesses/logos/", blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]


class SponsorshipOpportunity(models.Model):
    LEVELS = (
        ("platinum", "Platinum"),
        ("gold", "Gold"),
        ("silver", "Silver"),
        ("community", "Community Sponsor"),
    )
    title = models.CharField(max_length=180)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="sponsorship_opportunities")
    description = models.TextField()
    level = models.CharField(max_length=20, choices=LEVELS)
    target_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="created_sponsorships")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class SponsorshipRequest(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    )
    opportunity = models.ForeignKey(SponsorshipOpportunity, on_delete=models.CASCADE, related_name="requests")
    sponsor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sponsorship_requests")
    sponsor_name = models.CharField(max_length=180)
    commitment_amount = models.DecimalField(max_digits=12, decimal_places=2)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class FundraisingCampaign(models.Model):
    title = models.CharField(max_length=180)
    description = models.TextField()
    purpose = models.CharField(max_length=160)
    target_amount = models.DecimalField(max_digits=12, decimal_places=2)
    deadline = models.DateField()
    image = models.ImageField(upload_to="fundraising/images/", blank=True, null=True)
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fundraising_campaigns")
    is_closed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def total_donations(self):
        return sum((d.amount for d in self.donations.all()), 0)


class Donation(models.Model):
    campaign = models.ForeignKey(FundraisingCampaign, on_delete=models.CASCADE, related_name="donations")
    donor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="donations")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    receipt_code = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CharityCampaign(models.Model):
    title = models.CharField(max_length=180)
    purpose = models.TextField()
    description = models.TextField(blank=True)
    target_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deadline = models.DateField(blank=True, null=True)
    image = models.ImageField(upload_to="charity/images/", blank=True, null=True)
    organiser = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="charity_campaigns")
    is_closed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CharityVolunteer(models.Model):
    campaign = models.ForeignKey(CharityCampaign, on_delete=models.CASCADE, related_name="volunteers")
    volunteer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="charity_registrations")
    message = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("campaign", "volunteer")
        ordering = ["-created_at"]


class AlumniBatch(models.Model):
    name = models.CharField(max_length=120, unique=True)
    pass_out_year = models.CharField(max_length=30)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-pass_out_year", "name"]

    def member_count(self):
        return UserProfile.objects.filter(role=UserProfile.ROLE_ALUMNI, batch__iexact=self.pass_out_year).count()

    def __str__(self):
        return self.name


class VerificationHistory(models.Model):
    profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name="verification_history")
    status = models.CharField(max_length=20)
    reason = models.CharField(max_length=500, blank=True)
    acted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="verification_actions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class AlumniInvitation(models.Model):
    STATUS_PENDING = "pending"
    STATUS_ACCEPTED = "accepted"
    STATUS_REVOKED = "revoked"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_ACCEPTED, "Accepted"),
        (STATUS_REVOKED, "Revoked"),
    )

    full_name = models.CharField(max_length=180)
    email = models.EmailField(blank=True)
    pass_out_year = models.CharField(max_length=30)
    code = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="created_invitations")
    accepted_by = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="alumni_invitation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("full_name", "email", "pass_out_year")


class SchoolAnnouncement(models.Model):
    title = models.CharField(max_length=180)
    description = models.TextField()
    attachment = models.FileField(upload_to="administration/announcements/", blank=True, null=True)
    publication_date = models.DateField(default=timezone.now)
    is_pinned = models.BooleanField(default=False)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="school_announcements")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_pinned", "-publication_date", "-created_at"]


class SchoolPublication(models.Model):
    TYPE_NEWS = "news"
    TYPE_MAGAZINE = "magazine"
    TYPE_CHOICES = ((TYPE_NEWS, "School News"), (TYPE_MAGAZINE, "Magazine"))

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    publication_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    publication_year = models.CharField(max_length=20)
    publication_date = models.DateField(default=timezone.now)
    file = models.FileField(upload_to="administration/publications/")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="school_publications")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-publication_year", "-publication_date", "-created_at"]


class AdminActivity(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="admin_activities")
    action = models.CharField(max_length=80)
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ChatGroup(models.Model):
    GROUP_ALL_ALUMNI = "all_alumni"
    GROUP_BATCH = "batch"
    GROUP_CUSTOM = "custom"
    GROUP_TYPE_CHOICES = (
        (GROUP_ALL_ALUMNI, "All Alumni"),
        (GROUP_BATCH, "Batch Group"),
        (GROUP_CUSTOM, "Custom Group"),
    )

    name = models.CharField(max_length=120, unique=True)
    description = models.CharField(max_length=250, blank=True)
    group_type = models.CharField(
        max_length=20,
        choices=GROUP_TYPE_CHOICES,
        default=GROUP_CUSTOM,
    )
    batch_year = models.CharField(max_length=30, blank=True)
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="chat_groups",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_chat_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ChatMessage(models.Model):
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_chat_messages",
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="received_chat_messages",
    )
    group = models.ForeignKey(
        ChatGroup,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="messages",
    )
    body = models.TextField(max_length=1500, blank=True)
    shared_reel = models.ForeignKey(
        ReelPost,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chat_messages",
    )
    invited_group = models.ForeignKey(
        ChatGroup,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invitation_messages",
    )
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        target = self.group.name if self.group else (self.recipient.username if self.recipient else "Unknown")
        return f"{self.sender.username} -> {target}"


class ChatGroupRead(models.Model):
    group = models.ForeignKey(
        ChatGroup,
        on_delete=models.CASCADE,
        related_name="read_states",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_read_states",
    )
    last_read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("group", "user")

    def __str__(self):
        return f"{self.user.username} read {self.group.name} at {self.last_read_at}"


def sync_alumni_group_memberships(profile):
    """Automatically add alumni to All Alumni and their Batch group."""
    if profile.role != UserProfile.ROLE_ALUMNI:
        all_alumni_group = ChatGroup.objects.filter(name="All Alumni").first()
        if all_alumni_group:
            all_alumni_group.members.remove(profile.user)
        return

    all_alumni_group, _ = ChatGroup.objects.get_or_create(
        name="All Alumni",
        defaults={
            "group_type": ChatGroup.GROUP_ALL_ALUMNI,
            "description": "Main alumni network announcements & discussions",
        },
    )
    if all_alumni_group.group_type != ChatGroup.GROUP_ALL_ALUMNI:
        all_alumni_group.group_type = ChatGroup.GROUP_ALL_ALUMNI
        all_alumni_group.save(update_fields=["group_type"])
    all_alumni_group.members.add(profile.user)

    batch_val = (profile.batch or "").strip()
    if batch_val:
        group_name = batch_val if batch_val.lower().startswith("batch ") else f"Batch {batch_val}"
        batch_group, _ = ChatGroup.objects.get_or_create(
            name=group_name,
            defaults={
                "group_type": ChatGroup.GROUP_BATCH,
                "batch_year": batch_val,
                "description": f"Graduating {group_name} alumni group",
            },
        )
        if batch_group.group_type != ChatGroup.GROUP_BATCH or batch_group.batch_year != batch_val:
            batch_group.group_type = ChatGroup.GROUP_BATCH
            batch_group.batch_year = batch_val
            batch_group.save(update_fields=["group_type", "batch_year"])
        batch_group.members.add(profile.user)


@receiver(post_save, sender=UserProfile)
def auto_assign_alumni_groups(sender, instance, **kwargs):
    sync_alumni_group_memberships(instance)
