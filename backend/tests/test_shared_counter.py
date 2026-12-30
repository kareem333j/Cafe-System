import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from django.contrib.auth.models import User
from django.db import connections, transaction
from django.test import Client, TransactionTestCase

from core.src.modules.identity.models import BranchAccess
from core.src.modules.orders.infrastructure.records import Records
from core.src.modules.orders.models import Order, OrderEvent, Payment, ShiftEvent
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant

from .test_catalog import sample


class SharedCounterTests(TransactionTestCase):
    def setUp(self) -> None:
        self.actor = User.objects.create_user("shared")
        self.key = uuid4()
        self.a, self.b = self.create("A"), self.create("B")

    def create(self, label: str) -> Order:
        tenant = Tenant.objects.create(name="Cafe")
        branch = uuid4()
        book = Records(tenant.pk, branch)
        with transaction.atomic():
            bind_branch(tenant.pk, branch)
            Branch.objects.create(pk=branch, tenant=tenant, name="Central")
            BranchAccess.objects.create(
                **book.scope,
                user=self.actor,
                can_read=True,
                can_receive_orders=True,
                can_prepare_bar=True,
                can_handoff=True,
                can_collect=True,
            )
            lines: list[dict[str, object]] = [
                dict(
                    id=str(uuid4()),
                    quantity=1,
                    size="",
                    extras={},
                    note=label,
                    unit=100,
                    details=dict(sample(), name=label, price=100),
                )
            ]
            return book.submit(
                None,
                self.key,
                uuid4(),
                "test",
                None,
                12,
                uuid4(),
                1,
                lines,
                100,
                {"bill": {}},
            )

    def login(self, row: Order) -> Client:
        client = Client()
        client.force_login(self.actor)
        session = client.session
        session.update(dict(tenant_id=str(row.tenant_id), branch_id=str(row.branch_id)))
        session.save()
        return client

    def post(
        self, client: Client, row: Order, command: dict[str, object], key: UUID
    ) -> int:
        return client.post(
            f"/api/v1/staff/{row.branch_id}/counter/",
            command,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(key),
        ).status_code

    def test_shared_actor_cannot_mix_branches(self) -> None:
        clients = [self.login(row) for row in (self.a, self.b)]
        for client, row, other in [
            (clients[0], self.a, self.b),
            (clients[1], self.b, self.a),
        ]:
            path = f"/api/v1/staff/{row.branch_id}/orders/"
            pending = client.get(path).json()["orders"]
            self.assertEqual([o["id"] for o in pending], [str(row.pk)])
            self.assertEqual(
                client.get(
                    path.replace(str(row.branch_id), str(other.branch_id))
                ).status_code,
                403,
            )
            self.assertEqual(
                self.post(
                    client,
                    row,
                    dict(action="accept", id=str(other.pk), version=1),
                    self.key,
                ),
                409,
            )

        def accept(client: Client, row: Order) -> int:
            try:
                return self.post(
                    client,
                    row,
                    dict(action="accept", id=str(row.pk), version=1),
                    self.key,
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(
                list(pool.map(accept, clients, [self.a, self.b])), [200, 200]
            )
        for row in (self.a, self.b):
            with transaction.atomic():
                bind_branch(row.tenant_id, row.branch_id)
                self.assertEqual(
                    list(Order.objects.values_list("pk", flat=True)), [row.pk]
                )
                self.assertEqual(
                    list(
                        OrderEvent.objects.order_by("version").values_list(
                            "order_id", "version"
                        )
                    ),
                    [(row.pk, 1), (row.pk, 2)],
                )
        with transaction.atomic():
            bind_branch(self.a.tenant_id, self.b.branch_id)
            self.assertFalse(Order.objects.exists())
            self.assertFalse(OrderEvent.objects.exists())

    def test_retry_after_payment_commit(self) -> None:
        row = self.a
        client = self.login(row)
        self.assertEqual(self.post(client, row, dict(action="open"), uuid4()), 200)
        for version, action in enumerate(("accept", "start", "finish"), 1):
            self.assertEqual(
                self.post(
                    client,
                    row,
                    dict(action=action, id=str(row.pk), version=version),
                    uuid4(),
                ),
                200,
            )
        with transaction.atomic():
            bind_branch(row.tenant_id, row.branch_id)
            shift = ShiftEvent.objects.get()
        cmd: dict[str, object] = dict(
            action="pay", id=str(row.pk), version=4, amount=100, shift=str(shift.shift)
        )
        key = uuid4()
        self.assertEqual(self.post(client, row, dict(cmd, amount=100.0), key), 422)
        self.assertEqual(self.post(client, row, dict(cmd, amount=True), key), 422)
        self.post(client, row, cmd, key)
        with transaction.atomic():
            bind_branch(row.tenant_id, row.branch_id)
            self.assertEqual(Payment.objects.get().amount, 100)
        fresh = self.login(row)
        self.assertEqual(self.post(fresh, row, cmd, key), 200)
        self.assertEqual(self.post(fresh, row, dict(cmd, amount=99), key), 409)
        self.assertEqual(self.post(fresh, row, cmd, uuid4()), 409)
        with transaction.atomic():
            bind_branch(row.tenant_id, row.branch_id)
            self.assertEqual(Payment.objects.get().amount, 100)
            self.assertEqual(OrderEvent.objects.filter(request_id=key).count(), 1)
        with transaction.atomic():
            bind_branch(self.b.tenant_id, self.b.branch_id)
            self.assertFalse(Payment.objects.exists())
            self.assertFalse(OrderEvent.objects.filter(request_id=key).exists())

        password = secrets.token_urlsafe()
        self.actor.set_password(password)
        self.actor.save()
        fresh = self.login(row)
        close: dict[str, object] = dict(
            action="close", password=password, shift=str(shift.shift), total=100
        )
        closing_key = uuid4()
        self.assertEqual(
            self.post(fresh, row, dict(close, total=100.0), closing_key), 422
        )
        self.assertEqual(self.post(fresh, row, close, closing_key), 200)
        self.assertEqual(self.post(fresh, row, close, closing_key), 200)
        self.assertEqual(self.post(fresh, row, dict(close, total=99), closing_key), 409)
        with transaction.atomic():
            bind_branch(row.tenant_id, row.branch_id)
            self.assertEqual(ShiftEvent.objects.filter(closing=True).get().total, 100)
