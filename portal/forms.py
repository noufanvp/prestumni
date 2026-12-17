from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from .models import (
    AlumniBusiness,
    AlumniBatch,
    AlumniInvitation,
    ChatGroup,
    Event,
    EventAnnouncement,
    EventReminder,
    JobPost,
    JobApplication,
    NotificationPreference,
    Memory,
    ReelPost,
    SchoolAnnouncement,
    SchoolPublication,
    SponsorshipOpportunity,
    SponsorshipRequest,
    FundraisingCampaign,
    CharityCampaign,
    generate_one_time_password,
    generate_serial_username,
    split_full_name,
    UserProfile,
    get_or_create_profile,
    normalize_batch_value,
)

User = get_user_model()


class DemoAuthenticationForm(AuthenticationForm):
    remember_me = forms.BooleanField(required=False, label="Remember me")

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Invalid username/email or password.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "User ID or email"
        self.fields["username"].widget.attrs.update(
            {
                "autocomplete": "username",
                "autocapitalize": "none",
                "placeholder": "e.g. pres@prn001, pres@tch001, or pres2019@001",
            }
        )
        self.fields["password"].widget.attrs.update(
            {
                "autocomplete": "current-password",
                "placeholder": "Enter your password",
            }
        )

    def clean(self):
        username = self.cleaned_data.get("username", "")
        if "@" in username:
            matches = list(
                User._default_manager.filter(email__iexact=username)
                .values_list(User.USERNAME_FIELD, flat=True)[:2]
            )
            if len(matches) == 1:
                self.cleaned_data["username"] = matches[0]
        return super().clean()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        profile = get_or_create_profile(user)
        if not profile.is_active_profile:
            raise forms.ValidationError(
                "This account is currently deactivated. Please contact School Administration.",
                code="inactive_profile",
            )


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("phone", "batch", "job", "work_place", "verification_document")
        widgets = {
            "phone": forms.TextInput(attrs={"placeholder": "+91 98765 43210"}),
            "batch": forms.TextInput(attrs={"placeholder": "e.g. 2020"}),
            "job": forms.TextInput(attrs={"placeholder": "e.g. Software Engineer"}),
            "work_place": forms.TextInput(attrs={"placeholder": "e.g. Acme Corp, Bengaluru"}),
        }


class PrincipalCreateForm(forms.Form):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Dr. Arvind"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Deshmukh"}),
    )
    phone = forms.CharField(
        max_length=30,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "+91 98765 43210"}),
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"placeholder": "principal@prestigepublic.edu"}),
    )
    tenure_start_year = forms.IntegerField(
        min_value=1950,
        max_value=2100,
        required=True,
        label="Tenure Start Year",
        widget=forms.NumberInput(attrs={"placeholder": "e.g. 2022"}),
    )
    tenure_end_year = forms.IntegerField(
        min_value=1950,
        max_value=2100,
        required=False,
        label="Tenure End Year",
        widget=forms.NumberInput(attrs={"placeholder": "Leave blank if currently serving"}),
    )
    is_current_principal = forms.BooleanField(
        required=False,
        initial=True,
        label="Currently Serving Principal (Present)",
    )
    photo = forms.ImageField(
        required=False,
        label="Profile Photo",
    )

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("tenure_start_year")
        end = cleaned.get("tenure_end_year")
        if start and end and end < start:
            self.add_error("tenure_end_year", "End year cannot be earlier than start year.")
        return cleaned

    @transaction.atomic
    def save(self):
        username = generate_serial_username("pres@prn")
        otp = generate_one_time_password(8)
        user = User.objects.create_user(
            username=username,
            password=otp,
            first_name=self.cleaned_data["first_name"].strip(),
            last_name=self.cleaned_data["last_name"].strip(),
            email=self.cleaned_data["email"].strip(),
        )
        is_current = bool(self.cleaned_data.get("is_current_principal"))
        if is_current:
            UserProfile.objects.filter(
                role=UserProfile.ROLE_PRINCIPAL,
                is_current_principal=True,
            ).update(is_current_principal=False)
        profile = get_or_create_profile(user)
        profile.role = UserProfile.ROLE_PRINCIPAL
        profile.phone = self.cleaned_data["phone"].strip()
        profile.tenure_start_year = self.cleaned_data["tenure_start_year"]
        profile.tenure_end_year = None if is_current else self.cleaned_data.get("tenure_end_year")
        profile.is_current_principal = is_current
        if self.cleaned_data.get("photo"):
            profile.photo = self.cleaned_data["photo"]
        profile.must_change_password = True
        profile.save()
        self.generated_password = otp
        return user


class PrincipalProfileEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=False, label="Last Name")
    email = forms.EmailField(required=False, label="Email Address")

    class Meta:
        model = UserProfile
        fields = (
            "phone",
            "tenure_start_year",
            "tenure_end_year",
            "is_current_principal",
            "photo",
            "is_active_profile",
        )
        labels = {
            "phone": "Phone Number",
            "tenure_start_year": "Tenure Start Year",
            "tenure_end_year": "Tenure End Year",
            "is_current_principal": "Currently Serving Principal (Present)",
            "photo": "Profile Photo",
            "is_active_profile": "Active Account",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user_id:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["email"].initial = self.instance.user.email

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("tenure_start_year")
        end = cleaned.get("tenure_end_year")
        if start and end and end < start:
            self.add_error("tenure_end_year", "End year cannot be earlier than start year.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        user.email = self.cleaned_data["email"].strip()
        user.is_active = bool(profile.is_active_profile)
        if profile.is_current_principal:
            profile.tenure_end_year = None
            UserProfile.objects.filter(
                role=UserProfile.ROLE_PRINCIPAL,
                is_current_principal=True,
            ).exclude(pk=profile.pk).update(is_current_principal=False)
        if commit:
            user.save(update_fields=["first_name", "last_name", "email", "is_active"])
            profile.save()
        return profile


class TeacherCreateForm(forms.Form):
    full_name = forms.CharField(
        max_length=200,
        required=True,
        label="Full Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Dr. Kavita Menon"}),
    )
    phone = forms.CharField(
        max_length=30,
        required=True,
        label="Phone Number",
        widget=forms.TextInput(attrs={"placeholder": "+91 98765 43210"}),
    )
    email = forms.EmailField(
        required=True,
        label="Email Address",
        widget=forms.EmailInput(attrs={"placeholder": "teacher@prestigepublic.edu"}),
    )
    department = forms.CharField(
        max_length=120,
        required=False,
        label="Department / Subject",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Mathematics"}),
    )
    designation = forms.CharField(
        max_length=120,
        required=False,
        label="Designation",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Senior Lecturer"}),
    )
    photo = forms.ImageField(
        required=False,
        label="Profile Photo",
    )

    @transaction.atomic
    def save(self):
        first_name, last_name = split_full_name(self.cleaned_data["full_name"])
        username = generate_serial_username("pres@tch")
        otp = generate_one_time_password(8)
        user = User.objects.create_user(
            username=username,
            password=otp,
            first_name=first_name,
            last_name=last_name,
            email=self.cleaned_data["email"].strip(),
        )
        profile = get_or_create_profile(user)
        profile.role = UserProfile.ROLE_TEACHER
        profile.phone = self.cleaned_data["phone"].strip()
        profile.department = self.cleaned_data.get("department", "").strip()
        profile.designation = self.cleaned_data.get("designation", "").strip()
        if self.cleaned_data.get("photo"):
            profile.photo = self.cleaned_data["photo"]
        profile.must_change_password = True
        profile.save()
        self.generated_password = otp
        return user


class PrincipalProfileEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=False, label="Last Name")
    email = forms.EmailField(required=False, label="Email Address")

    class Meta:
        model = UserProfile
        fields = (
            "phone",
            "tenure_start_year",
            "tenure_end_year",
            "is_current_principal",
            "photo",
            "is_active_profile",
        )
        labels = {
            "phone": "Phone Number",
            "tenure_start_year": "Tenure Start Year",
            "tenure_end_year": "Tenure End Year",
            "is_current_principal": "Currently Serving Principal (Present)",
            "photo": "Profile Photo",
            "is_active_profile": "Active Account",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user_id:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["email"].initial = self.instance.user.email

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("tenure_start_year")
        end = cleaned.get("tenure_end_year")
        if start and end and end < start:
            self.add_error("tenure_end_year", "End year cannot be earlier than start year.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        user.email = self.cleaned_data["email"].strip()
        user.is_active = bool(profile.is_active_profile)
        if profile.is_current_principal:
            profile.tenure_end_year = None
            UserProfile.objects.filter(
                role=UserProfile.ROLE_PRINCIPAL,
                is_current_principal=True,
            ).exclude(pk=profile.pk).update(is_current_principal=False)
        if commit:
            user.save(update_fields=["first_name", "last_name", "email", "is_active"])
            profile.save()
        return profile


class AlumniCreateForm(forms.Form):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        label="First Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Riya"}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        label="Last Name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Menon"}),
    )
    batch = forms.CharField(
        max_length=40,
        required=True,
        label="Batch / Pass-out Year",
        widget=forms.TextInput(attrs={"placeholder": "e.g. 2019"}),
    )
    phone = forms.CharField(
        max_length=30,
        required=True,
        label="Phone Number",
        widget=forms.TextInput(attrs={"placeholder": "+91 98765 43210"}),
    )
    email = forms.EmailField(
        required=True,
        label="Email Address",
        widget=forms.EmailInput(attrs={"placeholder": "alumni@example.com"}),
    )
    job = forms.CharField(
        max_length=120,
        required=False,
        label="Job / Profession",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Software Engineer"}),
    )
    work_place = forms.CharField(
        max_length=140,
        required=False,
        label="Work Place / Company",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Google India, Bengaluru"}),
    )
    photo = forms.ImageField(
        required=False,
        label="Profile Photo",
    )

    @transaction.atomic
    def save(self):
        batch_val = self.cleaned_data["batch"].strip()
        batch_digits = "".join(ch for ch in batch_val if ch.isdigit())[:4] or "0000"
        username = generate_serial_username(f"pres{batch_digits}@")
        otp = generate_one_time_password(8)
        user = User.objects.create_user(
            username=username,
            password=otp,
            first_name=self.cleaned_data["first_name"].strip(),
            last_name=self.cleaned_data["last_name"].strip(),
            email=self.cleaned_data["email"].strip(),
        )
        profile = get_or_create_profile(user)
        profile.role = UserProfile.ROLE_ALUMNI
        profile.phone = self.cleaned_data["phone"].strip()
        profile.batch = batch_val
        profile.job = self.cleaned_data.get("job", "").strip()
        profile.work_place = self.cleaned_data.get("work_place", "").strip()
        if self.cleaned_data.get("photo"):
            profile.photo = self.cleaned_data["photo"]
        profile.must_change_password = True
        profile.save()
        self.generated_password = otp
        return user


class PrincipalProfileEditForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True, label="First Name")
    last_name = forms.CharField(max_length=150, required=False, label="Last Name")
    email = forms.EmailField(required=False, label="Email Address")

    class Meta:
        model = UserProfile
        fields = (
            "phone",
            "tenure_start_year",
            "tenure_end_year",
            "is_current_principal",
            "photo",
            "is_active_profile",
        )
        labels = {
            "phone": "Phone Number",
            "tenure_start_year": "Tenure Start Year",
            "tenure_end_year": "Tenure End Year",
            "is_current_principal": "Currently Serving Principal (Present)",
            "photo": "Profile Photo",
            "is_active_profile": "Active Account",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user_id:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["email"].initial = self.instance.user.email

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("tenure_start_year")
        end = cleaned.get("tenure_end_year")
        if start and end and end < start:
            self.add_error("tenure_end_year", "End year cannot be earlier than start year.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        user.email = self.cleaned_data["email"].strip()
        user.is_active = bool(profile.is_active_profile)
        if profile.is_current_principal:
            profile.tenure_end_year = None
            UserProfile.objects.filter(
                role=UserProfile.ROLE_PRINCIPAL,
                is_current_principal=True,
            ).exclude(pk=profile.pk).update(is_current_principal=False)
        if commit:
            user.save(update_fields=["first_name", "last_name", "email", "is_active"])
            profile.save()
        return profile


class BulkAccountUploadForm(forms.Form):
    excel_file = forms.FileField(
        label="Excel File (.xlsx)",
        widget=forms.ClearableFileInput(attrs={"accept": ".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}),
    )

    def clean_excel_file(self):
        uploaded = self.cleaned_data["excel_file"]
        name = (uploaded.name or "").lower()
        if not name.endswith(".xlsx"):
            raise forms.ValidationError("Please upload a valid .xlsx Excel file.")
        return uploaded


class AdminAlumniProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)

    class Meta:
        model = UserProfile
        fields = ("first_name", "last_name", "email", "phone", "batch", "job", "work_place", "alumni_id")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["email"].initial = self.instance.user.email

    def clean_alumni_id(self):
        value = (self.cleaned_data.get("alumni_id") or "").strip().upper()
        return value or None

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if commit:
            user = profile.user
            user.first_name = self.cleaned_data["first_name"]
            user.last_name = self.cleaned_data["last_name"]
            user.email = self.cleaned_data["email"]
            user.save(update_fields=["first_name", "last_name", "email"])
        return profile


class NotificationPreferenceForm(forms.ModelForm):
    class Meta:
        model = NotificationPreference
        fields = ("announcements_enabled", "events_enabled", "social_enabled", "jobs_enabled", "fundraising_enabled")
        labels = {
            "announcements_enabled": "School announcements",
            "events_enabled": "Events and reunions",
            "social_enabled": "Social activity",
            "jobs_enabled": "Jobs and opportunities",
            "fundraising_enabled": "Fundraising and sponsorship",
        }


class AdminBroadcastForm(forms.Form):
    subject = forms.CharField(max_length=180)
    message = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=5000)
    scope = forms.ChoiceField(choices=(
        ("all", "All alumni"), ("batch", "Selected batch"), ("selected", "Selected alumni"),
    ))
    batch = forms.CharField(max_length=60, required=False)
    recipient_ids = forms.CharField(required=False, help_text="Comma-separated alumni user IDs for selected alumni.")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("scope") == "batch" and not cleaned.get("batch", "").strip():
            self.add_error("batch", "Enter a batch for batch messaging.")
        if cleaned.get("scope") == "selected" and not cleaned.get("recipient_ids", "").strip():
            self.add_error("recipient_ids", "Select at least one alumni recipient.")
        return cleaned

class TeacherProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(required=False)
    active = forms.BooleanField(required=False, initial=True)

    class Meta:
        model = UserProfile
        fields = ("first_name", "last_name", "email", "phone", "department", "designation", "photo", "is_active_profile")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["first_name"].initial = self.instance.user.first_name
            self.fields["last_name"].initial = self.instance.user.last_name
            self.fields["email"].initial = self.instance.user.email
            self.fields["active"].initial = self.instance.is_active_profile

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if commit:
            user = profile.user
            user.first_name = self.cleaned_data["first_name"]
            user.last_name = self.cleaned_data["last_name"]
            user.email = self.cleaned_data["email"]
            user.save(update_fields=["first_name", "last_name", "email"])
        return profile


class AlumniBatchForm(forms.ModelForm):
    class Meta:
        model = AlumniBatch
        fields = ("name", "pass_out_year", "description")


class AlumniInvitationForm(forms.ModelForm):
    class Meta:
        model = AlumniInvitation
        fields = ("full_name", "email", "pass_out_year")


class SchoolAnnouncementForm(forms.ModelForm):
    class Meta:
        model = SchoolAnnouncement
        fields = ("title", "description", "attachment", "publication_date", "is_pinned")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "publication_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_attachment(self):
        file = self.cleaned_data.get("attachment")
        if file and file.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Attachments must be 10 MB or smaller.")
        return file


class SchoolPublicationForm(forms.ModelForm):
    class Meta:
        model = SchoolPublication
        fields = ("title", "description", "publication_type", "publication_year", "publication_date", "file")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "publication_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if not file:
            if self.instance and self.instance.pk and self.instance.file:
                return self.instance.file
            raise forms.ValidationError("Please select a news or magazine file.")
        if not hasattr(file, "content_type"):
            return file
        if file.size > 25 * 1024 * 1024:
            raise forms.ValidationError("Publications must be 25 MB or smaller.")
        allowed = ("application/pdf", "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        if getattr(file, "content_type", "") not in allowed:
            raise forms.ValidationError("Use PDF, DOC, or DOCX publications.")
        return file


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
            "description": "Event Description",
        }
        help_texts = {
            "poster": "JPG, PNG, WEBP, or GIF. Maximum 5 MB.",
        }

    def clean_title(self):
        title = (self.cleaned_data.get("title") or "").strip()
        if not title:
            raise forms.ValidationError("Please enter an event title.")
        return title

    def clean_poster(self):
        poster = self.cleaned_data.get("poster")
        if not poster or not hasattr(poster, "content_type"):
            return poster
        content_type = getattr(poster, "content_type", None)
        if content_type:
            allowed = {"image/jpeg", "image/png", "image/webp", "image/gif"}
            if content_type not in allowed:
                raise forms.ValidationError("Upload a JPG, PNG, WEBP, or GIF poster.")
            if getattr(poster, "size", 0) > 5 * 1024 * 1024:
                raise forms.ValidationError("Poster must be 5 MB or smaller.")
        try:
            image = Image.open(poster)
            if image.format not in {"JPEG", "PNG", "WEBP", "GIF"}:
                raise forms.ValidationError("Upload a JPG, PNG, WEBP, or GIF poster.")
            image.verify()
            poster.seek(0)
        except (UnidentifiedImageError, OSError, ValueError):
            raise forms.ValidationError("The uploaded file is not a valid image.")
        return poster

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
    venue = forms.CharField(
        max_length=200,
        required=True,
        label="Venue",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Main Auditorium"}),
    )
    organizer = forms.CharField(
        max_length=160,
        required=True,
        label="Event Organizer",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Prestige Alumni Association"}),
    )
    end_time = forms.TimeField(
        required=True,
        label="Ending Time",
        widget=forms.TimeInput(attrs={"type": "time"}),
    )
    event_time = forms.TimeField(
        required=True,
        label="Starting Time",
        widget=forms.TimeInput(attrs={"type": "time"}),
    )

    class Meta(BaseEventForm.Meta):
        fields = (
            "title",
            "description",
            "poster",
            "event_date",
            "event_time",
            "end_time",
            "venue",
            "location",
            "organizer",
        )
        labels = {
            **BaseEventForm.Meta.labels,
            "event_time": "Starting Time",
            "end_time": "Ending Time",
            "location": "Location",
            "organizer": "Event Organizer",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["location"].label = "Location"
        self.fields["location"].widget.attrs["placeholder"] = "e.g. Prestige Public School Campus, Indore"
        self.fields["event_time"].label = "Starting Time"
        self.fields["end_time"].label = "Ending Time"
        self.fields["organizer"].label = "Event Organizer"

    def clean_location(self):
        location = (self.cleaned_data.get("location") or "").strip()
        if not location:
            raise forms.ValidationError("Please specify the event location.")
        return location


class FundraisingEventForm(forms.ModelForm):
    fundraising_purpose = forms.CharField(
        max_length=200,
        required=True,
        label="Purpose",
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. Sponsorship for Annual Science Expo or Campus Fund"}
        ),
    )
    fundraising_goal = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=True,
        min_value=1,
        label="Amount Required (₹)",
        widget=forms.NumberInput(attrs={"placeholder": "e.g. 50000", "step": "0.01"}),
    )
    fundraising_collected = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        min_value=0,
        initial=0,
        label="Amount Collected (₹)",
        widget=forms.NumberInput(attrs={"placeholder": "e.g. 0", "step": "0.01"}),
    )
    payment_qr_code = forms.ImageField(
        required=False,
        label="Payment QR Code",
        widget=forms.ClearableFileInput(attrs={"accept": "image/*"}),
        help_text="Upload the UPI/bank payment QR code image for contributions.",
    )

    class Meta:
        model = Event
        fields = (
            "title",
            "fundraising_purpose",
            "fundraising_goal",
            "fundraising_collected",
            "payment_qr_code",
        )
        labels = {
            "title": "Fundraising Title",
        }
        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Annual Science & Innovation Expo Sponsorship"}
            ),
        }

    def clean_fundraising_collected(self):
        return self.cleaned_data.get("fundraising_collected") or 0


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
        if image:
            if image.size > 10 * 1024 * 1024:
                self.add_error("image", "Image files must be 10 MB or smaller.")
            if getattr(image, "content_type", "") not in ("image/jpeg", "image/png", "image/webp"):
                self.add_error("image", "Use a JPEG, PNG, or WebP image.")
        if video:
            if video.size > 100 * 1024 * 1024:
                self.add_error("video", "Video files must be 100 MB or smaller.")
            if getattr(video, "content_type", "") not in ("video/mp4", "video/webm", "video/quicktime"):
                self.add_error("video", "Use an MP4, WebM, or MOV video.")

        if post_type == ReelPost.TYPE_REEL and not video:
            self.add_error("video", "Please select a video file for a Reel.")
        if post_type == ReelPost.TYPE_POST and not image and not caption:
            self.add_error("caption", "Please add a photo or write a caption for a Post.")
        return cleaned


