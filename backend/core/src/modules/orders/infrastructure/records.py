from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID

from django.db.models import Exists, OuterRef, Q, Subquery

from ..models import Order, OrderEvent


class Stale(Exception):
    pass


@dataclass(frozen=True)
class Records:
    tenant: UUID
    branch: UUID

    @property
    def scope(self) -> dict[str, UUID]:
        return dict(tenant_id=self.tenant, branch_id=self.branch)

    def previous(self, customer: UUID, key: UUID) -> Order | None:
        return Order.objects.filter(
            **self.scope, customer_id=customer, request_id=key
        ).first()

    def active_order(
        self, customer: UUID, selection: UUID, target: UUID
    ) -> Order | None:
        return Order.objects.filter(
            **self.scope,
            pk=target,
            customer_id=customer,
            selection=selection,
            visit__tenant_id=self.tenant,
            visit__branch_id=self.branch,
            visit__closed_at=None,
        ).first()

    def receipt(self, row: Order) -> dict[str, object]:
        event = OrderEvent.objects.filter(**self.scope, order=row).latest("version")
        return dict(
            id=row.pk,
            table=row.table_number,
            total=row.total,
            bill=row.breakdown["bill"],
            currency=row.currency,
            state=event.progress.get("state", event.action),
            **(
                {"stages": event.progress.get("stages", ["waiting"] * len(row.lines))}
                if event.version >= 2
                else {}
            ),
            version=event.version,
            lines=row.lines,
            created=row.created_at,
        )

    def submit(
        self,
        customer: UUID | None,
        key: UUID,
        selection: UUID,
        digest: str,
        visit: UUID | None,
        table: int,
        edition: UUID,
        version: int,
        lines: list[dict[str, object]],
        total: int,
        breakdown: dict[str, object],
    ) -> Order:
        row = Order.objects.create(
            **self.scope,
            customer_id=customer,
            request_id=key,
            selection=selection,
            digest=digest,
            visit_id=visit,
            table_number=table,
            edition=edition,
            menu_version=version,
            lines=lines,
            total=total,
            breakdown=breakdown,
        )
        OrderEvent.objects.create(
            **self.scope, order=row, version=1, action="submitted", request_id=key
        )
        return row

    def history(self, customer: UUID, before: UUID | None) -> dict[str, object]:
        own = Order.objects.filter(**self.scope, customer_id=customer)
        if before:
            cursor = own.filter(pk=before).only("created_at").first()
            if not cursor:
                raise ValueError
            own = own.filter(
                Q(created_at__lt=cursor.created_at)
                | Q(created_at=cursor.created_at, pk__lt=cursor.pk)
            )
        latest = OrderEvent.objects.filter(
            **self.scope, order_id=OuterRef("pk")
        ).order_by("-version")
        rows = list(
            own.annotate(
                action=Subquery(latest.values("action")[:1]),
                progress=Subquery(latest.values("progress")[:1]),
            ).order_by("-created_at", "-id")[:11]
        )
        return dict(
            orders=[
                dict(
                    id=row.pk,
                    created=row.created_at,
                    total=row.total,
                    currency=row.currency,
                    state=row.progress.get("state", row.action),
                    lines=[
                        dict(
                            id=line["id"],
                            name=line["details"]["name"],
                            quantity=line["quantity"],
                            unit=line["unit"],
                            size=line["size"],
                            extras=line["extras"],
                        )
                        for line in row.lines
                    ],
                )
                for row in rows[:10]
            ],
            before=rows[9].pk if len(rows) > 10 else None,
        )

    def pending(self) -> list[dict[str, object]]:
        accepted = OrderEvent.objects.filter(
            **self.scope, order_id=OuterRef("pk"), version=2
        )
        rows = (
            Order.objects.filter(**self.scope)
            .filter(~Exists(accepted))
            .order_by("created_at", "id")[:50]
        )
        return [
            dict(
                id=row.pk,
                table=row.table_number,
                total=row.total,
                bill=row.breakdown["bill"],
                currency=row.currency,
                state="submitted",
                version=1,
                lines=row.lines,
                created=row.created_at,
            )
            for row in rows
        ]

    def accept(
        self, actor: int, key: UUID, order: UUID, version: object
    ) -> dict[str, object]:
        if type(version) is not int or version != 1:
            raise Stale
        prior = OrderEvent.objects.filter(
            **self.scope, staff_id=actor, request_id=key
        ).first()
        row = Order.objects.filter(**self.scope, pk=order).first()
        if not row or (
            prior and (prior.order_id != order or prior.action != "accepted")
        ):
            raise Stale
        if not prior:
            if OrderEvent.objects.filter(**self.scope, order=row, version=2).exists():
                raise Stale
            OrderEvent.objects.create(
                **self.scope,
                order=row,
                version=2,
                action="accepted",
                staff_id=actor,
                request_id=key,
            )
        return self.receipt(row)

    def work(
        self, station: str, target: UUID | None = None
    ) -> Iterator[tuple[Order, int, list[str]]]:
        events = OrderEvent.objects.filter(**self.scope, order_id=OuterRef("pk"))
        latest = events.order_by("-version")
        rows = Order.objects.filter(**self.scope).filter(
            Exists(events.filter(version=2)), ~Exists(events.filter(action="served"))
        )
        if target:
            rows = rows.filter(pk=target)
        if station != "handoff":
            rows = rows.filter(lines__contains=[{"details": {"station": station}}])
        for row in (
            rows.annotate(
                sequence=Subquery(latest.values("version")[:1]),
                snapshot=Subquery(latest.values("progress")[:1]),
            )
            .order_by("created_at", "id")
            .iterator(chunk_size=50)
        ):
            yield (
                row,
                row.sequence,
                row.snapshot.get("stages", ["waiting"] * len(row.lines)),
            )

    def repeated(self, actor: int, key: UUID, command: dict[str, object]) -> bool:
        prior = OrderEvent.objects.filter(
            **self.scope, staff_id=actor, request_id=key
        ).first()
        if not prior:
            return False
        if prior.progress.get("command") != command:
            raise Stale
        return True

    def advance(
        self,
        row: Order,
        version: int,
        actor: int,
        key: UUID,
        command: dict[str, object],
        action: str,
        state: str,
        stages: list[str],
    ) -> None:
        OrderEvent.objects.create(
            **self.scope,
            order=row,
            version=version + 1,
            action=action,
            staff_id=actor,
            request_id=key,
            progress=dict(command=command, state=state, stages=stages),
        )
