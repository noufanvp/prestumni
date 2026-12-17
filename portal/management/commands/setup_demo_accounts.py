from getpass import getpass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import UserProfile, get_or_create_profile

User = get_user_model()

DEMO_ACCOUNTS = (
    {
        "username": "demo_alumni",
        "first_name": "Demo",
        "last_name": "Alumni",
        "role": UserProfile.ROLE_ALUMNI,
    },
    {
        "username": "demo_administration",
        "first_name": "Demo",
        "last_name": "Administrator",
        "role": UserProfile.ROLE_ADMINISTRATION,
    },
)


class Command(BaseCommand):
    help = "Create or prepare local demo login accounts (DEBUG mode only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-password",
            action="store_true",
            help="Prompt for and set a new password for both demo accounts.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo accounts can only be configured while DEBUG is enabled.")

        reset_password = options["reset_password"]
        existing = {
            account["username"]: User._default_manager.filter(
                username=account["username"]
            ).first()
            for account in DEMO_ACCOUNTS
        }
        inactive = [
            username
            for username, user in existing.items()
            if user is not None and not user.is_active
        ]
        if inactive:
            raise CommandError(
                "Inactive demo accounts were left unchanged: {}".format(", ".join(inactive))
            )

        password_targets = [
            account["username"]
            for account in DEMO_ACCOUNTS
            if reset_password
            or existing[account["username"]] is None
            or not existing[account["username"]].has_usable_password()
        ]
        password = None
        if password_targets:
            password = getpass("Password for demo accounts: ")
            confirmation = getpass("Confirm demo password: ")
            if not password or password != confirmation:
                raise CommandError("Passwords must be non-empty and match.")
            try:
                for username in password_targets:
                    validate_password(password, user=existing[username])
            except ValidationError as error:
                raise CommandError("; ".join(error.messages))

        with transaction.atomic():
            for account in DEMO_ACCOUNTS:
                user, created = User._default_manager.get_or_create(
                    username=account["username"],
                    defaults={
                        "first_name": account["first_name"],
                        "last_name": account["last_name"],
                    },
                )
                if user.username in password_targets:
                    user.set_password(password)
                    user.save(update_fields=["password"])

                profile = get_or_create_profile(user)
                if profile.role != account["role"]:
                    profile.role = account["role"]
                    profile.save(update_fields=["role"])

                action = "Created" if created else "Prepared"
                self.stdout.write(
                    "{} {} ({})".format(
                        action,
                        user.username,
                        profile.get_role_display(),
                    )
                )

        if not password_targets:
            self.stdout.write(
                "Existing usable passwords were preserved. Use --reset-password to change them."
            )
