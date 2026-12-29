import json
from datetime import time
from hashlib import sha256
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied
from django.db import connection

from ..domain.operating import normalized
from ..models import Branch, SetupEvent, Tenant
from .scope import bind_branch


class Conflict(Exception):
    pass


def scope(tenant: UUID, grant: UUID, branch: UUID | None) -> None:
    if not connection.in_atomic_block:
        raise RuntimeError("Missing transaction")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('cafe.tenant',%s,true),set_config('cafe.grant',%s,true),set_config('cafe.owner_tenant',%s,true),set_config('cafe.branch',%s,true)",
            [
                str(tenant),
                str(grant),
                "" if branch else str(tenant),
                str(branch) if branch else "",
            ],
        )


def hm(value: time | None) -> str:
    return value.strftime("%H:%M") if value else ""


def snapshot(tenant: UUID, only: UUID | None) -> dict[str, object]:
    place = Tenant.objects.get(pk=tenant)
    rows = Branch.objects.defer("receipt_logo", "receipt_template").filter(
        tenant_id=tenant
    )
    if only:
        rows = rows.filter(pk=only)
    return {
        "name": place.name,
        "version": place.version,
        "owner": only is None,
        "branches": [
            dict(
                id=str(b.pk),
                name=b.name,
                version=b.version,
                address=b.address,
                timezone=b.timezone,
                opens=hm(b.opens),
                closes=hm(b.closes),
                day_start=hm(b.day_start),
                closed_dates=b.closed_dates,
                **({"order_policy": b.order_policy} if b.order_policy else {}),
            )
            for b in rows.order_by("name", "pk")
        ],
    }


def save(
    tenant: UUID,
    only: UUID | None,
    grant: UUID,
    uid: int,
    key: UUID,
    data: dict[str, object],
) -> dict[str, object]:
    values = normalized(data)
    target = UUID(str(data["id"])) if "id" in data else None
    if only and target != only:
        raise PermissionDenied
    digest = sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    previous = SetupEvent.objects.filter(
        tenant_id=tenant, grant_id=grant, actor_id=uid, key=key
    ).first()
    if previous:
        if previous.digest != digest:
            raise Conflict
        return {"id": previous.branch_id, "version": previous.version}
    if "tenant_name" in values:
        place = Tenant.objects.select_for_update().get(pk=tenant)
        if place.version != data["version"]:
            raise Conflict
        place.name = str(values["tenant_name"])
        place.version += 1
        place.save(update_fields=["name", "version"])
        action, version = "tenant.renamed", place.version
    else:
        new = target is None
        target = target or uuid4()
        bind_branch(tenant, target)
        if new:
            branch = Branch(pk=target, tenant_id=tenant)
        else:
            found = (
                Branch.objects.defer("receipt_logo", "receipt_template")
                .select_for_update()
                .filter(pk=target, tenant_id=tenant)
                .first()
            )
            if not found:
                raise PermissionDenied
            branch = found
            if branch.version != data["version"]:
                raise Conflict
            branch.version += 1
        if (
            only
            and values.get("order_policy", branch.order_policy) != branch.order_policy
        ):
            raise PermissionDenied
        for field, value in values.items():
            setattr(branch, field, value)
        branch.save(force_insert=new, force_update=not new)
        action, version = (
            ("branch.created" if new else "branch.updated"),
            branch.version,
        )
    SetupEvent.objects.create(
        tenant_id=tenant,
        grant_id=grant,
        actor_id=uid,
        key=key,
        digest=digest,
        branch_id=target,
        action=action,
        version=version,
    )
    return {"id": target, "version": version}


def provision(actor: int, owner: int, key: UUID, name: str) -> bool:
    from ..domain.operating import text

    title = text({"name": name}, "name")
    digest = sha256(json.dumps([owner, title]).encode()).hexdigest()
    _, created = Tenant.objects.get_or_create(id=key, defaults={"name": title})
    scope(key, key, None)
    if not created:
        if not SetupEvent.objects.filter(
            tenant_id=key,
            actor_id=actor,
            grant_id=key,
            key=key,
            digest=digest,
            action="tenant.created",
        ).exists():
            raise Conflict
        return False
    SetupEvent.objects.create(
        tenant_id=key,
        actor_id=actor,
        grant_id=key,
        key=key,
        digest=digest,
        action="tenant.created",
        version=1,
    )
    return True


def assigned_branches(tenant: UUID, grant: UUID, branch: UUID | None) -> list[UUID]:
    scope(tenant, grant, branch)
    rows = Branch.objects.filter(tenant_id=tenant)
    if branch:
        rows = rows.filter(pk=branch)
    return list(rows.values_list("pk", flat=True))
