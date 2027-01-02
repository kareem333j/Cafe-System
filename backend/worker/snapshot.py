"""Recovery adapter. A consistent read for one owner, never a shared database dump."""

import base64
from collections.abc import Iterator
from datetime import date, time
from typing import BinaryIO
from uuid import UUID

from django.apps import apps
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.management.color import no_style
from django.db import connection, transaction
from django.db.models import Q

from core.src.modules.identity.models import BranchAccess, ManagementGrant
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import scope
from core.src.modules.tenancy.models import Branch, Tenant

from .archive import Record, read_archive, write_archive

# Dependencies first. Runtime sessions, challenges, platform access and device
# credentials are deliberately outside a cafe's recovery boundary.
GLOBAL = (
    "tenancy.tenant",
    "auth.user",
    "tenancy.branch",
    "identity.managementgrant",
    "identity.branchaccess",
    "identity.teamaction",
    "identity.customer",
    "identity.customeraction",
    "tenancy.menusite",
    "tenancy.menulink",
    "audit.accessdecision",
)
BRANCH = (
    "catalog.category",
    "catalog.product",
    "catalog.photo",
    "catalog.catalogevent",
    "catalog.menurelease",
    "catalog.favoriteevent",
    "floor.layout",
    "floor.area",
    "floor.diningtable",
    "floor.tablecode",
    "floor.visit",
    "floor.floorevent",
    "orders.order",
    "orders.orderevent",
    "orders.countersale",
    "orders.shiftevent",
    "orders.payment",
    "orders.visitsignal",
    "payroll.entry",
    "reporting.journal",
)
LABELS = (*GLOBAL, "tenancy.setupevent", *BRANCH)


def owner(grant: UUID) -> UUID:
    tenant = (
        ManagementGrant.objects.filter(
            pk=grant,
            active=True,
            owner=True,
            branch__isnull=True,
            user__is_active=True,
            tenant__suspended=False,
        )
        .values_list("tenant_id", flat=True)
        .first()
    )
    if tenant is None:
        raise PermissionDenied
    return UUID(str(tenant))


def scalar(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, (memoryview, bytes)):
        return base64.b64encode(value).decode()
    return value


def table(
    label: str, query: Q, group: str = "", *, accounts: bool = False
) -> Iterator[Record]:
    model = apps.get_model(label)
    fields = (
        (
            [
                "id",
                "username",
                "first_name",
                "last_name",
                "email",
                "password",
                "is_active",
                "is_staff",
                "is_superuser",
                "date_joined",
            ]
            if accounts
            else ["id", "username"]
        )
        if label == "auth.user"
        else [field.attname for field in model._meta.concrete_fields]
    )
    for row in (
        model.objects.filter(query)
        .order_by("pk")
        .values(*fields)
        .iterator(chunk_size=1 if label in ("catalog.photo", "tenancy.branch") else 128)
    ):
        yield [group, label, {k: scalar(v) for k, v in row.items()}]


def records(tenant: UUID, grant: UUID, *, accounts: bool = False) -> Iterator[Record]:
    scope(tenant, grant, None)
    members = BranchAccess.objects.filter(tenant_id=tenant)
    managers = ManagementGrant.objects.filter(tenant_id=tenant)
    filters = {
        "tenancy.tenant": Q(pk=tenant),
        "auth.user": Q(pk__in=members.values("user_id"))
        | Q(pk__in=managers.values("user_id")),
        "tenancy.menulink": Q(site_id=tenant),
        "identity.teamaction": Q(access_id__in=members.values("pk")),
    }
    for label in GLOBAL:
        yield from table(
            label, filters.get(label, Q(tenant_id=tenant)), accounts=accounts
        )
    for gid in managers.order_by("pk").values_list("pk", flat=True):
        scope(tenant, gid, None)
        yield from table(
            "tenancy.setupevent", Q(tenant_id=tenant, grant_id=gid), "g" + str(gid)
        )
    for bid in (
        Branch.objects.filter(tenant_id=tenant)
        .order_by("pk")
        .values_list("pk", flat=True)
    ):
        bind_branch(tenant, bid)
        for label in BRANCH:
            yield from table(label, Q(tenant_id=tenant, branch_id=bid), "z" + str(bid))


