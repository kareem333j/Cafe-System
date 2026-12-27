from uuid import UUID

from django.db import transaction

from core.src.modules.audit.infrastructure.decisions import record
from core.src.modules.identity.infrastructure.grants import may_read
from core.src.modules.tenancy.application.read_branch import ReadBranch
from core.src.modules.tenancy.infrastructure.branches import lookup


@transaction.atomic(durable=True)
def read_branch(
    user_id: int, tenant_id: UUID, branch_id: UUID
) -> dict[str, str] | None:
    return ReadBranch(may_read, lookup, record)(user_id, tenant_id, branch_id)
