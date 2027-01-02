import json
import os
import secrets
import time
from argparse import ArgumentParser
from http.client import HTTPException
from uuid import UUID

from cryptography.fernet import InvalidToken
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, close_old_connections

from worker.hybrid import PATH, advance
from worker.replicate import RemoteError, deliver


class Command(BaseCommand):
    help = "Check the operator's hybrid upgrade and resume a locally approved initial upload"

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--once", action="store_true")

    def handle(self, *args: object, **options: object) -> None:
        try:
            config = json.loads(os.environ["CAFE_HYBRID_TARGET"])
            tenant, trial, grant = (
                UUID(config[k]) for k in ("tenant", "trial", "grant")
            )
            endpoint = config["endpoint"]
            key = os.environ["CAFE_HYBRID_KEY"]
        except (KeyError, TypeError, ValueError) as exc:
            raise CommandError("Missing hybrid provisioning") from exc
        failures = 0
        while True:
            close_old_connections()
            try:
                state = advance(
                    tenant,
                    trial,
                    grant,
                    key,
                    lambda body: deliver(endpoint, key, body, path=PATH),
                )
                failures = 0
            except (
                RemoteError,
                InvalidToken,
                OSError,
                HTTPException,
                PermissionDenied,
                DatabaseError,
                ValueError,
                TypeError,
                KeyError,
            ):
                failures = min(6, failures + 1)
                state = "retry"
            if options["once"]:
                if state == "retry":
                    raise CommandError(state)
                self.stdout.write(state)
                return
            if state == "done":
                return
            if state != "uploading":
                time.sleep(
                    3 * 2**failures + secrets.randbelow(3)
                    if failures
                    else (15 if state == "offline" else 4)
                )
