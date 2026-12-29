from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db import connection

from ..models import Branch
from .scope import bind_branch


def lookup(tenant_id: UUID, branch_id: UUID) -> str | None:
    bind_branch(tenant_id, branch_id)
    branch = (
        Branch.objects.only("name").filter(tenant_id=tenant_id, pk=branch_id).first()
    )
    return branch.name if branch else None


def describe(tenant_id: UUID, branch_id: UUID) -> dict[str, str]:
    bind_branch(tenant_id, branch_id)
    branch = (
        Branch.objects.select_related("tenant")
        .only("name", "tenant__name")
        .get(tenant_id=tenant_id, pk=branch_id)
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
    place = Branch.objects.only("opens", "closes", "timezone", "closed_dates").get(
        tenant_id=tenant, pk=branch
    )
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
    place = Branch.objects.only("order_policy", "version").get(
        tenant_id=tenant, pk=branch
    )
    policy = place.order_policy
    if not isinstance(policy, dict) or policy.get("enabled") is not True:
        return None
    return dict(policy, revision=place.version)


def directory(
    actor: int, memberships: list[tuple[UUID, UUID]], *, management: bool = False
) -> list[dict[str, str]]:
    """Project names only for exact, locked memberships in the caller's transaction."""
    if not memberships:
        return []
    if not connection.in_atomic_block:
        raise RuntimeError("Missing transaction")
    ids = [key for _, key in memberships]
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('cafe.directory_ids',%s,true),set_config('cafe.directory_staff',%s,true),set_config('cafe.directory_manager',%s,true)",
            [
                "{" + ",".join(map(str, ids)) + "}",
                "" if management else str(actor),
                str(actor) if management else "",
            ],
        )
        names = {
            (tenant, key): dict(branch_id=str(key), name=name, tenant=company)
            for tenant, key, name, company in Branch.objects.filter(
                pk__in=ids
            ).values_list("tenant_id", "pk", "name", "tenant__name")
        }
        cursor.execute(
            "SELECT set_config('cafe.directory_ids','',true),set_config('cafe.directory_staff','',true),set_config('cafe.directory_manager','',true)"
        )
    return [names[pair] for pair in memberships if pair in names]
