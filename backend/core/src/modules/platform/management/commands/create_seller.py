from base64 import b32encode
from getpass import getpass

from django.contrib.auth.models import Permission, User
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = (
        "Enroll a new dedicated platform operator from a trusted interactive console."
    )

    def handle(self, *args: object, **options: object) -> None:
        if not self.stdout.isatty():
            raise CommandError("Use a private interactive console without redirection.")
        username = input("New operator username: ").strip().lower()
        user = User(username=username)
        user.set_unusable_password()
        if (
            not username
            or len(username) > 64
            or User.objects.filter(username__iexact=username).exists()
        ):
            raise CommandError("Choose a new username.")
        from django.core.exceptions import ValidationError

        try:
            user.full_clean()
        except ValidationError as exc:
            raise CommandError("Invalid operator username.") from exc
        password = getpass("New password (at least 14 characters): ")
        if (
            len(password) < 14
            or len(password) > 128
            or not password.strip()
            or password.isdecimal()
            or username in password.casefold()
            or getpass("Confirm password: ") != password
        ):
            raise CommandError("Invalid or mismatched password.")
        user.set_password(password)
        device = TOTPDevice(user=user, name="Custom Cafe", confirmed=True)
        self.stdout.write(
            "Add this private TOTP secret to your authenticator (SHA1, 6 digits, 30 seconds). Do not share it."
        )
        self.stdout.write(b32encode(device.bin_key).decode("ascii"))
        token = getpass("Current authenticator code: ")
        try:
            with transaction.atomic(durable=True):
                user.save(force_insert=True)
                device.user = user
                device.save()
                if (
                    not token.isascii()
                    or not token.isdecimal()
                    or len(token) != 6
                    or not device.verify_token(token)
                ):
                    raise CommandError("Verification failed. No account was created.")
                permissions = list(
                    Permission.objects.filter(
                        content_type__app_label="platform",
                        codename__in=["manage_subscriptions", "add_activationtrial"],
                    )
                )
                if len(permissions) != 2:
                    raise CommandError(
                        "Apply the platform migrations before enrollment."
                    )
                user.user_permissions.add(*permissions)
        except IntegrityError as exc:
            raise CommandError("Choose a new username.") from exc
        self.stdout.write(
            "Operator enrolled. Use the next authenticator code at /control/."
        )
