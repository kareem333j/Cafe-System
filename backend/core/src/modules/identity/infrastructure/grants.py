from uuid import UUID

from ..models import BranchAccess


def may_read(user_id: int, tenant_id: UUID, branch_id: UUID) -> bool:
    return (
        BranchAccess.objects.select_for_update()
        .filter(
            user_id=user_id,
            user__is_active=True,
            user__is_staff=False,
            user__is_superuser=False,
            tenant_id=tenant_id,
            branch_id=branch_id,
            active=True,
            tenant__suspended=False,
            can_read=True,
        )
        .exists()
    )


def staff_choices(
    user_id: int, branch_id: UUID | None = None
) -> list[tuple[UUID, UUID]]:
    grants = BranchAccess.objects.select_for_update(of=("self", "user")).filter(
        user_id=user_id,
        user__is_active=True,
        user__is_staff=False,
        user__is_superuser=False,
        active=True,
        tenant__suspended=False,
        can_read=True,
    )
    if branch_id is not None:
        grants = grants.filter(branch_id=branch_id)
    return [
        (g.tenant_id, g.branch_id)
        for g in grants.select_related("user").order_by("branch_id")
    ]


def may_receive(user: int, tenant: UUID, branch: UUID) -> bool:
    return (
        may_read(user, tenant, branch)
        and BranchAccess.objects.filter(
            user_id=user, tenant_id=tenant, branch_id=branch, can_receive_orders=True
        ).exists()
    )


def workstations(user: int, tenant: UUID, branch: UUID) -> list[str]:
    if not may_read(user, tenant, branch):
        return []
    grant = BranchAccess.objects.get(user_id=user, tenant_id=tenant, branch_id=branch)
    return permitted_stations(grant)


def permitted_stations(grant: BranchAccess) -> list[str]:
    flags = {
        "bar": grant.can_prepare_bar,
        "kitchen": grant.can_prepare_kitchen,
        "handoff": grant.can_handoff,
    }
    return [name for name, enabled in flags.items() if enabled]
