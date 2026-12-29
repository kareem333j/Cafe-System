import json
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import connection

from ..domain.plan import Conflict, identifier, name, numbers
from ..models import Area, DiningTable, FloorEvent, Layout, TableCode, Visit


def fingerprint(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def token(code: TableCode) -> str:
    return signing.Signer(salt="floor.qr").signature(code.pk.hex)


def resolve(value: object) -> TableCode:
    if not isinstance(value, str) or not 32 <= len(value) <= 100:
        raise PermissionDenied
    digest = fingerprint(value)
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('cafe.scan',%s,true)", [digest])
    code = TableCode.objects.filter(fingerprint=digest, revoked=False).first()
    if not code or token(code) != value:
        raise PermissionDenied
    return code


@dataclass(frozen=True)
class Floor:
    tenant: UUID
    branch: UUID

    @property
    def scope(self) -> dict[str, UUID]:
        return dict(tenant_id=self.tenant, branch_id=self.branch)

    def tables(self, available: bool = False) -> list[DiningTable]:
        rows = (
            DiningTable.objects.filter(**self.scope)
            .select_related("area")
            .order_by("number")
        )
        if available:
            rows = rows.exclude(
                pk__in=Visit.objects.filter(**self.scope, closed_at=None).values(
                    "table_id"
                )
            )
        return list(rows)

    def snapshot(self) -> dict[str, object]:
        layout = Layout.objects.filter(**self.scope).first()
        occupied = set(
            Visit.objects.filter(**self.scope, closed_at=None).values_list(
                "table_id", flat=True
            )
        )
        return dict(
            branch=self.branch,
            mode=layout.mode if layout else "fixed",
            version=layout.version if layout else 0,
            areas=list(
                Area.objects.filter(**self.scope).order_by("name").values("id", "name")
            ),
            tables=[
                dict(id=t.pk, area=t.area.name, number=t.number, busy=t.pk in occupied)
                for t in self.tables()
            ],
            codes=[
                dict(
                    id=c.pk,
                    table=c.table_id,
                    token=token(c) if fingerprint(token(c)) == c.fingerprint else None,
                )
                for c in TableCode.objects.filter(**self.scope, revoked=False)
            ],
        )

    def issue(self, table: UUID | None) -> TableCode:
        code = TableCode(**self.scope, table_id=table)
        code.fingerprint = fingerprint(token(code))
        return code

    def apply(
        self, actor: int, key: UUID, data: dict[str, object]
    ) -> dict[str, object]:
        digest = fingerprint(json.dumps(data, sort_keys=True))
        previous = FloorEvent.objects.filter(
            **self.scope, actor_id=actor, request_id=key
        ).first()
        if previous:
            if digest != previous.digest:
                raise Conflict
            return dict(version=previous.version)
        layout, _ = Layout.objects.get_or_create(
            tenant_id=self.tenant, branch_id=self.branch
        )
        if type(data["version"]) is not int or data["version"] != layout.version:
            raise Conflict
        kind = data["kind"]
        fields = set(data) - {"kind", "version"}
        codes = TableCode.objects.filter(**self.scope, revoked=False)
        if kind == "area" and fields == {"name"}:
            label = name(data["name"])
            if Area.objects.filter(**self.scope, name__iexact=label).exists():
                raise Conflict
            Area.objects.create(**self.scope, name=label)
        elif kind == "batch" and fields == {"area", "start", "count"}:
            area = Area.objects.filter(
                **self.scope, pk=identifier(data["area"])
            ).first()
            if not area:
                raise PermissionDenied
            batch = numbers(data["start"], data["count"])
            if DiningTable.objects.filter(**self.scope, number__in=batch).exists():
                raise Conflict
            added = DiningTable.objects.bulk_create(
                [DiningTable(**self.scope, area=area, number=n) for n in batch]
            )
            if layout.mode == "fixed":
                TableCode.objects.bulk_create([self.issue(t.pk) for t in added])
        elif kind == "mode" and fields == {"mode"}:
            mode = data["mode"]
            if mode not in ("shared", "fixed") or mode == layout.mode:
                raise ValueError
            codes.update(revoked=True)
            layout.mode = str(mode)
            TableCode.objects.bulk_create(
                [self.issue(None)]
                if mode == "shared"
                else [self.issue(t.pk) for t in self.tables()]
            )
        elif kind in ("replace", "revoke") and fields == {"code"}:
            old = codes.filter(pk=identifier(data["code"])).first()
            if not old:
                raise Conflict
            old.revoked = True
            old.save(update_fields=["revoked"])
            if kind == "replace":
                self.issue(old.table_id).save()
        elif kind == "issue" and fields == {"table"}:
            table = None
            if layout.mode == "fixed":
                table = identifier(data["table"])
                if not DiningTable.objects.filter(**self.scope, pk=table).exists():
                    raise PermissionDenied
            elif data["table"] is not None:
                raise ValueError
            if codes.filter(table_id=table).exists():
                raise Conflict
            self.issue(table).save()
        else:
            raise ValueError
        layout.version += 1
        layout.save()
        FloorEvent.objects.create(
            **self.scope,
            actor_id=actor,
            request_id=key,
            digest=digest,
            action=str(kind),
            version=layout.version,
        )
        return dict(version=layout.version)

    def active_code(self, key: UUID) -> TableCode:
        code = TableCode.objects.filter(**self.scope, pk=key, revoked=False).first()
        if not code or fingerprint(token(code)) != code.fingerprint:
            raise PermissionDenied
        return code

    def selection(self, code: TableCode, selected: UUID | None) -> dict[str, object]:
        target = code.table_id or selected
        rows = self.tables(True)
        options = [
            dict(id=t.pk, number=t.number, area=t.area.name)
            for t in rows
            if not target or t.pk == target
        ]
        if target and not options:
            raise Conflict
        return dict(
            mode="fixed" if code.table_id else "shared",
            table=options[0] if target else None,
            available=[] if target else options,
        )

    def open_visit(self, table: UUID) -> Visit:
        seat = DiningTable.objects.select_for_update().get(**self.scope, pk=table)
        if Visit.objects.filter(**self.scope, table=seat, closed_at=None).exists():
            raise Conflict
        return Visit.objects.create(**self.scope, table=seat)

    def settle_visit(self, visit: UUID) -> None:
        from django.utils import timezone

        if (
            Visit.objects.filter(**self.scope, pk=visit, closed_at=None).update(
                closed_at=timezone.now()
            )
            != 1
        ):
            raise Conflict
