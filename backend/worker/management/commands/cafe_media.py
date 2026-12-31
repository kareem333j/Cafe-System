from argparse import ArgumentParser
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.src.modules.catalog.infrastructure.retention import candidates, reclaim
from core.src.modules.identity.infrastructure.management import live_grant
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from worker.snapshot import owner


class Command(BaseCommand):
    help = "Preview a batch of orphan uploads. Pass --apply only after a backup."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--grant", required=True, type=UUID)
        parser.add_argument("--branch", required=True, type=UUID)
        parser.add_argument("--days", type=int, default=30)
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args: object, **options: object) -> None:
        key, branch, days = options["grant"], options["branch"], options["days"]
        if (
            not isinstance(key, UUID)
            or not isinstance(branch, UUID)
            or not isinstance(days, int)
            or days < 30
        ):
            raise CommandError("Invalid maintenance scope or retention")
        with transaction.atomic():
            tenant = owner(key)
            bind_branch(tenant, branch)
            revision, ids = candidates(tenant, branch, days)
        if not options["apply"]:
            self.stdout.write(f"Eligible in this batch: {len(ids)}")
            return
        with transaction.atomic():
            grant = live_grant(key)
            if (
                not grant
                or not grant.owner
                or grant.tenant_id != tenant
                or grant.branch_id
            ):
                raise CommandError("Grant no longer valid")
            lock_catalog_branches(tenant, {branch})
            count = reclaim(tenant, branch, grant.user_id, revision, ids)
        self.stdout.write(f"Reclaimed: {count}")
