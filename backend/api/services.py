from uuid import UUID

from django.db import transaction

from core.src.modules.audit.infrastructure.decisions import record
from core.src.modules.identity.infrastructure.grants import may_read, staff_choices
from core.src.modules.tenancy.application.read_branch import ReadBranch
from core.src.modules.tenancy.infrastructure.branches import directory, lookup


@transaction.atomic(durable=True)
def read_branch(
    user_id: int, tenant_id: UUID, branch_id: UUID, selected: UUID
) -> dict[str, str] | None:
    if selected != branch_id:
        record(user_id, tenant_id, branch_id, False)
        return None
    return ReadBranch(may_read, lookup, record)(user_id, tenant_id, branch_id)


@transaction.atomic(durable=True)
def available_branches(user_id: int, owners_only: bool = False) -> list[dict[str, str]]:
    choices = staff_choices(user_id)
    if owners_only:
        from core.src.modules.identity.infrastructure.management import grants

        owned = {g.tenant_id for g in grants(user_id, "web_owner")}
        choices = [pair for pair in choices if pair[0] in owned]
    return directory(user_id, choices)


def choose_branch(user_id: int, branch_id: UUID) -> UUID | None:
    grants = staff_choices(user_id, branch_id)
    if not grants:
        return None
    tenant_id, _ = grants[0]
    record(user_id, tenant_id, branch_id, True)
    return tenant_id
