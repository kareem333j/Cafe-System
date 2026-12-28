from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from ..models import Branch
from .scope import bind_branch


def lookup(tenant_id: UUID, branch_id: UUID) -> str | None:
    bind_branch(tenant_id, branch_id)
    branch = Branch.objects.filter(tenant_id=tenant_id, pk=branch_id).first()
    return branch.name if branch else None


def describe(tenant_id: UUID, branch_id: UUID) -> dict[str, str]:
    bind_branch(tenant_id, branch_id)
    branch = Branch.objects.select_related("tenant").get(
        tenant_id=tenant_id, pk=branch_id
    )
    return {
        "branch_id": str(branch.pk),
        "name": branch.name,
        "tenant": branch.tenant.name,
    }


def lock_catalog_branches(tenant: UUID, ids: set[UUID]) -> None:
    from django.core.exceptions import PermissionDenied

    for branch in sorted(ids):
        bind_branch(tenant, branch)
        if (
            not Branch.objects.select_for_update()
            .filter(tenant_id=tenant, pk=branch)
            .exists()
        ):
            raise PermissionDenied


def serving(tenant: UUID, branch: UUID, now: datetime) -> bool:
    place = Branch.objects.get(tenant_id=tenant, pk=branch)
    if not place.opens or not place.closes or not place.timezone:
        return False
    local = now.astimezone(ZoneInfo(place.timezone))
    day = local.date()
    clock = local.time()
    if place.opens > place.closes:
        if clock < place.closes:
            day -= timedelta(days=1)
        elif clock < place.opens:
            return False
    elif not place.opens <= clock < place.closes:
        return False
    return day.isoformat() not in place.closed_dates


def enabled_policy(tenant: UUID, branch: UUID) -> dict[str, object] | None:
    place = Branch.objects.get(tenant_id=tenant, pk=branch)
    policy = place.order_policy
    if not isinstance(policy, dict) or policy.get("enabled") is not True:
        return None
    return dict(policy, revision=place.version)
