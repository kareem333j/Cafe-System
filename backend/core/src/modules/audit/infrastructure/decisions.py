from uuid import UUID

from ..models import AccessDecision


def record(user_id: int, tenant_id: UUID, branch_id: UUID, allowed: bool) -> None:
    AccessDecision.objects.create(
        user_id=user_id, tenant_id=tenant_id, branch_id=branch_id, allowed=allowed
    )
