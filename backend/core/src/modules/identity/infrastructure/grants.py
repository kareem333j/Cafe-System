from uuid import UUID

from ..models import BranchAccess


def may_read(user_id: int, tenant_id: UUID, branch_id: UUID) -> bool:
    return (
        BranchAccess.objects.select_for_update()
        .filter(
            user_id=user_id,
            user__is_active=True,
            tenant_id=tenant_id,
            branch_id=branch_id,
            active=True,
            can_read=True,
        )
        .exists()
    )
