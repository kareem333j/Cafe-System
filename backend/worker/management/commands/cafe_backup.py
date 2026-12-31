import os
import re
import time
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from cryptography.exceptions import InvalidTag
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from worker.archive import encode, read_archive
from worker.snapshot import compare, create, owner, recover


def intact(path: Path, tenant: UUID, expected: str) -> bool:
    if path.is_symlink():
        return False
    digest = sha256()
    try:
        with path.open("rb") as stream:
            for record in read_archive(stream, tenant):
                digest.update(encode(record) + b"\n")
    except (ValueError, InvalidTag):
        return False
    return digest.hexdigest() == expected


def save(grant: UUID, folder: Path, keep: int) -> Path:
    tenant = owner(grant)
    root = folder / str(tenant)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=root, delete=False) as file:
        pending = Path(file.name)
    try:
        with pending.open("wb") as out:
            digest = create(grant, out)
            out.flush()
            os.fsync(out.fileno())
        dest = root / f"{time.time_ns()}-{digest}.cafebackup"
        versions = sorted(
            (
                v
                for v in root.glob("*.cafebackup")
                if re.fullmatch(r"[0-9]{19}-[0-9a-f]{64}", v.stem)
                and not v.is_symlink()
            ),
            reverse=True,
        )
        if (
            versions
            and versions[0].name.endswith("-" + digest + ".cafebackup")
            and intact(versions[0], tenant, digest)
        ):
            return versions[0]
        if not intact(pending, tenant, digest) or owner(grant) != tenant:
            raise ValueError("Snapshot verification failed")
        pending.replace(dest)
        if keep:
            # Keep at least the requested number of verified copies. Never prune
            # corrupt files, unknown formats, or archives from other tenants.
            retained = 1
            for old in versions:
                if not intact(old, tenant, old.stem.split("-")[1]):
                    continue
                if retained >= keep:
                    old.unlink()
                else:
                    retained += 1
        return dest
    finally:
        pending.unlink(missing_ok=True)


class Command(BaseCommand):
    help = "Back up one cafe, compare an archive, or recover an isolated database"

    def add_arguments(self, parser: ArgumentParser) -> None:
        modes = parser.add_mutually_exclusive_group(required=True)
        modes.add_argument("--folder", type=Path)
        modes.add_argument("--compare", type=Path)
        modes.add_argument("--recover", type=Path)
        parser.add_argument("--tenant", type=UUID)
        parser.add_argument("--grant", type=UUID)
        parser.add_argument("--every-hours", type=int, default=0)
        parser.add_argument("--keep", type=int, default=0)

    def handle(self, *args: object, **options: object) -> None:
        tenant, grant = options["tenant"], options["grant"]
        folder, source, target = (
            options["folder"],
            options["compare"],
            options["recover"],
        )
        hours, keep = options["every_hours"], options["keep"]
        if (
            not isinstance(hours, int)
            or not isinstance(keep, int)
            or hours < 0
            or keep < 0
            or keep == 1
        ):
            raise CommandError("Use zero for unlimited retention or keep at least two")
        try:
            if isinstance(target, Path) and isinstance(tenant, UUID):
                with target.open("rb") as inp:
                    self.stdout.write(f"Recovered {recover(tenant, inp)} records")
                return
            if not isinstance(grant, UUID):
                raise CommandError("An active owner grant is required")
            if isinstance(source, Path):
                with source.open("rb") as inp:
                    self.stdout.write(str(compare(grant, inp)))
                return
            if not isinstance(folder, Path):
                raise CommandError("Recovery requires an isolated target and tenant")
            while True:
                close_old_connections()
                save(grant, folder, keep)
                self.stdout.write("Snapshot verified or saved")
                if not hours:
                    return
                time.sleep(3600 * hours)
        except (OSError, ValueError, InvalidTag, PermissionDenied) as exc:
            raise CommandError("Cannot process this archive or owner scope") from exc
