from __future__ import annotations

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import time
from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from django.db import connection, transaction
from django.test import Client, override_settings
from django.utils import timezone

from core.src.modules.catalog.models import FavoriteEvent
from core.src.modules.floor.models import Visit
from core.src.modules.identity.models import BranchAccess, Challenge, Customer
from core.src.modules.orders.models import Order, OrderEvent
from core.src.modules.pricing.domain.charges import charges
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch

from .test_catalog import CatalogFixture

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

PHONE = "+201000000000"
PIN = f"{secrets.randbelow(1000000):06d}"


def preview() -> dict[str, str]:
    return dict(
        CUSTOMER_PHONE_KEY=Fernet.generate_key().decode(),
        CUSTOMER_INDEX_KEY=secrets.token_hex(32),
        CUSTOMER_PREVIEW_PHONE=PHONE,
        CUSTOMER_PREVIEW_CODE=PIN,
    )


@override_settings(**preview())
class CustomerTests(CatalogFixture):
    def setUp(self) -> None:
        super().setUp()
        self.guest = Client()
        self.account = "/api/v1/customer/"
        self.raw = secrets.token_urlsafe()
        self.registration: dict[str, object] = dict(
            action="register", phone="٠١٠٠٠٠٠٠٠٠٠", password=self.raw
        )
        self.floor = f"/api/v1/management/{self.grant.pk}/floor/{self.a}/"
        self.code = self.create_code(self.floor)
        self.nonce = self.enter(self.code)

    def create_code(self, url: str) -> str:
        self.send(url, dict(kind="area", name="Hall", version=0))
        area = self.client.get(url).json()["areas"][0]["id"]
        self.send(url, dict(kind="batch", area=area, start=1, count=1, version=1))
        return str(self.client.get(url).json()["codes"][0]["token"])

    def enter(self, code: str) -> str:
        result = self.guest.post(
            "/api/v1/scan/", dict(token=code), content_type="application/json"
        )
        return str(result.json()["nonce"])

    def get(self) -> Response:
        return self.guest.get(self.account, HTTP_X_SELECTION=self.nonce)

    def command(self, data: dict[str, object], key: str = "") -> Response:
        return self.guest.post(
            self.account,
            data,
            content_type="application/json",
            HTTP_X_SELECTION=self.nonce,
            HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
        )

    def register(self) -> None:
        self.assertEqual(self.command(self.registration).json()["state"], "verify")
        self.assertEqual(
            self.command(dict(action="verify", code=PIN)).json()["state"], "ok"
        )

    def test_registration_login_and_publication(self) -> None:
        self.assertEqual(self.get().json()["state"], "welcome")
        old = self.guest.session.session_key
        self.register()
        self.assertNotEqual(self.guest.session.session_key, old)
        self.assertEqual(self.get().json()["state"], "empty")
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            user = Customer.objects.get()
            self.assertNotIn(PHONE.encode(), bytes(user.encrypted_phone))
            self.assertTrue(user.password.startswith("argon2"))
            self.assertTrue(Challenge.objects.get().consumed)
        self.assertFalse(Customer.objects.exists())
        review = self.client.get(self.first + "releases/").json()
        self.send(
            self.first + "releases/",
            dict(kind="publish", source=None, version=0, revision=review["revision"]),
        )
        self.assertEqual(
            self.get().json()["menu"]["items"][0]["details"]["name"], "Latte"
        )
        self.send(
            self.first, dict(kind="state", state="hidden", id=self.product, version=1)
        )
        self.assertEqual(self.get().json()["menu"]["items"], [])
        self.assertEqual(self.command(dict(action="logout")).json()["state"], "logout")
        self.assertEqual(self.get().json()["state"], "welcome")
        self.assertEqual(
            self.command(dict(action="verify", code=PIN)).json()["state"],
            "invalid_code",
        )
        self.assertEqual(
            self.command(dict(action="login", phone=PHONE, password=self.raw)).json()[
                "state"
            ],
            "ok",
        )
        self.assertEqual(self.get().json()["state"], "menu")
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            Customer.objects.update(active=False)
        self.assertEqual(self.get().json()["state"], "welcome")

    def test_challenge_expiry_limits_and_retries(self) -> None:
        key = str(uuid4())
        self.command(self.registration, key)
        self.assertEqual(self.command(self.registration, key).json()["state"], "verify")
        self.assertEqual(
            self.command(
                {**self.registration, "password": secrets.token_urlsafe()}, key
            ).json()["state"],
            "stale",
        )
        wrong = str((int(PIN) + 1) % 1000000).zfill(6)
        for _ in range(5):
            self.assertEqual(
                self.command(dict(action="verify", code=wrong)).json()["state"],
                "invalid_code",
            )
        self.assertEqual(
            self.command(dict(action="verify", code=PIN)).json()["state"],
            "invalid_code",
        )
        self.command(self.registration)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            Challenge.objects.update(expires=timezone.now())
        self.assertEqual(
            self.command(dict(action="verify", code=PIN)).json()["state"],
            "invalid_code",
        )

    def test_concurrent_verification_creates_one_account(self) -> None:
        other = Client()
        nonce = other.post(
            "/api/v1/scan/", dict(token=self.code), content_type="application/json"
        ).json()["nonce"]
        self.assertEqual(self.command(self.registration).json()["state"], "verify")
        self.assertEqual(
            other.post(
                self.account,
                self.registration,
                content_type="application/json",
                HTTP_X_SELECTION=nonce,
                HTTP_IDEMPOTENCY_KEY=str(uuid4()),
            ).json()["state"],
            "verify",
        )

        def submit(pair: tuple[Client, str]) -> str:
            client, selection = pair
            try:
                return str(
                    client.post(
                        self.account,
                        dict(action="verify", code=PIN),
                        content_type="application/json",
                        HTTP_X_SELECTION=selection,
                        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                    ).json()["state"]
                )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, [(self.guest, self.nonce), (other, nonce)]))
        self.assertCountEqual(results, ["ok", "invalid_code"])
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            self.assertEqual(Customer.objects.count(), 1)

    def test_scope_and_second_device(self) -> None:
        from core.src.modules.identity.models import ManagementGrant

        self.register()
        guest = Client()
        nonce = guest.post(
            "/api/v1/scan/", dict(token=self.code), content_type="application/json"
        ).json()["nonce"]
        self.assertEqual(
            guest.get(self.account, HTTP_X_SELECTION=nonce).json()["state"], "welcome"
        )
        code = self.create_code(self.floor.replace(str(self.a), str(self.b)))
        current = self.enter(code)
        self.assertEqual(self.get().status_code, 403)
        self.nonce = current
        self.assertEqual(self.get().json()["state"], "empty")
        grant = ManagementGrant.objects.create(
            user=self.user, tenant=self.other, owner=True
        )
        self.nonce = self.enter(
            self.create_code(f"/api/v1/management/{grant.pk}/floor/{self.c}/")
        )
        self.assertEqual(self.get().json()["state"], "welcome")
        self.assertEqual(
            self.guest.get(
                self.account + "history/", HTTP_X_SELECTION=self.nonce
            ).status_code,
            403,
        )
        self.assertEqual(
            self.command(dict(action="login", phone=PHONE, password=self.raw)).json()[
                "state"
            ],
            "denied",
        )
        self.register()

    def test_requires_selected_live_table(self) -> None:
        self.send(self.floor, dict(kind="mode", version=2, mode="shared"))
        self.assertEqual(self.get().status_code, 403)
        self.nonce = self.enter(self.client.get(self.floor).json()["codes"][0]["token"])
        self.assertEqual(self.get().status_code, 403)
        self.assertEqual(self.command(self.registration).status_code, 403)

    @override_settings(CUSTOMER_PREVIEW_CODE="")
    def test_no_delivery(self) -> None:
        self.assertEqual(self.command(self.registration).status_code, 503)

    def test_cart_scope_prices_and_availability(self) -> None:
        review = self.client.get(self.first + "releases/").json()
        self.send(
            self.first + "releases/",
            dict(kind="publish", source=None, version=0, revision=review["revision"]),
        )
        line = dict(id=self.product, size="Large", extras={"Shot": 2}, quantity=2)

        def price(*lines: dict[str, object], version: int = 1) -> Response:
            return self.guest.post(
                self.account + "quote/",
                dict(version=version, lines=lines),
                content_type="application/json",
                HTTP_X_SELECTION=self.nonce,
            )

        self.assertEqual(price(line).status_code, 403)
        self.register()
        more: dict[str, object] = dict(line, extras={}, quantity=1)
        result = price(line, more)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["total"], 26500)
        self.assertEqual(result.json()["lines"], [19000, 7500])
        self.assertEqual(price(line, more).json(), result.json())
        self.assertEqual(price(line, version=2).status_code, 409)
        changes: list[dict[str, object]] = [
            dict(quantity=True),
            dict(quantity=0),
            dict(price=1),
            dict(extras={"Shot": 3}),
            dict(size="Small"),
        ]
        for change in changes:
            self.assertEqual(price({**line, **change}).status_code, 422)
        self.assertEqual(price(dict(line, id=str(uuid4()))).status_code, 409)

        def concurrent_review() -> Response:
            try:
                return price(line, more)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(concurrent_review)
            self.send(
                self.first,
                dict(kind="state", state="sold_out", id=self.product, version=1),
            )
            raced = future.result()
        self.assertIn(raced.status_code, (200, 409))
        if raced.status_code == 200:
            self.assertEqual(raced.json(), result.json())
        else:
            self.assertNotIn("total", raced.json())
        self.assertEqual(price(line).status_code, 409)
        self.assertNotIn("total", price(line).json())
        self.nonce = self.enter(
            self.create_code(self.floor.replace(str(self.a), str(self.b)))
        )
        self.assertEqual(price(line).status_code, 409)

    def test_favorites(self) -> None:
        url = self.account + "favorites/"

        def saved() -> Response:
            return self.guest.get(url, HTTP_X_SELECTION=self.nonce)

        self.assertEqual(saved().status_code, 403)
        self.register()
        review = self.client.get(self.first + "releases/").json()
        self.send(
            self.first + "releases/",
            dict(kind="publish", source=None, version=0, revision=review["revision"]),
        )
        key = str(uuid4())
        data = dict(
            id=self.product, version=0, menuVersion=1, size="Large", extras={"Shot": 1}
        )

        def save(payload: dict[str, object], request_key: str = key) -> Response:
            return self.guest.post(
                url,
                payload,
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY=request_key,
                HTTP_X_SELECTION=self.nonce,
            )

        self.assertEqual(save(dict(data, note="private")).status_code, 400)
        self.assertEqual(save(dict(data, menuVersion=0)).status_code, 409)
        self.assertEqual(save(data).status_code, 200)
        self.assertEqual(save(data).status_code, 200)
        self.assertEqual(save(dict(data, extras={})).status_code, 409)
        self.assertEqual(save(data, str(uuid4())).status_code, 409)
        self.assertEqual(
            saved().json()["items"],
            [
                dict(
                    id=str(self.product),
                    version=1,
                    selection=dict(size="Large", extras={"Shot": 1}),
                    notify=False,
                    state="available",
                )
            ],
        )
        original = self.guest, self.nonce
        self.guest = Client()
        self.nonce = self.enter(self.code)
        self.registration["phone"] = "01000000001"
        with override_settings(CUSTOMER_PREVIEW_PHONE="+201000000001"):
            self.register()
        self.assertEqual(saved().json()["items"], [])
        self.guest, self.nonce = original
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            self.assertEqual(FavoriteEvent.objects.count(), 1)
            bind_branch(self.tenant.pk, self.b)
            self.assertFalse(FavoriteEvent.objects.exists())
            bind_branch(self.other.pk, self.c)
            self.assertFalse(FavoriteEvent.objects.exists())
        watch = dict(id=self.product, version=1, notify=True)
        self.assertEqual(save(watch, str(uuid4())).status_code, 409)
        for number, state in enumerate(["sold_out", "hidden", "available"], 1):
            self.assertEqual(
                self.send(
                    self.first,
                    dict(kind="state", id=self.product, version=number, state=state),
                ).status_code,
                200,
            )
            if state == "sold_out":
                self.assertEqual(save(watch, str(uuid4())).status_code, 200)
                self.assertEqual(saved().json()["items"][0]["state"], state)
            elif state == "hidden":
                self.assertEqual(saved().json()["items"], [])
        self.assertTrue(saved().json()["items"][0]["notify"])
        self.assertEqual(
            save(
                dict(id=self.product, version=2, remove=True), str(uuid4())
            ).status_code,
            200,
        )
        self.assertEqual(save(data).status_code, 200)
        self.assertIsNone(saved().json()["items"][0]["selection"])

    def test_submit_recover_and_receive(self) -> None:
        url = self.account + "orders/"
        key = str(uuid4())
        self.register()
        review = self.client.get(self.first + "releases/").json()
        self.send(
            self.first + "releases/",
            dict(kind="publish", source=None, version=0, revision=review["revision"]),
        )
        basket = dict(
            version=1,
            lines=[dict(id=self.product, size="Large", extras={"Shot": 1}, quantity=2)],
        )
        policy = dict(
            discount="10", service="10", tax="5", tax_service=True, enabled=True
        )
        self.assertEqual(charges(14000, policy)["total"], 14553)
        self.assertEqual(charges(5, policy)["discount"], 1)

        def quote() -> Response:
            return self.guest.post(
                self.account + "quote/",
                basket,
                content_type="application/json",
                HTTP_X_SELECTION=self.nonce,
            )

        self.assertNotIn("quote", quote().json())
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            Branch.objects.filter(pk=self.a).update(
                order_policy=policy, timezone="UTC", opens=time.min, closes=time.max
            )
        priced = quote().json()
        payload = dict(cart=basket, quote=priced["quote"], notes=["س" * 250])

        def submit(data: dict[str, object]) -> Response:
            return self.guest.post(
                url,
                data,
                content_type="application/json",
                HTTP_X_SELECTION=self.nonce,
                HTTP_IDEMPOTENCY_KEY=key,
            )

        self.assertEqual(submit(dict(payload, notes=["س" * 251])).status_code, 422)
        with patch("api.order_service.serving", return_value=False):
            self.assertEqual(submit(payload).json()["state"], "closed")
        self.assertEqual(
            submit(dict(payload, cart=dict(basket, version=2))).status_code, 409
        )
        with patch("api.order_service.Records.submit", side_effect=ValueError):
            self.assertEqual(submit(payload).status_code, 422)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            self.assertFalse(Visit.objects.exists())
            Branch.objects.filter(pk=self.a).update(version=2)
        self.assertEqual(submit(payload).json()["state"], "changed")
        payload["quote"] = quote().json()["quote"]

        first_client, first_nonce = self.guest, self.nonce
        self.guest = Client()
        self.nonce = self.enter(self.code)
        self.registration["phone"] = "01000000001"
        with override_settings(CUSTOMER_PREVIEW_PHONE="+201000000001"):
            self.register()
        other_payload = dict(payload, quote=quote().json()["quote"])
        clients = [first_client, self.guest]
        nonces = [first_nonce, self.nonce]
        attempts = [payload, other_payload]
        keys = [key, str(uuid4())]

        def race(i: int) -> Response:
            client = clients[i]
            try:
                return client.post(
                    url,
                    attempts[i],
                    content_type="application/json",
                    HTTP_X_SELECTION=nonces[i],
                    HTTP_IDEMPOTENCY_KEY=keys[i],
                )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(race, range(2)))
        self.assertCountEqual([r.status_code for r in results], [200, 409])
        index = next(i for i, r in enumerate(results) if r.status_code == 200)
        key = keys[index]
        self.guest, self.nonce = clients[index], nonces[index]
        payload = attempts[index]
        self.assertEqual(
            clients[1 - index].get(url, HTTP_IDEMPOTENCY_KEY=key).status_code, 404
        )
        self.assertEqual(results[1 - index].json(), {"state": "occupied"})
        saved = results[index].json()
        self.assertEqual(saved["total"], priced["bill"]["total"])
        self.assertEqual(submit(payload).json(), saved)
        self.assertEqual(submit(dict(payload, notes=["Other"])).status_code, 409)
        self.assertEqual(Client().get(url, HTTP_IDEMPOTENCY_KEY=key).status_code, 403)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            self.assertEqual(Visit.objects.count(), 1)
            self.assertEqual(Order.objects.count(), 1)
            self.assertEqual(OrderEvent.objects.count(), 1)
            bind_branch(self.tenant.pk, self.b)
            self.assertFalse(Order.objects.exists())
            bind_branch(self.other.pk, self.c)
            self.assertFalse(OrderEvent.objects.exists())
        staff = Client()
        staff.force_login(self.user)
        session = staff.session
        session.update(dict(tenant_id=str(self.tenant.pk), branch_id=str(self.a)))
        session.save()
        queue = f"/api/v1/staff/{self.a}/orders/"
        access = BranchAccess.objects.create(
            user=self.user, tenant=self.tenant, branch_id=self.a, can_read=True
        )
        self.assertEqual(staff.get(queue).status_code, 403)
        access.can_receive_orders = True
        access.save()
        self.assertEqual(staff.get(queue).json()["orders"], [saved])
        self.assertEqual(
            staff.get(queue.replace(str(self.a), str(self.b))).status_code, 403
        )
        accept_key = str(uuid4())
        for _ in range(2):
            accepted = staff.post(
                queue,
                dict(id=saved["id"], version=1),
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY=accept_key,
            )
            self.assertEqual(accepted.json()["state"], "accepted")
        self.assertEqual(staff.get(queue).json()["orders"], [])
        self.assertEqual(
            self.guest.get(url, HTTP_IDEMPOTENCY_KEY=key).json()["state"], "accepted"
        )
        access.active = False
        access.save()
        self.assertEqual(staff.get(queue).status_code, 403)

        view = url + str(saved["id"]) + "/menu/"
        self.assertEqual(self.guest.get(view).json()["version"], 1)
        self.assertEqual(self.guest.post(view).status_code, 405)
        self.assertEqual(clients[1 - index].get(view).status_code, 403)
        self.assertEqual(Client().get(view).status_code, 403)
        self.assertEqual(self.guest.get(view + "lines/50/").status_code, 404)
        history = self.account + "history/"
        area = self.client.get(self.floor).json()["areas"][0]["id"]
        self.send(
            self.floor, dict(kind="batch", area=area, start=2, count=1, version=2)
        )
        token = next(
            c["token"]
            for c in self.client.get(self.floor).json()["codes"]
            if c["token"] != self.code
        )
        for i, client in enumerate(clients):
            self.guest = client
            live = self.enter(token)
            self.assertEqual(client.get(view).status_code, 403)
            self.assertEqual(
                client.get(history, HTTP_X_SELECTION=nonces[i]).status_code, 403
            )
            response = client.get(history, HTTP_X_SELECTION=live)
            self.assertEqual(response.status_code, 200)
            rows = response.json()["orders"]
            if i != index:
                self.assertEqual(rows, [])
                self.assertEqual(
                    client.get(
                        history, {"before": saved["id"]}, HTTP_X_SELECTION=live
                    ).status_code,
                    400,
                )
                continue
            self.assertEqual(len(rows), 1)
            self.assertEqual(
                client.get(
                    history, {"before": saved["id"]}, HTTP_X_SELECTION=live
                ).json()["orders"],
                [],
            )
            self.assertEqual(rows[0]["state"], "accepted")
            self.assertEqual(rows[0]["total"], saved["total"])
            self.assertEqual(rows[0]["lines"][0]["extras"], {"Shot": 1})
            self.assertNotIn("note", rows[0]["lines"][0])
            self.assertNotIn("details", rows[0]["lines"][0])
            self.assertNotIn(key, str(rows))
            self.assertEqual(
                client.post(history, HTTP_X_SELECTION=live).status_code, 403
            )
            branch_nonce = self.enter(
                self.create_code(self.floor.replace(str(self.a), str(self.b)))
            )
            self.assertEqual(
                client.get(history, HTTP_X_SELECTION=branch_nonce).json()["orders"], []
            )
