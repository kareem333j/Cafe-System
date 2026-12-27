from uuid import UUID

from django.db import transaction

from core.src.modules.catalog.infrastructure.worker import process
from core.src.modules.identity.infrastructure.management import live_grant, photo_grants
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import assigned_branches


def authorize(key: UUID, branch: UUID) -> tuple[UUID, int] | None:
    grant = live_grant(key)
    if not grant or (not grant.owner and grant.branch_id != branch):
        return None
    bind_branch(grant.tenant_id, branch)
    return grant.tenant_id, grant.user_id


def sweep() -> int:
    count = 0
    for key in photo_grants():
        with transaction.atomic():
            grant = live_grant(key)
            if not grant:
                continue
            branches = assigned_branches(grant.tenant_id, key, grant.branch_id)
        for branch in branches:
            count += int(process(key, branch, authorize))
    return count
