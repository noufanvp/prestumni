from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("portal", "0014_phase7_social_story_save_follow"),
    ]

    operations = [
        migrations.AddField(model_name="userprofile", name="alumni_id", field=models.CharField(blank=True, max_length=30, null=True, unique=True)),
        migrations.AddField(model_name="userprofile", name="department", field=models.CharField(blank=True, max_length=120)),
        migrations.AddField(model_name="userprofile", name="designation", field=models.CharField(blank=True, max_length=120)),
        migrations.AddField(model_name="userprofile", name="is_active_profile", field=models.BooleanField(default=True)),
        migrations.AddField(model_name="userprofile", name="photo", field=models.ImageField(blank=True, null=True, upload_to="profile_photos/")),
        migrations.AddField(model_name="userprofile", name="verification_document", field=models.FileField(blank=True, null=True, upload_to="verification_documents/")),
        migrations.AddField(model_name="userprofile", name="verification_rejection_reason", field=models.CharField(blank=True, max_length=500)),
        migrations.AddField(model_name="userprofile", name="verification_status", field=models.CharField(choices=[("pending", "Pending"), ("verified", "Verified"), ("rejected", "Rejected")], default="pending", max_length=20)),
        migrations.AddField(model_name="userprofile", name="verification_submitted_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.CreateModel(
            name="AlumniBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("pass_out_year", models.CharField(max_length=30)),
                ("description", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-pass_out_year", "name"]},
        ),
        migrations.CreateModel(
            name="VerificationHistory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(max_length=20)),
                ("reason", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("acted_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="verification_actions", to=settings.AUTH_USER_MODEL)),
                ("profile", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="verification_history", to="portal.userprofile")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="AlumniInvitation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("full_name", models.CharField(max_length=180)),
                ("email", models.EmailField(blank=True, max_length=254)),
                ("pass_out_year", models.CharField(max_length=30)),
                ("code", models.CharField(max_length=64, unique=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("accepted", "Accepted"), ("revoked", "Revoked")], default="pending", max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("accepted_by", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="alumni_invitation", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_invitations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"], "unique_together": {("full_name", "email", "pass_out_year")}},
        ),
        migrations.CreateModel(
            name="SchoolAnnouncement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("description", models.TextField()),
                ("attachment", models.FileField(blank=True, null=True, upload_to="administration/announcements/")),
                ("publication_date", models.DateField(default=django.utils.timezone.now)),
                ("is_pinned", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("author", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="school_announcements", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-is_pinned", "-publication_date", "-created_at"]},
        ),
        migrations.CreateModel(
            name="SchoolPublication",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("description", models.TextField(blank=True)),
                ("publication_type", models.CharField(choices=[("news", "School News"), ("magazine", "Magazine")], max_length=20)),
                ("publication_year", models.CharField(max_length=20)),
                ("publication_date", models.DateField(default=django.utils.timezone.now)),
                ("file", models.FileField(upload_to="administration/publications/")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("author", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="school_publications", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-publication_year", "-publication_date", "-created_at"]},
        ),
        migrations.CreateModel(
            name="AdminActivity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=80)),
                ("description", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="admin_activities", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