class MemoryForm(forms.ModelForm):
    class Meta:
        model = Memory
        fields = ("image", "batch", "description")
        widgets = {
            "image": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "batch": forms.TextInput(
                attrs={
                    "placeholder": "e.g., Batch of 2018 or Class of 2020 (Optional)",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Write a description or story for this memory...",
                }
            ),
        }
        labels = {
            "image": "Photo",
            "batch": "Batch",
            "description": "Description",
        }


class JobPostForm(forms.ModelForm):
    category = forms.ChoiceField(
        choices=JobPost.CATEGORY_CHOICES,
        required=False,
        initial="other",
    )

    class Meta:
        model = JobPost
        fields = (
            "title", "company", "job_type", "category", "location", "salary_range",
            "caption", "requirements", "application_deadline", "duration",
        )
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
            "requirements": forms.Textarea(attrs={"rows": 3}),
            "application_deadline": forms.DateInput(attrs={"type": "date"}),
        }
        labels = {
            "title": "Job Title",
            "company": "Company Name",
            "job_type": "Job Type",
            "location": "Location (Optional)",
            "caption": "Job Details",
        }

    def clean_category(self):
        return self.cleaned_data.get("category") or "other"

    def clean_title(self):
        title = (self.cleaned_data.get("title") or "").strip()
        if not title:
            raise forms.ValidationError("Please enter a job title.")
        return title

    def clean_company(self):
        company = (self.cleaned_data.get("company") or "").strip()
        if not company:
            raise forms.ValidationError("Please enter a company name.")
        return company

    def clean_application_deadline(self):
        deadline = self.cleaned_data.get("application_deadline")
        if deadline and deadline < timezone.now().date():
            raise forms.ValidationError("Application deadline cannot be in the past.")
        return deadline


