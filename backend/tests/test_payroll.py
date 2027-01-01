import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from django.contrib.auth.models import User
from django.db import connections, transaction
from django.test import Client, TransactionTestCase

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.payroll.domain.salary import RULES, salary
from core.src.modules.payroll.infrastructure.ledger import statement
from core.src.modules.payroll.models import Entry
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import save, scope
from core.src.modules.tenancy.models import Tenant

from .test_setup import branch


class Payroll(TransactionTestCase):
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
        self.url = f"/api/v1/management/{self.grant.pk}/payroll/{self.bid}/2024-02/"
        self.credentials = {"username": user.username, "password": password}
        self.assertEqual(
            self.client.post("/owner/", self.credentials, secure=True).status_code, 302
        )
        self.profile: dict[str, Any] = dict(
            action="profile",
            employee="",
            start="2024-02-15",
            end="",
            name="Hana",
            code="A",
            salary=290000,
            job="Barista",
            phone="",
            department="Bar",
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

    def setup_book(self) -> str:
        self.post(0, dict(action="department", department="Bar"))
        self.post(1, dict(action="rules", **RULES))
        return str(self.post(2, self.profile)["rows"][0]["id"])

    def test_snapshot(self) -> None:
        employee = self.setup_book()
        move = dict(
            action="move",
            employee=employee,
            type="advance",
            date="2024-02-18",
            units=5000,
            note="",
        )
        self.post(3, dict(move, units=-1), expected=422)
        key = uuid4()
        book = self.post(3, move, key)
        self.assertEqual(book, self.post(3, move, key))
        self.post(3, dict(move, units=200), key, 409)
        self.assertEqual(book["rows"][0]["net"], 145000)
        item = book["rows"][0]["items"][0]
        self.post(
            4,
            dict(
                action="reverse",
                employee=employee,
                target=item["id"],
                reason="duplicate",
            ),
        )
        closed = self.post(5, dict(action="close"))
        self.assertEqual(closed["rows"][0]["net"], 150000)
        self.post(6, move, expected=409)
        self.post(
            6,
            dict(self.profile, employee=employee, salary=700000),
            url=self.url.replace("02/", "03/"),
        )
        pay = dict(action="payment", employee=employee, method="bank", note="")
        final = self.post(7, pay)
        self.assertEqual(final["rows"], closed["rows"])
        self.assertEqual(final["paid"][employee]["amount"], 150000)
        self.post(8, pay, expected=409)
        self.assertEqual(User.objects.count(), 1)

    def test_isolation(self) -> None:
        self.setup_book()
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.other)
            self.assertFalse(Entry.objects.exists())
        self.assertFalse(
            self.client.get(
                self.url.replace(str(self.bid), str(self.other)), secure=True
            ).json()["rows"]
        )
        self.assertEqual(
            self.client.get(
                self.url.replace(str(self.bid), str(uuid4())), secure=True
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                self.url.replace(str(self.grant.pk), str(uuid4())), secure=True
            ).status_code,
            403,
        )
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.bid)
            self.assertEqual(Entry.objects.update(kind="bad"), 0)
            self.assertEqual(Entry.objects.count(), 3)
            with self.assertNumQueries(7):
                statement(
                    Entry.objects.filter(branch_id=self.bid),
                    date(2024, 2, 1),
                    date(2024, 2, 25),
                    "A",
                )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(self.client.get(self.url, secure=True).status_code, 403)

    def test_concurrent_close(self) -> None:
        self.setup_book()
        other = Client()
        other.post("/owner/", self.credentials, secure=True)

        def close(client: Client) -> int:
            try:
                return client.post(
                    self.url,
                    dict(action="close", revision=3),
                    secure=True,
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(close, [self.client, other])), [200, 409])

    def test_partial(self) -> None:
        result = salary(
            dict(self.profile, salary=300000),
            dict(RULES, basis=30),
            date(2024, 2, 1),
            date(2024, 2, 16),
            [
                dict(type=k, units=n, date=d)
                for k, n, d in [
                    ("overtime", 2, "2024-02-15"),
                    ("late", 30, "2024-02-16"),
                    ("discount", 1200, "2024-02-17"),
                ]
            ],
        )
        self.assertEqual(result["projected"], 150000 + 3750 - 625 - 1200)
        self.assertEqual(result["net"], 20000 + 3750 - 625)

    def test_directory(self) -> None:
        self.post(0, self.profile, expected=422)
        employee = self.setup_book()
        self.post(3, dict(action="department", department=" bar "), expected=409)
        book = self.post(3, dict(action="pause", employee=employee, date="2024-02-17"))
        row = book["rows"][0]
        self.assertEqual((row["days"], row["net"], row["code"]), (2, 20000, "001"))
        march = self.url.replace("02/", "03/")
        stopped = self.client.get(march, secure=True).json()
        self.assertEqual(stopped["rows"], [])
        self.assertEqual(stopped["paused"][0]["id"], employee)
        self.post(
            4,
            dict(
                action="move",
                employee=employee,
                type="bonus",
                date="2024-02-20",
                units=250,
                note="",
            ),
            expected=409,
        )
        book = self.post(4, dict(action="resume", employee=employee, date="2024-02-20"))
        self.assertEqual(book["rows"][0]["days"], 12)
        self.post(5, dict(action="department", department="Kitchen"))
        edited = self.post(
            6, dict(self.profile, employee=employee, department="Kitchen", code="999")
        )
        self.assertEqual(edited["rows"][0]["code"], "001")
        self.assertEqual(edited["rows"][0]["department"], "Kitchen")
        archived = self.post(
            7, dict(action="archive", employee=employee, date="2024-02-21")
        )
        self.assertEqual(archived["rows"][0]["days"], 3)
        self.assertEqual(self.client.get(march, secure=True).json()["rows"], [])
        new = self.post(8, dict(self.profile, name="Sara"), url=march)
        self.assertEqual(new["rows"][0]["code"], "002")
        self.assertEqual(
            self.client.get(
                self.url.replace(str(self.bid), str(self.other)), secure=True
            ).json()["departments"],
            [],
        )

    def test_resume_in_new_month(self) -> None:
        employee = self.setup_book()
        self.post(3, dict(action="pause", employee=employee, date="2024-02-18"))
        self.post(4, dict(action="close"))
        march = self.url.replace("02/", "03/")
        book = self.post(
            5, dict(action="resume", employee=employee, date="2024-03-05"), url=march
        )
        self.assertEqual(book["rows"][0]["days"], 27)
        self.assertEqual(
            self.client.get(self.url, secure=True).json()["rows"][0]["days"], 3
        )
        self.post(
            6,
            dict(action="pause", employee=employee, date="2024-03-04"),
            url=march,
            expected=422,
        )

    def test_parallel_profiles(self) -> None:
        self.post(0, dict(action="department", department="Bar"))
        other = Client()
        other.post("/owner/", self.credentials, secure=True)

        def create(client: Client) -> int:
            try:
                return client.post(
                    self.url,
                    dict(self.profile, revision=1),
                    secure=True,
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(create, [self.client, other])), [200, 409])
        book = self.client.get(self.url, secure=True).json()
        self.assertEqual([p["code"] for p in book["rows"]], ["001"])
        self.assertEqual(book["nextCode"], "002")
