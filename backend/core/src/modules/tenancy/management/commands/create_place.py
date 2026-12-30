from getpass import getpass
from uuid import UUID

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError, CommandParser

from api.provision import create_place
from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import verify
from core.src.modules.tenancy.infrastructure.setup import Conflict


class Command(BaseCommand):
    help = "Provision a tenant for an existing MFA-enrolled owner."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--operator", required=True)
        parser.add_argument("--owner-id", required=True, type=int)
        parser.add_argument("--request-id", required=True, type=UUID)
        parser.add_argument("--name", required=True)

    def handle(self, *args: object, **options: object) -> str:
        username = str(options["operator"])
        key = options["request_id"]
        owner = options["owner_id"]
        if not isinstance(key, UUID) or key.version != 4 or not isinstance(owner, int):
            raise CommandError("Use a UUIDv4 request ID and numeric owner ID.")
        if not allow_attempt(username, "local-provision"):
            raise CommandError("Retry later.")
        user = authenticate(username=username, password=getpass("Operator password: "))
        if not user or (
            settings.PLATFORM_MFA
            and not verify(user.pk, getpass("Authenticator code: "))
        ):
            raise CommandError("Authentication failed.")
        try:
            return str(create_place(user.pk, owner, key, str(options["name"])))
        except (ValueError, PermissionDenied, Conflict) as exc:
            raise CommandError(
                "Check scope, owner enrollment, name and request ID."
            ) from exc
