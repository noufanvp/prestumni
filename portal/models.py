import re
import secrets

from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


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
    )
    phone = models.CharField(max_length=30, blank=True)
    batch = models.CharField(max_length=20, blank=True)
    job = models.CharField(max_length=120, blank=True)
    work_place = models.CharField(max_length=150, blank=True)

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


def get_or_create_profile(user):
    """Return the UserProfile for an authenticated user, creating one if missing."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)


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
    CATEGORY_CHOICES = (
        (CATEGORY_SCHOOL, "School Event"),
        (CATEGORY_REUNION, "Reunion"),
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
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    event_date = models.DateField()
    event_time = models.TimeField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    location = models.CharField(max_length=200, blank=True)
    organizer = models.CharField(max_length=160, blank=True)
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
    def organizer_display(self):
        if (self.organizer or "").strip():
            return self.organizer.strip()
        if self.created_by:
            return self.created_by.get_full_name() or self.created_by.username
        return "Prestige Public School Administration"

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
    TYPE_CHOICES = (
        (TYPE_REMINDER, "Event Reminder"),
        (TYPE_ANNOUNCEMENT, "Event Announcement"),
        (TYPE_SCHEDULE_UPDATE, "Schedule Update"),
        (TYPE_NEW_EVENT, "New Event"),
        (TYPE_CHECKIN, "Reunion Check-In"),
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
    )
    title = models.CharField(max_length=180)
    message = models.TextField()
    link_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    dedupe_key = models.CharField(max_length=120, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.get_notification_type_display()}] {self.recipient.username}: {self.title}"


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
    JOB_TYPE_CHOICES = (
        (JOB_FULL_TIME, "Full-Time"),
        (JOB_INTERNSHIP, "Internship"),
        (JOB_PART_TIME, "Part-Time"),
        (JOB_CONTRACT, "Contract"),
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
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        target = self.group.name if self.group else (self.recipient.username if self.recipient else "Unknown")
        return f"{self.sender.username} -> {target}"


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
