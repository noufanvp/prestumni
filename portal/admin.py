from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    AdminActivity,
    AdminBroadcast,
    AlumniBusiness,
    AlumniBatch,
    AlumniInvitation,
    ChatGroup,
    ChatMessage,
    Event,
    EventAnnouncement,
    EventReminder,
    EventRSVP,
    CharityCampaign,
    CharityVolunteer,
    Donation,
    FundraisingCampaign,
    JobPost,
    JobApplication,
    Memory,
    Notification,
    NotificationPreference,
    ReelFollow,
    ReelPost,
    ReelSave,
    ReunionCheckIn,
    SchoolAnnouncement,
    SchoolPublication,
    SponsorshipOpportunity,
    SponsorshipRequest,
    Story,
    VerificationHistory,
    UserProfile,
)

User = get_user_model()


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = "Profile & Role"


class UserAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)
    list_display = BaseUserAdmin.list_display + ("get_role",)

    def get_role(self, instance):
        if hasattr(instance, "profile"):
            return instance.profile.get_role_display()
        return "-"

    get_role.short_description = "Role"


admin.site.unregister(User)
admin.site.register(User, UserAdmin)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "phone", "batch", "job", "work_place")
    list_filter = ("role",)
    search_fields = ("user__username", "user__first_name", "user__last_name", "phone", "batch", "work_place")


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "event_date", "event_time", "venue", "location", "organizer", "created_by")
    list_filter = ("category", "reunion_scope", "event_date")
    search_fields = ("title", "description", "venue", "location", "batch", "passing_out_year", "organizer")


@admin.register(EventRSVP)
class EventRSVPAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "status", "updated_at")
    list_filter = ("status",)
    search_fields = ("event__title", "user__username")


@admin.register(EventAnnouncement)
class EventAnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "event", "author", "is_pinned", "created_at")
    list_filter = ("is_pinned", "created_at")
    search_fields = ("title", "message", "event__title")


@admin.register(EventReminder)
class EventReminderAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "hours_before", "notified", "created_at")
    list_filter = ("hours_before", "notified")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "notification_type", "is_read", "created_at")
    list_filter = ("notification_type", "is_read", "created_at")
    search_fields = ("title", "message", "recipient__username")


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "announcements_enabled", "events_enabled", "social_enabled", "jobs_enabled", "fundraising_enabled")


@admin.register(AdminBroadcast)
class AdminBroadcastAdmin(admin.ModelAdmin):
    list_display = ("subject", "scope", "recipient_count", "sender", "created_at")
    readonly_fields = ("recipient_count", "created_at")


@admin.register(ReunionCheckIn)
class ReunionCheckInAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "method", "checked_in_by", "checked_in_at")
    list_filter = ("method", "checked_in_at")
    search_fields = ("event__title", "user__username")


@admin.register(ReelPost)
class ReelPostAdmin(admin.ModelAdmin):
    list_display = ("id", "post_type", "author", "created_at")
    list_filter = ("post_type", "created_at")
    search_fields = ("caption", "author__username", "author__first_name", "author__last_name")


@admin.register(Memory)
class MemoryAdmin(admin.ModelAdmin):
    list_display = ("id", "uploaded_by", "created_at")
    list_filter = ("created_at",)
    search_fields = ("description", "uploaded_by__username", "uploaded_by__first_name", "uploaded_by__last_name")


@admin.register(Story)
class StoryAdmin(admin.ModelAdmin):
    list_display = ("id", "author", "created_at", "expires_at")
    list_filter = ("created_at", "expires_at")


@admin.register(ReelSave)
class ReelSaveAdmin(admin.ModelAdmin):
    list_display = ("reel_post", "user", "created_at")


@admin.register(ReelFollow)
class ReelFollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "creator", "created_at")


@admin.register(AlumniBatch)
class AlumniBatchAdmin(admin.ModelAdmin):
    list_display = ("name", "pass_out_year", "updated_at")
    search_fields = ("name", "pass_out_year")


@admin.register(AlumniInvitation)
class AlumniInvitationAdmin(admin.ModelAdmin):
    list_display = ("full_name", "pass_out_year", "code", "status", "created_at")
    list_filter = ("status", "pass_out_year")


@admin.register(SchoolAnnouncement)
class SchoolAnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "publication_date", "is_pinned", "author")
    list_filter = ("is_pinned", "publication_date")


@admin.register(SchoolPublication)
class SchoolPublicationAdmin(admin.ModelAdmin):
    list_display = ("title", "publication_type", "publication_year", "publication_date")
    list_filter = ("publication_type", "publication_year")


@admin.register(VerificationHistory)
class VerificationHistoryAdmin(admin.ModelAdmin):
    list_display = ("profile", "status", "acted_by", "created_at")
    list_filter = ("status",)


@admin.register(AdminActivity)
class AdminActivityAdmin(admin.ModelAdmin):
    list_display = ("action", "actor", "created_at")
    list_filter = ("action", "created_at")


@admin.register(JobPost)
class JobPostAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "job_type", "location", "posted_by", "created_at")
    list_filter = ("job_type", "created_at")
    search_fields = ("title", "company", "location", "caption", "posted_by__username")


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ("job", "applicant", "status", "created_at")
    list_filter = ("status", "created_at")


@admin.register(AlumniBusiness)
class AlumniBusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "owner", "status", "created_at")
    list_filter = ("status", "category")
    search_fields = ("name", "description", "location", "owner__username")


@admin.register(SponsorshipOpportunity)
class SponsorshipOpportunityAdmin(admin.ModelAdmin):
    list_display = ("title", "event", "level", "target_amount", "created_by")


@admin.register(SponsorshipRequest)
class SponsorshipRequestAdmin(admin.ModelAdmin):
    list_display = ("opportunity", "sponsor_name", "commitment_amount", "status", "created_at")
    list_filter = ("status",)


@admin.register(FundraisingCampaign)
class FundraisingCampaignAdmin(admin.ModelAdmin):
    list_display = ("title", "purpose", "target_amount", "deadline", "is_closed", "organizer")
    list_filter = ("is_closed",)


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = ("campaign", "donor", "amount", "receipt_code", "created_at")
    readonly_fields = ("receipt_code", "created_at")


@admin.register(CharityCampaign)
class CharityCampaignAdmin(admin.ModelAdmin):
    list_display = ("title", "organiser", "deadline", "is_closed")
    list_filter = ("is_closed",)


@admin.register(CharityVolunteer)
class CharityVolunteerAdmin(admin.ModelAdmin):
    list_display = ("campaign", "volunteer", "created_at")


@admin.register(ChatGroup)
class ChatGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "description", "created_at")
    search_fields = ("name", "description")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("sender", "recipient", "group", "created_at")
    list_filter = ("group", "created_at")
    search_fields = ("body", "sender__username", "recipient__username")