def begin(grant: UUID) -> UUID:
    with connection.cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cur.execute("SET LOCAL lock_timeout = '2s'")
        tenant = owner(grant)
        cur.execute(
            "SELECT pg_try_advisory_xact_lock(%s)",
            [int.from_bytes(tenant.bytes[:8], "big", signed=True)],
        )
        if not cur.fetchone()[0]:
            raise BlockingIOError
    return tenant


def create(grant: UUID, output: BinaryIO) -> str:
    with transaction.atomic(durable=True):
        tenant = begin(grant)
        digest = write_archive(output, tenant, records(tenant, grant))
    if owner(grant) != tenant:
        raise PermissionDenied
    return digest


def sort_key(row: Record) -> tuple[str, int, str]:
    group, label, data = row
    if not isinstance(data, dict) or not isinstance(label, str) or label not in LABELS:
        raise ValueError
    return (
        str(group),
        LABELS.index(label),
        str(data[apps.get_model(label)._meta.pk.attname]).zfill(36),
    )


def compare(grant: UUID, src: BinaryIO) -> dict[str, int]:
    result = dict(unchanged=0, changed=0, archive_only=0, current_only=0)
    with transaction.atomic(durable=True):
        tenant = begin(grant)
        saved = read_archive(src, tenant)
        current = records(tenant, grant)
        left, right = next(saved, None), next(current, None)
        while left is not None or right is not None:
            if right is None or (left is not None and sort_key(left) < sort_key(right)):
                result["archive_only"] += 1
                left = next(saved, None)
            elif left is None or sort_key(right) < sort_key(left):
                result["current_only"] += 1
                right = next(current, None)
            else:
                result["unchanged" if left == right else "changed"] += 1
                left, right = next(saved, None), next(current, None)
    return result


def recover(tenant: UUID, src: BinaryIO) -> int:
    """Operator-only cold recovery to an isolated freshly migrated database."""
    if not settings.CAFE_RECOVERY_TARGET:
        raise PermissionDenied
    with transaction.atomic(durable=True):
        if Tenant.objects.exists() or apps.get_model("auth.user").objects.exists():
            raise PermissionDenied
        total = 0
        last: object = None
        for group, label, fields in read_archive(src, tenant):
            if (
                not isinstance(fields, dict)
                or not isinstance(label, str)
                or label not in LABELS
            ):
                raise ValueError
            if str(fields.get("tenant_id", tenant)) != str(tenant):
                raise ValueError
            if total == 0 and (
                label != "tenancy.tenant" or fields.get("id") != str(tenant)
            ):
                raise ValueError
            if label == "auth.user":
                fields = dict(
                    id=fields["id"],
                    username=fields["username"],
                    password="!",
                    is_active=False,
                )
            if label == "tenancy.tenant":
                fields.update(suspended=False, plan="", pro_pending=False)
            if label == "tenancy.branch":
                bind_branch(tenant, UUID(str(fields["id"])))
            elif label in BRANCH:
                if group != "z" + str(fields["branch_id"]):
                    raise ValueError
                if group != last:
                    bind_branch(tenant, UUID(str(fields["branch_id"])))
            elif label == "tenancy.setupevent" and group != last:
                scope(tenant, UUID(str(fields["grant_id"])), None)
            model = apps.get_model(label)
            obj = model(
                **{
                    f.attname: f.to_python(fields[f.attname])
                    for f in model._meta.concrete_fields
                    if f.attname in fields
                }
            )
            obj.save_base(raw=True, force_insert=True)
            if label == "tenancy.tenant":
                scope(tenant, tenant, None)
            total += 1
            last = group
        if not total:
            raise ValueError
        with connection.cursor() as cur:
            for sql in connection.ops.sequence_reset_sql(
                no_style(), [apps.get_model(n) for n in LABELS]
            ):
                cur.execute(sql)
        return total
