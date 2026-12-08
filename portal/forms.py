from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction

from .models import (
    ChatGroup,
    Event,
    EventAnnouncement,
    EventReminder,
    JobPost,
    Memory,
    ReelPost,
    UserProfile,
    get_or_create_profile,
    normalize_batch_value,
)

User = get_user_model()


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("phone", "batch", "job", "work_place")
        widgets = {
            "phone": forms.TextInput(attrs={"placeholder": "+91 98765 43210"}),
            "batch": forms.TextInput(attrs={"placeholder": "e.g. 2020"}),
            "job": forms.TextInput(attrs={"placeholder": "e.g. Software Engineer"}),
            "work_place": forms.TextInput(attrs={"placeholder": "e.g. Acme Corp, Bengaluru"}),
        }


class TeacherCreateForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Dr. Kavita"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Menon"}),
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"placeholder": "teacher@college.edu"}),
    )
    phone = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "+91 98765 43210"}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("A user with that username already exists.")
        return username

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            profile = get_or_create_profile(user)
            profile.role = UserProfile.ROLE_TEACHER
            profile.phone = self.cleaned_data["phone"]
            profile.save()
        return user


class BaseEventForm(forms.ModelForm):
    location = forms.CharField(
        max_length=200,
        required=True,
        label="Venue",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Prestige Public School Auditorium"}),
    )
    organizer = forms.CharField(
        max_length=160,
        required=False,
        label="Organizer",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Prestige Alumni Association"}),
    )
    end_time = forms.TimeField(
        required=False,
        label="End Time (Optional)",
        widget=forms.TimeInput(attrs={"type": "time"}),
    )

    class Meta:
        model = Event
        fields = ("poster", "title", "organizer", "location", "event_date", "event_time", "end_time", "description")
        widgets = {
            "poster": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "title": forms.TextInput(attrs={"placeholder": "e.g. Annual Alumni Homecoming 2026"}),
            "event_time": forms.TimeInput(attrs={"type": "time"}),
            "event_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Share the event agenda, key details, and who should attend...",
                }
            ),
        }
        labels = {
            "poster": "Event Poster / Cover Image",
            "title": "Event Title",
            "event_time": "Start Time",
            "event_date": "Event Date",
            "description": "Description",
        }

    def clean_title(self):
        title = (self.cleaned_data.get("title") or "").strip()
        if not title:
            raise forms.ValidationError("Please enter an event title.")
        return title

    def clean_location(self):
        location = (self.cleaned_data.get("location") or "").strip()
        if not location:
            raise forms.ValidationError("Please specify the event venue.")
        return location

    def clean(self):
        cleaned = super().clean()
        start_time = cleaned.get("event_time")
        end_time = cleaned.get("end_time")
        if start_time and end_time and end_time <= start_time:
            self.add_error("end_time", "End time must be after start time.")
        return cleaned


class SchoolEventForm(BaseEventForm):
    pass


class ReunionEventForm(BaseEventForm):
    reunion_scope = forms.ChoiceField(
        choices=Event.REUNION_SCOPE_CHOICES,
        initial=Event.SCOPE_BATCH_ONLY,
        required=True,
        label="Reunion Type",
        widget=forms.RadioSelect,
    )
    batch = forms.CharField(
        max_length=60,
        required=False,
        label="Batch / Class",
        widget=forms.TextInput(attrs={"placeholder": "e.g. PPS Batch 2005–2006 or Batch 2019"}),
    )
    passing_out_year = forms.CharField(
        max_length=40,
        required=False,
        label="Passing-Out Year",
        widget=forms.TextInput(attrs={"placeholder": "e.g. 2005-2006 or 2019"}),
    )
    reunion_milestone = forms.CharField(
        max_length=80,
        required=False,
        label="Reunion Milestone (Optional)",
        widget=forms.TextInput(attrs={"placeholder": "e.g. 10th Reunion, Silver Jubilee"}),
    )

    class Meta(BaseEventForm.Meta):
        fields = (
            "poster",
            "title",
            "reunion_milestone",
            "organizer",
            "location",
            "event_date",
            "event_time",
            "end_time",
            "reunion_scope",
            "batch",
            "passing_out_year",
            "description",
        )
        labels = {
            **BaseEventForm.Meta.labels,
            "poster": "Reunion Poster / Cover Image",
            "title": "Reunion Title",
        }

    def clean(self):
        cleaned = super().clean()
        batch = (cleaned.get("batch") or "").strip()
        year = (cleaned.get("passing_out_year") or "").strip()
        if batch and not year:
            cleaned["passing_out_year"] = normalize_batch_value(batch)
        elif year and not batch:
            cleaned["batch"] = f"PPS Batch {year}"
        return cleaned


