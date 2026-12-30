from getpass import getpass
from uuid import UUID

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import IntegrityError

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import verify
from core.src.modules.platform.infrastructure.activation import issue


class Command(BaseCommand):
    help = "Issue a non-production activation trial to an existing tenant."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--operator", required=True)
        parser.add_argument("--tenant", type=UUID, required=True)
        parser.add_argument("--request-id", type=UUID, required=True)
        parser.add_argument("--plan", choices=["standard", "pro"], required=True)
        parser.add_argument(
            "--mode", choices=["online", "offline", "hybrid"], required=True
        )

    def handle(self, *args: object, **options: object) -> None:
        if not self.stdout.isatty():
            raise CommandError(
                "Use an interactive terminal without output redirection."
            )
        name = str(options["operator"])
        tenant = options["tenant"]
        request_id = options["request_id"]
        if not isinstance(tenant, UUID) or not isinstance(request_id, UUID):
            raise CommandError("Invalid identifiers.")
        if not allow_attempt(name, "local-issue-trial"):
            raise CommandError("Retry later.")
        user = authenticate(username=name, password=getpass("Operator password: "))
        if not user or (
            settings.PLATFORM_MFA
            and not verify(user.pk, getpass("Authenticator code: "))
        ):
            raise CommandError("Authentication failed.")
        try:
            token = issue(
                user.pk, tenant, request_id, str(options["plan"]), str(options["mode"])
            )
        except (ValueError, IntegrityError, PermissionDenied) as exc:
            raise CommandError(
                "Check permission, tenant and unused request ID."
            ) from exc
        self.stdout.write(token)
