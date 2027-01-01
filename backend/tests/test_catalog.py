from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as HttpResponse
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import IntegrityError, connection, transaction
from django.test import Client, TransactionTestCase
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.src.modules.catalog.models import Product
from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant


def sample() -> dict[str, object]:
    return dict(
        name="Latte",
        description="Cold",
        allergens="Milk",
        station="bar",
        price=6000,
        state="available",
        sizes=[{"name": "Large", "price": 7500}],
        extras=[{"name": "Shot", "price": 1000, "limit": 2, "available": True}],
        notes=True,
        image="latte",
    )


class CatalogFixture(TransactionTestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user("owner")
        device = TOTPDevice(user=self.user, confirmed=True)
        device.save()
        self.tenant = Tenant.objects.create(name="Cafe")
        self.other = Tenant.objects.create(name="Cafe")
        self.grant = ManagementGrant.objects.create(
            user=self.user, tenant=self.tenant, owner=True
        )
        self.a, self.b, self.c = uuid4(), uuid4(), uuid4()
        for tenant, key in [
            (self.tenant, self.a),
            (self.tenant, self.b),
            (self.other, self.c),
        ]:
            with transaction.atomic():
                bind_branch(tenant.pk, key)
                Branch.objects.create(pk=key, tenant=tenant, name="Central")
        self.client.force_login(self.user)
        session = self.client.session
        session["admin_device"] = device.pk
        session.save()
        self.url = f"/api/v1/management/{self.grant.pk}/catalog/"
        self.first = self.url + str(self.a) + "/"
        self.second = self.url + str(self.b) + "/"
        self.category = self.send(
            self.first, dict(kind="category", name="Coffee")
        ).json()["id"]
        self.product = self.send(
            self.first, dict(kind="product", category=self.category, details=sample())
        ).json()["id"]
        self.copy = dict(
            kind="copy", source=str(self.a), id=self.product, version=1, changes={}
        )

    def send(self, url: str, data: dict[str, object], key: str = "") -> HttpResponse:
        return self.client.post(
            url,
            data,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
        )


class CatalogTests(CatalogFixture):
    def test_bulk_is_atomic_scoped_and_retryable(self) -> None:
        from django.test.utils import CaptureQueriesContext

        rows = [
            dict(category=self.category, details={**sample(), "name": f"Drink {i}"})
            for i in range(50)
        ]
        body: dict[str, object] = dict(kind="bulk", items=rows)
        key = str(uuid4())
        with CaptureQueriesContext(connection) as queries:
            response = self.send(self.first, body, key)
        self.assertEqual(response.status_code, 200)
        inserts = [q for q in queries if 'INSERT INTO "catalog_product"' in q["sql"]]
        self.assertEqual(len(inserts), 1)
        self.assertEqual(self.send(self.first, body, key).json(), response.json())
        self.assertEqual(self.send(self.first, body).status_code, 409)
        self.assertEqual(self.send(self.second, body).status_code, 404)
        self.assertEqual(len(self.client.get(self.first).json()["items"]), 51)
        self.assertEqual(len(self.client.get(self.second).json()["items"]), 0)
        rows[0]["details"]["name"] = "Another"
        self.assertEqual(self.send(self.first, body, key).status_code, 409)
        rows.append(rows[0])
        self.assertEqual(self.send(self.first, body).status_code, 400)

    def test_bad_bulk_row_does_not_insert_the_first(self) -> None:
        valid = dict(category=self.category, details={**sample(), "name": "Fresh"})
        cases: list[tuple[dict[str, object], int]] = [
            ({"price": -1}, 400),
            ({"name": "fresh"}, 409),
            ({"image": f"{uuid4()}:full"}, 404),
        ]
        for invalid, code in cases:
            result = self.send(
                self.first,
                dict(
                    kind="bulk",
                    items=[
                        valid,
                        dict(
                            category=self.category,
                            details={**sample(), "name": "Second", **invalid},
                        ),
                    ],
                ),
            )
            self.assertEqual(result.status_code, code)
        self.assertEqual(len(self.client.get(self.first).json()["items"]), 1)

    def test_copy_is_explicit_and_independent(self) -> None:
        self.assertEqual(self.client.get(self.second).json()["items"], [])
        key = str(uuid4())
        result = self.send(self.second, self.copy, key)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.send(self.second, self.copy, key).json(), result.json())
        self.assertEqual(
            self.send(
                self.second, {**self.copy, "changes": {"price": 3000}}, key
            ).status_code,
            409,
        )
        target = self.client.get(self.second).json()
        self.assertEqual(len(target["items"]), 1)
        item = target["items"][0]
        self.assertNotEqual(item["id"], self.product)
        self.assertNotEqual(item["category"], self.category)
        self.assertEqual(item["details"], sample())
        changed = {**sample(), "extras": [], "price": 8500}
        self.assertEqual(
            self.send(
                self.second,
                dict(
                    kind="product",
                    id=item["id"],
                    version=1,
                    category=item["category"],
                    details=changed,
                ),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(self.first).json()["items"][0]["details"], sample()
        )
        self.assertEqual(
            self.send(
                self.second,
                {
                    **self.copy,
                    "changes": {"name": "Mocha", "price": 8200, "extras": []},
                },
            ).status_code,
            200,
        )
        self.assertEqual(
            {
                x["details"]["price"]
                for x in self.client.get(self.second).json()["items"]
            },
            {8200, 8500},
        )

    def test_states_and_order_guard(self) -> None:
        for version, state in enumerate(
            ["unavailable", "sold_out", "hidden", "available"], 1
        ):
            self.assertEqual(
                self.send(
                    self.first,
                    dict(kind="state", id=self.product, version=version, state=state),
                ).status_code,
                200,
            )
            items = self.client.get(self.first + "?view=customer").json()["items"]
            if state == "hidden":
                self.assertEqual(items, [])
            else:
                self.assertEqual(items[0]["orderable"], state == "available")
            check = dict(
                kind="quote",
                id=self.product,
                version=version + 1,
                size="Large",
                extras={"Shot": 2},
            )
            self.assertEqual(self.send(self.second, check).status_code, 404)
            response = self.send(self.first, check)
            if state == "available":
                self.assertEqual(response.json()["price"], 9500)
            else:
                self.assertNotEqual(response.status_code, 200)

    def test_forged_scope_and_invalid_money(self) -> None:
        self.assertEqual(self.client.get(self.url + str(self.c) + "/").status_code, 403)
        self.assertEqual(
            self.send(
                self.second,
                dict(kind="product", category=self.category, details=sample()),
            ).status_code,
            404,
        )
        for price in [True, -1, 1.3]:
            self.assertEqual(
                self.send(
                    self.first,
                    dict(
                        kind="product",
                        category=self.category,
                        details={**sample(), "price": price},
                    ),
                ).status_code,
                400,
            )
        self.assertFalse(Product.objects.exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            bind_branch(self.tenant.pk, self.b)
            Product.objects.create(
                tenant=self.tenant,
                branch_id=self.b,
                category_id=self.category,
                details=sample(),
            )
        self.grant.active = False
        self.grant.save()
        grant = ManagementGrant.objects.create(
            tenant=self.tenant, user=self.user, branch_id=self.b
        )
        url = self.second.replace(str(self.grant.pk), str(grant.pk))
        self.assertEqual(self.send(url, self.copy).status_code, 403)
        self.assertEqual(self.client.get(self.first).status_code, 403)

        source = ManagementGrant.objects.create(
            tenant=self.tenant, user=self.user, branch_id=self.a
        )
        self.assertEqual(
            self.client.get(url).json()["destinations"][0]["grant"], str(source.pk)
        )
        self.assertEqual(self.send(url, self.copy).status_code, 200)
        source.active = False
        source.save()
        self.assertEqual(self.send(url, self.copy).status_code, 403)

    def test_other_tenant_and_stale_source(self) -> None:
        grant = ManagementGrant.objects.create(
            user=self.user, tenant=self.other, owner=True
        )
        url = f"/api/v1/management/{grant.pk}/catalog/{self.c}/"
        self.assertEqual(self.send(url, self.copy).status_code, 403)
        self.assertEqual(
            self.send(
                self.first,
                dict(kind="state", id=self.product, version=1, state="hidden"),
            ).status_code,
            200,
        )
        self.assertEqual(self.send(self.second, self.copy).status_code, 409)
        self.assertEqual(self.client.get(self.second).json()["categories"], [])

    def test_quote_requires_local_options(self) -> None:
        check = dict(kind="quote", id=self.product, version=1, size="Large", extras={})
        cases: list[dict[str, object]] = [
            {"size": ""},
            {"size": "Small"},
            {"extras": {"Shot": 3}},
            {"extras": {"Shot": True}},
            {"extras": {"Other": 1}},
        ]
        for overrides in cases:
            self.assertEqual(
                self.send(self.first, {**check, **overrides}).status_code, 400
            )
        self.assertEqual(
            self.send(
                self.second,
                {
                    **self.copy,
                    "changes": {
                        "sizes": [],
                        "extras": [
                            dict(name="Shot", limit=1, price=10, available=False)
                        ],
                    },
                },
            ).status_code,
            200,
        )
        item = self.client.get(self.second).json()["items"][0]
        local = {**check, "id": item["id"], "size": ""}
        self.assertEqual(self.send(self.second, local).json()["price"], 6000)
        self.assertEqual(
            self.send(self.second, {**local, "extras": {"Shot": 1}}).status_code, 400
        )

    def test_race(self) -> None:
        def submit(state: str) -> int:
            try:
                client = Client()
                client.cookies.load(self.client.cookies)
                return client.post(
                    self.first,
                    dict(kind="state", id=self.product, version=1, state=state),
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(
                sorted(pool.map(submit, ["hidden", "sold_out"])), [200, 409]
            )
