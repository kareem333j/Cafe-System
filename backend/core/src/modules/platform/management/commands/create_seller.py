from base64 import b32encode
from getpass import getpass

from django.conf import settings
from django.contrib.auth.models import Permission, User
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import IntegrityError, transaction
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.src.modules.identity.domain.customer import password as check_password


def prompt_password() -> str:
    try:
        password = check_password(getpass("New password (at least 8 characters): "))
    except ValueError as exc:
        raise CommandError("Use 8 to 128 printable characters.") from exc
    if getpass("Confirm password: ") != password:
        raise CommandError("Passwords do not match.")
    return password


class Command(BaseCommand):
    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Reset a dedicated seller password from this trusted server console.",
        )

    def reset(self) -> None:
        username = input("Existing operator username: ").strip().lower()
        password = prompt_password()
        with transaction.atomic(durable=True):
            user = (
                User.objects.select_for_update()
                .filter(
                    username=username,
                    is_active=True,
                    is_superuser=False,
                    is_staff=False,
                )
                .first()
            )
            if (
                not user
                or not user.user_permissions.filter(
                    content_type__app_label="platform", codename="manage_subscriptions"
                ).exists()
            ):
                raise CommandError("No eligible platform operator.")
            if user.check_password(password):
                raise CommandError("Choose a different password.")
            user.set_password(password)
            user.save(update_fields=["password"])
        self.stdout.write("Password changed. Sign in again at /control/.")

    help = (
        "Enroll a new dedicated platform operator from a trusted interactive console."
    )

    def handle(self, *args: object, **options: object) -> None:
        if not self.stdout.isatty():
            raise CommandError("Use a private interactive console without redirection.")
        if options["reset"]:
            self.reset()
            return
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
        user.set_password(prompt_password())
        device = None
        if settings.PLATFORM_MFA:
            device = TOTPDevice(user=user, name="Custom Cafe", confirmed=True)
            self.stdout.write(
                "Add this private TOTP secret to your authenticator (SHA1, 6 digits, 30 seconds). Do not share it."
            )
            self.stdout.write(b32encode(device.bin_key).decode("ascii"))
            token = getpass("Current authenticator code: ")
        try:
            with transaction.atomic(durable=True):
                user.save(force_insert=True)
                if device is not None:
                    device.user = user
                    device.save()
                    if (
                        not token.isascii()
                        or not token.isdecimal()
                        or len(token) != 6
                        or not device.verify_token(token)
                    ):
                        raise CommandError(
                            "Verification failed. No account was created."
                        )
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
            if settings.PLATFORM_MFA
            else "Operator enrolled. Sign in at /control/."
        )
