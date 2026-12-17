from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("portal", "0016_phase9_jobs_business_fundraising")]
    operations = [
        migrations.CreateModel(
            name="NotificationPreference",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("announcements_enabled", models.BooleanField(default=True)),
                ("events_enabled", models.BooleanField(default=True)),
                ("social_enabled", models.BooleanField(default=True)),
                ("jobs_enabled", models.BooleanField(default=True)),
                ("fundraising_enabled", models.BooleanField(default=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="notification_preferences", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="AdminBroadcast",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("subject", models.CharField(max_length=180)),
                ("message", models.TextField()),
                ("scope", models.CharField(choices=[("all", "All alumni"), ("batch", "Selected batch"), ("selected", "Selected alumni")], max_length=20)),
                ("batch", models.CharField(blank=True, max_length=60)),
                ("recipient_count", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("sender", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="admin_broadcasts", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(choices=[("reminder", "Event Reminder"), ("announcement", "Event Announcement"), ("schedule_update", "Schedule Update"), ("new_event", "New Event"), ("checkin", "Reunion Check-In"), ("post_like", "Post Like"), ("post_comment", "Post Comment"), ("post_follow", "New Follower"), ("reel_interaction", "Reel Interaction"), ("job_application", "New Job Application"), ("application_status", "Application Status"), ("job_approval", "Job Listing Approval"), ("business_approval", "Business Listing Approval"), ("sponsorship", "Sponsorship Update"), ("campaign", "Campaign Update"), ("volunteer", "Volunteer Registration"), ("admin_message", "Administrator Message"), ("new_alumni", "New Alumni Member")], default="reminder", max_length=30),
        ),
    ]