class JobApplicationForm(forms.ModelForm):
    class Meta:
        model = JobApplication
        fields = ("resume", "cover_letter")
        widgets = {"cover_letter": forms.Textarea(attrs={"rows": 5})}

    def clean_resume(self):
        file = self.cleaned_data.get("resume")
        if not file:
            raise forms.ValidationError("Please upload a resume or CV.")
        if file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("CV files must be 5 MB or smaller.")
        allowed = ("application/pdf", "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        if getattr(file, "content_type", "") not in allowed:
            raise forms.ValidationError("Upload a PDF, DOC, or DOCX resume.")
        return file


class AlumniBusinessForm(forms.ModelForm):
    class Meta:
        model = AlumniBusiness
        fields = ("name", "category", "description", "website", "contact", "location", "logo")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and getattr(logo, "size", 0) > 3 * 1024 * 1024:
            raise forms.ValidationError("Business logos must be 3 MB or smaller.")
        return logo


class SponsorshipOpportunityForm(forms.ModelForm):
    class Meta:
        model = SponsorshipOpportunity
        fields = ("title", "event", "description", "level", "target_amount")


class SponsorshipRequestForm(forms.ModelForm):
    class Meta:
        model = SponsorshipRequest
        fields = ("sponsor_name", "commitment_amount", "message")
        widgets = {"message": forms.Textarea(attrs={"rows": 3})}

    def clean_commitment_amount(self):
        amount = self.cleaned_data["commitment_amount"]
        if amount <= 0:
            raise forms.ValidationError("Commitment amount must be greater than zero.")
        return amount


class FundraisingCampaignForm(forms.ModelForm):
    class Meta:
        model = FundraisingCampaign
        fields = ("title", "description", "purpose", "target_amount", "deadline", "image")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "deadline": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_target_amount(self):
        amount = self.cleaned_data["target_amount"]
        if amount <= 0:
            raise forms.ValidationError("Fundraising target must be greater than zero.")
        return amount


class DonationForm(forms.Form):
    amount = forms.DecimalField(min_value=1, decimal_places=2, max_digits=12)


class CharityCampaignForm(forms.ModelForm):
    class Meta:
        model = CharityCampaign
        fields = ("title", "purpose", "description", "target_amount", "deadline", "image")
        widgets = {
            "purpose": forms.Textarea(attrs={"rows": 3}),
            "description": forms.Textarea(attrs={"rows": 3}),
            "deadline": forms.DateInput(attrs={"type": "date"}),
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
