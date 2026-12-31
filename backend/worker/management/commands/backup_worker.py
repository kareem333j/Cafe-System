"""Isolated server maintenance process, never a web request or socket handler."""

import time
from argparse import ArgumentParser
from pathlib import Path

from cryptography.exceptions import InvalidTag
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, close_old_connections

from core.src.modules.identity.models import ManagementGrant

from .cafe_backup import save


def sweep(folder: Path) -> tuple[int, int]:
    done = failed = 0
    owners = (
        ManagementGrant.objects.filter(
            owner=True,
            branch__isnull=True,
            active=True,
            user__is_active=True,
            tenant__suspended=False,
        )
        .order_by("tenant_id", "pk")
        .distinct("tenant_id")
        .values_list("tenant_id", "pk")
    )
    # Materialise only the IDs, so no server cursor survives across snapshots.
    for tenant, grant in list(owners):
        try:
            root = folder / str(tenant)
            if root.is_symlink():
                raise PermissionDenied
            due = root / ".last-success"
            if (
                due.is_file()
                and time.time() - due.stat().st_mtime < 86400
                and any(root.glob("*.cafebackup"))
            ):
                continue
            save(grant, folder, 2)
            if due.is_symlink():
                raise PermissionDenied
            due.touch(mode=0o600)
            done += 1
        except (PermissionDenied, ValueError, InvalidTag, OSError, DatabaseError):
            failed += 1
    return done, failed


class Command(BaseCommand):
    help = "Keep two verified server snapshots per cafe, without modifying customer downloads"

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--folder", required=True, type=Path)
        parser.add_argument("--once", action="store_true")

    def handle(self, *args: object, **options: object) -> None:
        folder = options["folder"]
        if not isinstance(folder, Path) or not folder.is_absolute():
            raise CommandError("Provide an absolute server vault path")
        while True:
            close_old_connections()
            try:
                done, failed = sweep(folder)
                self.stdout.write(
                    f"Server snapshots completed: {done}, failed: {failed}"
                )
                if failed and options["once"]:
                    raise CommandError("Incomplete backup sweep")
            except DatabaseError as error:
                if options["once"]:
                    raise CommandError("Server database unavailable") from error
                self.stderr.write("Server backup deferred")
            if options["once"]:
                return
            time.sleep(900)
