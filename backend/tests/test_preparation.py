from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.test import Client, TransactionTestCase

from core.src.modules.floor.models import Area, DiningTable, Visit
from core.src.modules.identity.models import BranchAccess, Customer
from core.src.modules.orders.infrastructure.records import Records
from core.src.modules.orders.models import OrderEvent
from core.src.modules.preparation.domain.work import InvalidStep, Work
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant

from .test_catalog import sample


class PreparationTests(TransactionTestCase):
    def test_station_batch_does_not_advance_other_stations(self) -> None:
        stations = ["bar", "kitchen", "bar"]
        task = Work(stations, ["waiting", "waiting", "preparing"])
        with self.assertRaises(InvalidStep):
            task.batch("bar", "finish")
        _, state, lines = task.batch("bar", "start")
        self.assertEqual(lines, ["preparing", "waiting", "preparing"])
        _, state, lines = Work(stations, lines).batch("bar", "finish")
        self.assertEqual(lines, ["ready", "waiting", "ready"])
        with self.assertRaises(InvalidStep):
            Work(stations, lines).batch("handoff", "serve")
        self.assertEqual(
            Work(stations, ["ready"] * 3).batch("handoff", "serve")[2], ["served"] * 3
        )

    def setUp(self) -> None:
        self.tenant = Tenant.objects.create(name="Test").pk
        self.branch = uuid4()
        self.url = f"/api/v1/staff/{self.branch}/preparation/"
        self.book = Records(self.tenant, self.branch)
        with transaction.atomic():
            bind_branch(self.tenant, self.branch)
            scope = self.book.scope
            Branch.objects.create(pk=self.branch, tenant_id=self.tenant, name="Cafe")
            area = Area.objects.create(**scope, name="Hall")
            table = DiningTable.objects.create(**scope, number=12, area=area)
            self.visit = Visit.objects.create(**scope, table=table)
            customer = Customer.objects.create(
                tenant_id=self.tenant,
                lookup="test",
                encrypted_phone=b"test",
                password="!",
            )
            rows = [
                dict(
                    id=str(uuid4()),
                    quantity=1,
                    size="",
                    extras={},
                    note=note,
                    unit=100,
                    details=dict(sample(), name=station, station=station),
                )
                for station, note in [("bar", "Warm"), ("kitchen", "No salt")]
            ]
            self.order = self.book.submit(
                customer.pk,
                uuid4(),
                uuid4(),
                "test",
                self.visit.pk,
                12,
                uuid4(),
                1,
                rows,
                200,
                {"bill": {}},
            )
        self.user = User.objects.create_user("operator")
        self.access = BranchAccess.objects.create(
            user=self.user, **scope, can_read=True
        )
        self.client.force_login(self.user)
        session = self.client.session
        session.update(dict(tenant_id=str(self.tenant), branch_id=str(self.branch)))
        session.save()

    def test_permissions(self) -> None:
        self.assertEqual(self.client.get(self.url + "bar/").status_code, 403)
        self.access.can_prepare_bar = True
        self.access.save()
        self.assertEqual(self.client.get(self.url).json(), {"stations": ["bar"]})
        self.assertEqual(self.client.get(self.url + "bar/").json()["tickets"], [])
        self.assertEqual(self.command("bar", 0, 0, "start"), 409)
        self.accept()
        bar = self.client.get(self.url + "bar/")
        self.assertContains(bar, "Warm")
        for text in ("No salt", "price", "total", "unit", "customer", "phone", "bill"):
            self.assertNotContains(bar, text)
        self.assertEqual(self.client.get(self.url + "kitchen/").status_code, 403)
        self.assertEqual(self.command("bar", 1, 0, "start"), 409)
        self.assertEqual(self.command("handoff", 0, 2, "serve"), 403)
        self.assertEqual(
            self.client.get(
                self.url.replace(str(self.branch), str(uuid4())) + "bar/"
            ).status_code,
            403,
        )
        self.assertEqual(Client().get(self.url + "bar/").status_code, 403)
        self.assertEqual(
            self.client.get(
                self.url + "bar/" + str(self.order.pk) + "/1/image/"
            ).status_code,
            404,
        )
        self.access.active = False
        self.access.save()
        self.assertEqual(self.command("bar", 0, 0, "start"), 403)
        with transaction.atomic():
            for tenant, branch in [(self.tenant, uuid4()), (uuid4(), uuid4())]:
                bind_branch(tenant, branch)
                self.assertFalse(OrderEvent.objects.exists())

    def accept(self) -> None:
        with transaction.atomic():
            bind_branch(self.tenant, self.branch)
            self.book.accept(self.user.pk, uuid4(), self.order.pk, 1)

    def command(
        self,
        station: str,
        index: int,
        version: int,
        action: str,
        key: str = "",
        client: Client | None = None,
    ) -> int:
        return (
            (client or self.client)
            .post(
                self.url + station + "/",
                dict(
                    id=str(self.order.pk), index=index, version=version, action=action
                ),
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
            )
            .status_code
        )

    def enable(self) -> None:
        self.accept()
        self.access.can_prepare_bar = True
        self.access.can_prepare_kitchen = True
        self.access.can_handoff = True
        self.access.save()

    def state(self) -> str:
        with transaction.atomic():
            bind_branch(self.tenant, self.branch)
            return str(self.book.receipt(self.order)["state"])

    def test_partial_and_retries(self) -> None:
        self.enable()
        self.assertEqual(self.command("bar", 0, 0, "finish"), 409)
        self.assertEqual(self.command("handoff", 0, 0, "serve"), 409)
        key = str(uuid4())
        self.assertEqual(self.command("bar", 0, 0, "start", key), 200)
        self.assertEqual(self.command("bar", 0, 0, "start", key), 200)
        self.assertEqual(self.command("bar", 0, 1, "finish", key), 409)
        self.assertEqual(self.command("bar", 0, 1, "finish"), 200)
        self.assertEqual(self.state(), "preparing")
        self.assertEqual(self.client.get(self.url + "bar/").json()["tickets"], [])
        self.assertEqual(self.command("bar", 0, 2, "serve"), 409)
        self.assertEqual(self.command("handoff", 0, 2, "serve"), 200)
        self.assertEqual(self.state(), "partially_served")
        self.assertEqual(self.command("kitchen", 1, 0, "start"), 200)
        self.assertEqual(self.command("kitchen", 1, 1, "finish"), 200)
        self.assertEqual(self.state(), "ready")
        key = str(uuid4())
        for _ in range(2):
            self.assertEqual(self.command("handoff", 1, 2, "serve", key), 200)
        self.assertEqual(self.state(), "served")
        self.assertEqual(self.client.get(self.url + "handoff/").json()["tickets"], [])
        with transaction.atomic():
            bind_branch(self.tenant, self.branch)
            self.visit.refresh_from_db()
            self.assertIsNone(self.visit.closed_at)
            self.assertEqual(OrderEvent.objects.count(), 8)

    def test_simultaneous_completion(self) -> None:
        self.enable()
        self.assertEqual(self.command("bar", 0, 0, "start"), 200)
        self.assertEqual(self.command("kitchen", 1, 0, "start"), 200)
        clients = [Client() for _ in range(3)]
        for client in clients:
            client.force_login(self.user)
            session = client.session
            session.update(dict(tenant_id=str(self.tenant), branch_id=str(self.branch)))
            session.save()

        def finish(i: int) -> int:
            try:
                return self.command(
                    "kitchen" if i == 1 else "bar",
                    i % 2,
                    1,
                    "finish",
                    client=clients[i],
                )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertCountEqual(list(pool.map(finish, range(3))), [200, 200, 409])
        self.assertEqual(self.state(), "ready")
        self.assertEqual(self.command("handoff", 0, 2, "serve"), 200)
        self.assertEqual(self.command("handoff", 1, 2, "serve"), 200)
        with transaction.atomic():
            bind_branch(self.tenant, self.branch)
            self.assertEqual(OrderEvent.objects.filter(action="ready").count(), 1)
            self.assertEqual(OrderEvent.objects.filter(action="served").count(), 1)
