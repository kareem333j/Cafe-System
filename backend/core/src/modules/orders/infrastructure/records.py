from dataclasses import dataclass
from uuid import UUID

from django.db.models import Exists, OuterRef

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

    def receipt(self, row: Order) -> dict[str, object]:
        event = OrderEvent.objects.filter(**self.scope, order=row).latest("version")
        return dict(
            id=row.pk,
            table=row.table_number,
            total=row.total,
            bill=row.breakdown["bill"],
            currency=row.currency,
            state=event.action,
            version=event.version,
            lines=row.lines,
            created=row.created_at,
        )

    def submit(
        self,
        customer: UUID,
        key: UUID,
        selection: UUID,
        digest: str,
        visit: UUID,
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
        if not row or (prior and prior.order_id != order):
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
