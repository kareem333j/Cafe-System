import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from django.contrib.auth.models import User
from django.db import connections, transaction
from django.test import Client, TransactionTestCase

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.orders.models import Order, Payment, ShiftEvent
from core.src.modules.reporting.domain.book import schedule
from core.src.modules.reporting.models import Journal
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import save, scope
from core.src.modules.tenancy.models import Tenant

from .test_setup import branch


class Partners(TransactionTestCase):
    def setUp(self) -> None:
        password = secrets.token_urlsafe()
        user = User.objects.create_user("pay.owner", password=password)
        self.tenant = Tenant.objects.create(name="Roast", plan="pro")
        self.grant = ManagementGrant.objects.create(
            tenant=self.tenant, user=user, owner=True
        )
        with transaction.atomic():
            scope(self.tenant.pk, self.grant.pk, None)
            self.bid = UUID(
                str(
                    save(
                        self.tenant.pk, None, self.grant.pk, user.pk, uuid4(), branch()
                    )["id"]
                )
            )
            self.other = UUID(
                str(
                    save(
                        self.tenant.pk,
                        None,
                        self.grant.pk,
                        user.pk,
                        uuid4(),
                        dict(branch(), name="Other"),
                    )["id"]
                )
            )
        self.url = f"/api/v1/management/{self.grant.pk}/partners/{self.bid}/2024-02/"
        self.owner = user
        self.credentials = {"username": user.username, "password": password}
        self.assertEqual(
            self.client.post("/owner/", self.credentials, secure=True).status_code, 302
        )

    def post(
        self,
        revision: int,
        data: dict[str, Any],
        key: UUID | None = None,
        expected: int = 200,
        url: str = "",
    ) -> dict[str, Any]:
        r = self.client.post(
            url or self.url,
            dict(data, revision=revision),
            secure=True,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(key or uuid4()),
        )
        self.assertEqual(r.status_code, expected)
        return dict(r.json())

    def test_owner(self) -> None:
        original = self.credentials["password"]
        otherpass = secrets.token_urlsafe()
        cmd = dict(
            action="partner",
            name="Second",
            username="co.owner",
            current=original,
            password=otherpass,
        )
        key = uuid4()
        added = self.post(0, cmd, key)
        self.assertEqual(added, self.post(0, cmd, key))
        self.assertEqual(len(added["partners"]), 2)
        self.assertNotIn(otherpass, str(added))
        second = added["partners"][1]["id"]
        client = Client()
        self.assertEqual(
            client.post(
                "/owner/", dict(username="co.owner", password=otherpass), secure=True
            ).status_code,
            302,
        )
        self.assertEqual(client.get(self.url, secure=True).status_code, 403)
        self.url = self.url.replace(str(self.grant.pk), second)
        self.client = client
        new = secrets.token_urlsafe()
        self.post(1, dict(cmd, current=otherpass, username="third.owner", password=new))
        self.post(
            2, dict(action="password", current="incorrect", password=new), expected=403
        )
        self.post(2, dict(action="password", current=otherpass, password=new))
        self.assertTrue(User.objects.get(username="co.owner").check_password(new))
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password(original))
        self.assertEqual(client.get(self.url, secure=True).status_code, 200)

    def test_period(self) -> None:
        owner = str(self.grant.pk)
        partner = ManagementGrant.objects.create(
            user=User.objects.create_user("second"), tenant=self.tenant, owner=True
        )
        march = self.url.replace("2024-02", "2024-03")
        april = self.url.replace("2024-02", "2024-04")
        self.post(
            0, dict(action="plan", target="both", mode="shared", slots=[]), url=april
        )
        slots = [dict(id=owner, days=7), dict(id=str(partner.pk), days=7)]
        plan: dict[str, object] = dict(
            action="plan", target="sales", mode="rotation", slots=slots
        )
        feb = self.post(1, plan)
        self.assertEqual(
            feb["sales"]["owners"],
            [owner] * 7
            + [str(partner.pk)] * 7
            + [owner] * 7
            + [str(partner.pk)] * 7
            + [owner],
        )
        self.assertEqual(feb["costs"]["mode"], "single")
        self.assertEqual(
            self.client.get(march, secure=True).json()["sales"]["mode"], "rotation"
        )
        self.assertEqual(
            self.client.get(april, secure=True).json()["sales"]["mode"], "shared"
        )
        self.assertEqual(
            self.client.get(self.url.replace("02/", "01/"), secure=True).json()[
                "sales"
            ]["mode"],
            "single",
        )
        self.post(2, dict(plan, slots=[dict(id=str(uuid4()), days=4)]), expected=422)
        self.post(2, dict(plan, target="both"))
        self.assertEqual(
            self.client.get(march, secure=True).json()["costs"]["owners"],
            schedule(plan, 31),
        )
        self.assertEqual(
            self.client.get(
                self.url.replace(str(self.bid), str(self.other)), secure=True
            ).json()["revision"],
            0,
        )

    def test_records(self) -> None:
        cmd = dict(
            action="loss", day="2024-02-29", name="Milk", amount=1200, replacement=1900
        )
        key = uuid4()
        saved = self.post(0, cmd, key)
        self.assertEqual(self.post(0, cmd, key), saved)
        self.post(0, dict(cmd, amount=1201), key, 409)
        self.post(0, cmd, expected=409)
        self.post(1, dict(cmd, amount=1.9), expected=422)
        self.post(1, dict(cmd, day="2024-03-01"), expected=422)
        for i, kind in enumerate(("purchase", "renewal", "ad"), 1):
            self.post(i, dict(cmd, action=kind, replacement=0))
        removed = self.post(
            4, dict(action="void", id=saved["rows"][0]["id"], reason="Mistake")
        )
        summary = self.client.get(self.url + "summary/", secure=True).json()
        self.assertEqual(len(summary["buckets"]), 3)
        self.assertEqual(sum(row["amount"] for row in summary["buckets"]), 3600)
        self.assertEqual(summary["rows"], [])
        self.assertEqual(len(removed["rows"]), 4)
        self.assertEqual(removed["rows"][-1]["void"], "Mistake")
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.other)
            self.assertFalse(Journal.objects.filter(branch_id=self.bid).exists())
        manager = ManagementGrant.objects.create(
            tenant=self.tenant, user=self.owner, branch_id=self.bid, owner=False
        )
        self.assertEqual(
            self.client.get(
                self.url.replace(str(self.grant.pk), str(manager.pk)), secure=True
            ).status_code,
            403,
        )

    def test_simultaneous_commands(self) -> None:
        actors = [Client(), Client()]
        for c in actors:
            self.assertEqual(
                c.post("/owner/", self.credentials, secure=True).status_code, 302
            )

        def submit(c: Client) -> int:
            try:
                return c.post(
                    self.url,
                    dict(
                        action="purchase",
                        name="Tea",
                        day="2024-02-01",
                        amount=500,
                        revision=0,
                    ),
                    secure=True,
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit, actors)), [200, 409])
        self.assertEqual(len(self.client.get(self.url, secure=True).json()["rows"]), 1)

    def test_compact_dashboard(self) -> None:
        url = self.url.replace("2024-02", "current") + "summary/"
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.bid)
            order = Order.objects.create(
                tenant=self.tenant,
                branch_id=self.bid,
                request_id=uuid4(),
                selection=uuid4(),
                digest="d" * 64,
                table_number=3,
                edition=uuid4(),
                menu_version=2,
                lines=[],
                total=4550,
            )
            shift = ShiftEvent.objects.create(
                tenant=self.tenant,
                branch_id=self.bid,
                actor=self.owner.pk,
                shift=uuid4(),
                request_id=uuid4(),
                closing=False,
            )
            Payment.objects.create(
                tenant=self.tenant,
                branch_id=self.bid,
                actor=self.owner.pk,
                order=order,
                shift=shift,
                request_id=uuid4(),
                amount=4550,
            )
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as baseline:
            first = self.client.get(url, secure=True).json()
        self.assertEqual(first["daily"][0]["total"], 4550)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.bid)
            Journal.objects.bulk_create(
                [
                    Journal(
                        tenant=self.tenant,
                        branch_id=self.bid,
                        actor=self.owner.pk,
                        revision=i + 1,
                        command=uuid4(),
                        kind="purchase",
                        day=date.fromisoformat(first["today"]),
                        digest="d" * 64,
                        data={"amount": 500, "replacement": 0, "name": "Coffee"},
                    )
                    for i in range(1000)
                ]
            )
        with self.assertNumQueries(len(baseline)):
            summary = self.client.get(url, secure=True).json()
        self.assertEqual(len(summary["buckets"]), 1)
        self.assertEqual(summary["buckets"][0]["amount"], 500000)
        self.assertEqual(summary["rows"], [])
