from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    ChatGroup,
    ChatMessage,
    Event,
    EventAnnouncement,
    EventReminder,
    EventRSVP,
    JobPost,
    Memory,
    Notification,
    ReelPost,
    ReunionCheckIn,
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
    list_display = ("title", "category", "reunion_scope", "batch", "passing_out_year", "event_date", "event_time", "location", "created_by")
    list_filter = ("category", "reunion_scope", "event_date")
    search_fields = ("title", "description", "location", "batch", "passing_out_year", "organizer")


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


@admin.register(JobPost)
class JobPostAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "job_type", "location", "posted_by", "created_at")
    list_filter = ("job_type", "created_at")
    search_fields = ("title", "company", "location", "caption", "posted_by__username")


@admin.register(ChatGroup)
class ChatGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "description", "created_at")
    search_fields = ("name", "description")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("sender", "recipient", "group", "created_at")
    list_filter = ("group", "created_at")
    search_fields = ("body", "sender__username", "recipient__username")