class EventAnnouncementForm(forms.ModelForm):
    class Meta:
        model = EventAnnouncement
        fields = ("title", "message", "is_pinned")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Venue Gate & Parking Update"}),
            "message": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Share important reunion or event updates with attendees...",
                }
            ),
        }
        labels = {
            "title": "Update Title",
            "message": "Announcement Details",
            "is_pinned": "Pin to top of updates",
        }


class EventReminderForm(forms.ModelForm):
    class Meta:
        model = EventReminder
        fields = ("hours_before",)
        labels = {
            "hours_before": "Remind me",
        }


class ReelPostForm(forms.ModelForm):
    post_type = forms.ChoiceField(
        choices=ReelPost.TYPE_CHOICES,
        initial=ReelPost.TYPE_REEL,
        required=True,
        label="Type",
        widget=forms.RadioSelect,
    )

    class Meta:
        model = ReelPost
        fields = ("post_type", "video", "image", "caption")
        widgets = {
            "video": forms.ClearableFileInput(attrs={"accept": "video/*"}),
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "caption": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Write a caption for your reel or post...",
                }
            ),
        }
        labels = {
            "video": "Reel Video",
            "image": "Post Photo",
            "caption": "Caption",
        }

    def clean(self):
        cleaned = super().clean()
        post_type = cleaned.get("post_type")
        video = cleaned.get("video")
        image = cleaned.get("image")
        caption = (cleaned.get("caption") or "").strip()

        if post_type == ReelPost.TYPE_REEL and not video:
            self.add_error("video", "Please select a video file for a Reel.")
        if post_type == ReelPost.TYPE_POST and not image and not caption:
            self.add_error("caption", "Please add a photo or write a caption for a Post.")
        return cleaned


class MemoryForm(forms.ModelForm):
    class Meta:
        model = Memory
        fields = ("image", "description")
        widgets = {
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Write a description or story for this memory...",
                }
            ),
        }
        labels = {
            "image": "Photo",
            "description": "Description",
        }


class JobPostForm(forms.ModelForm):
    class Meta:
        model = JobPost
        fields = ("title", "company", "job_type", "location", "caption")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Software Engineer"}),
            "company": forms.TextInput(attrs={"placeholder": "e.g. Infosys, Bengaluru"}),
            "location": forms.TextInput(attrs={"placeholder": "e.g. Bengaluru / Hybrid"}),
            "caption": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Share role responsibilities, required skills, experience, and how to apply...",
                }
            ),
        }
        labels = {
            "title": "Job Title",
            "company": "Company Name",
            "job_type": "Job Type",
            "location": "Location (Optional)",
            "caption": "Job Details",
        }


class ChatGroupForm(forms.ModelForm):
    class Meta:
        model = ChatGroup
        fields = ("name", "description")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Batch 2021 Innovators"}),
            "description": forms.TextInput(attrs={"placeholder": "Optional short description of the group"}),
        }
        labels = {
            "name": "Group Name",
            "description": "Description (Optional)",
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if ChatGroup.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError("A group with this name already exists.")
        return name
