"""First import only, into a provisioned cafe without operational branches."""

import re
from base64 import b64decode
from collections.abc import Iterator
from typing import Any, BinaryIO
from uuid import UUID

from cryptography.fernet import Fernet
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import models

from core.src.modules.identity.infrastructure.customers import lookup
from core.src.modules.identity.models import BranchAccess, Customer, ManagementGrant
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import scope
from core.src.modules.tenancy.models import Branch, Tenant

from .archive import Record, read_archive
from .snapshot import BRANCH, LABELS, records

PHONE = {"identity.customer": "encrypted_phone", "orders.countersale": "phone"}


def export(tenant: UUID, grant: UUID) -> Iterator[Record]:
    principal = ManagementGrant.objects.get(
        pk=grant, tenant_id=tenant, owner=True, active=True
    )
    yield ["", "initial.v1", {"grant": str(grant), "user": principal.user_id}]
    team = ManagementGrant.objects.filter(tenant_id=tenant).values("user_id")
    workers = BranchAccess.objects.filter(tenant_id=tenant).values("user_id")
    for membership in (BranchAccess, ManagementGrant):
        foreign = membership.objects.exclude(tenant_id=tenant).exclude(
            user_id=principal.user_id
        )
        if foreign.filter(
            models.Q(user_id__in=team) | models.Q(user_id__in=workers)
        ).exists():
            raise PermissionDenied
    for group, label, fields in records(tenant, grant, accounts=True):
        if not isinstance(fields, dict) or not isinstance(label, str):
            raise ValueError
        if label == "auth.user":
            if fields.pop("is_staff") or fields.pop("is_superuser"):
                raise PermissionDenied
            if fields["id"] == principal.user_id:
                fields["password"] = "!"
        if label in PHONE:
            phone = PHONE[label]
            fields[phone] = (
                Fernet(settings.CUSTOMER_PHONE_KEY)
                .decrypt(b64decode(fields[phone]))
                .decode()
            )
        yield [group, label, fields]


def credential(value: str) -> str:
    if value.startswith("!"):
        return "!"
    if not re.fullmatch(
        r"argon2\$argon2id\$v=19\$m=102400,t=2,p=8\$[A-Za-z0-9+/]{10,90}\$[A-Za-z0-9+/]{30,90}",
        value,
    ):
        raise ValueError
    return value


def install(tenant: UUID, grant: UUID, src: BinaryIO, key: str) -> None:
    place = Tenant.objects.select_for_update().get(pk=tenant, suspended=False)
    primary = (
        ManagementGrant.objects.select_for_update()
        .select_related("user")
        .get(pk=grant, tenant_id=tenant, owner=True, active=True, user__is_active=True)
    )
    scope(tenant, grant, None)
    if (
        Branch.objects.filter(tenant_id=tenant).exists()
        or Customer.objects.filter(tenant_id=tenant).exists()
        or BranchAccess.objects.filter(tenant_id=tenant).exists()
        or ManagementGrant.objects.filter(tenant_id=tenant).exclude(pk=grant).exists()
    ):
        raise FileExistsError
    lines = read_archive(src, tenant, master=key)
    head = next(lines, None)
    if (
        not head
        or head[1] != "initial.v1"
        or not isinstance(head[2], dict)
        or head[2]["grant"] != str(grant)
    ):
        raise ValueError
    owner_id = head[2]["user"]
    mapped: dict[str, dict[str, Any]] = {"tenancy.tenant": {str(tenant): tenant}}
    staff = mapped.setdefault("auth.user", {})
    attached: set[int] = set()
    branches: set[str] = set()
    active_branch = None
    active_grant = None
    root = False
    for _, label, row in lines:
        if (
            not isinstance(row, dict)
            or not isinstance(label, str)
            or label not in LABELS
        ):
            raise ValueError
        if str(row.get("tenant_id", tenant)) != str(tenant):
            raise PermissionDenied
        if label == "tenancy.tenant":
            if root or row["id"] != str(tenant):
                raise PermissionDenied
            root = True
            place.version = int(row["version"])
            if not isinstance(row["name"], str) or not row["name"].strip():
                raise ValueError
            place.name = row["name"]
            place.save(update_fields=["name", "version"])
            continue
        if not root:
            raise ValueError
        if label == "auth.user":
            uid = str(row["id"])
            if uid in staff:
                raise ValueError
            if row["id"] == owner_id:
                if row["username"] != primary.user.username:
                    raise PermissionDenied
                staff[uid] = primary.user_id
            else:
                username = row["username"]
                if (
                    not username
                    or not username.isprintable()
                    or User.objects.filter(username__iexact=username).exists()
                ):
                    raise FileExistsError
                staff[uid] = User.objects.create(
                    username=username,
                    password=credential(row["password"]),
                    is_active=row["is_active"],
                    first_name=row["first_name"],
                    last_name=row["last_name"],
                    email=row["email"],
                    date_joined=row["date_joined"],
                ).pk
            continue
        if label == "tenancy.branch":
            if branches and place.plan != "pro":
                raise PermissionDenied
            active_branch = row["id"]
            bind_branch(tenant, UUID(active_branch))
            branches.add(row["id"])
        denied_target = label == "audit.accessdecision" and row.get("allowed") is False
        if not denied_target and (label in BRANCH or row.get("branch_id")):
            if row["branch_id"] not in branches:
                raise PermissionDenied
            if active_branch != row["branch_id"]:
                active_branch = row["branch_id"]
                bind_branch(tenant, UUID(active_branch))
        if label == "tenancy.setupevent":
            if row["action"] == "tenant.created":
                continue
            if active_grant != row["grant_id"] or active_branch is not None:
                active_branch = None
                active_grant = row["grant_id"]
                scope(tenant, UUID(active_grant), None)
        if label in ("tenancy.setupevent", "catalog.photo") and row[
            "grant_id"
        ] not in mapped.get("identity.managementgrant", {}):
            raise PermissionDenied
        if label in PHONE:
            field = PHONE[label]
            phone = row[field]
            row["lookup"] = lookup(tenant, phone)
            row[field] = Fernet(settings.CUSTOMER_PHONE_KEY).encrypt(phone.encode())
        if label == "identity.customer":
            row["password"] = credential(row["password"])
        model = apps.get_model(label)
        pk = model._meta.pk
        source = str(row[pk.attname])
        ids = mapped.setdefault(label, {})
        if source in ids:
            raise ValueError
        attrs: dict[str, Any] = {}
        for f in model._meta.concrete_fields:
            if isinstance(f, models.AutoField):
                continue
            v = row[f.attname]
            if isinstance(f, models.ForeignKey) and v is not None:
                v = mapped[f.related_model._meta.label_lower][str(v)]
            elif f.attname in ("actor", "actor_id", "staff_id", "user_id") and v:
                # A denied target may belong to an unknown actor. Never assign that ID to an unrelated cloud account.
                v = staff.get(str(v), 0) if denied_target else staff[str(v)]
            attrs[f.attname] = f.to_python(v)
        if label in ("identity.managementgrant", "identity.branchaccess"):
            attached.add(attrs["user_id"])
        if label == "identity.managementgrant" and source == str(grant):
            if (
                attrs["user_id"] != primary.user_id
                or not attrs["owner"]
                or not attrs["active"]
            ):
                raise PermissionDenied
            ids[source] = grant
            continue
        obj = model(**attrs)
        obj.save_base(raw=True, force_insert=True)
        ids[source] = obj.pk
    if (
        not root
        or str(grant) not in mapped.get("identity.managementgrant", {})
        or set(staff.values()) != attached
    ):
        raise ValueError
