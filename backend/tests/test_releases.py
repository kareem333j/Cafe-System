from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.db import DatabaseError, connection, transaction
from django.test import Client

from core.src.modules.catalog.models import MenuRelease
from core.src.modules.tenancy.infrastructure.scope import bind_branch

from .test_catalog import CatalogFixture, sample


class ReleaseTests(CatalogFixture):
    def setUp(self) -> None:
        super().setUp()
        self.url_release = self.first + "releases/"
        self.live = self.first + "published/"

    def command(self, source: str | None = None) -> dict[str, object]:
        data = self.client.get(
            self.url_release + (source + "/" if source else "")
        ).json()
        return dict(
            version=data["version"],
            revision=data["revision"],
            source=source,
            kind="restore" if source else "publish",
        )

    def change(self, number: int, price: int) -> None:
        data = dict(
            kind="product",
            id=self.product,
            version=number,
            category=self.category,
            details={**sample(), "sizes": [dict(name="Large", price=price)]},
        )
        self.assertEqual(self.send(self.first, data).status_code, 200)

    def test_lifecycle(self) -> None:
        self.assertEqual(self.client.get(self.live).status_code, 404)
        key = str(uuid4())
        body = self.command()
        first = self.send(self.url_release, body, key).json()
        self.assertEqual(first["version"], 1)
        self.assertEqual(self.send(self.url_release, body, key).json(), first)
        self.assertEqual(self.send(self.url_release, self.command()).status_code, 409)
        self.change(1, 8000)
        quote = dict(id=self.product, size="Large", extras={}, version=1)
        self.assertEqual(self.send(self.live, quote).json()["price"], 7500)
        stale = self.command()
        self.change(2, 9000)
        self.assertEqual(self.send(self.url_release, stale).status_code, 409)
        self.assertEqual(
            self.send(self.url_release, self.command(), key).status_code, 409
        )
        self.assertEqual(
            self.send(self.url_release, self.command()).json()["version"], 2
        )
        self.assertEqual(self.send(self.live, quote).status_code, 409)
        self.assertEqual(
            self.send(self.live, {**quote, "version": 2}).json()["price"], 9000
        )
        self.change(3, 9500)
        restore = self.command(first["id"])
        self.assertEqual(self.send(self.url_release, restore).json()["version"], 3)
        self.assertEqual(
            self.send(self.live, {**quote, "version": 3}).json()["price"], 7500
        )
        review = self.client.get(self.url_release).json()
        self.assertEqual(review["history"][0]["restored_from"], 1)
        self.assertEqual(
            review["candidate"]["items"][0]["details"]["sizes"][0]["price"], 9500
        )
        self.assertEqual(self.send(self.url_release, body, key).json(), first)

    def test_stock_survives_restore(self) -> None:
        first = self.send(self.url_release, self.command()).json()
        self.change(1, 8800)
        self.send(self.url_release, self.command())
        self.send(
            self.first, dict(kind="state", id=self.product, version=2, state="sold_out")
        )
        self.assertEqual(
            self.send(self.url_release, self.command(first["id"])).status_code, 200
        )
        self.assertFalse(
            self.client.get(self.live).json()["menu"]["items"][0]["orderable"]
        )
        self.assertEqual(
            self.send(
                self.live, dict(id=self.product, size="Large", extras={}, version=3)
            ).status_code,
            409,
        )
        self.send(
            self.first, dict(kind="state", id=self.product, version=3, state="hidden")
        )
        self.assertEqual(self.client.get(self.live).json()["menu"]["items"], [])

    def test_history_is_scoped_and_immutable(self) -> None:
        first = self.send(self.url_release, self.command()).json()
        other = self.second + "releases/"
        self.assertEqual(self.client.get(other).json()["history"], [])
        self.assertEqual(self.client.get(other + first["id"] + "/").status_code, 404)
        self.assertEqual(self.send(other, self.command(first["id"])).status_code, 404)
        self.assertEqual(
            self.client.get(self.url + str(self.c) + "/releases/").status_code, 403
        )
        self.assertFalse(MenuRelease.objects.exists())
        with self.assertRaises(DatabaseError), transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            MenuRelease.objects.update(version=23)
        self.grant.active = False
        self.grant.save()
        self.assertEqual(self.client.get(self.live).status_code, 403)
        self.assertEqual(self.client.get(self.url_release).status_code, 403)

    def test_unready_photo_and_unauthorized_actor(self) -> None:
        from django.contrib.auth.models import User
        from django_otp.plugins.otp_totp.models import TOTPDevice

        from core.src.modules.catalog.models import Product

        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            Product.objects.filter(pk=self.product).update(
                details={**sample(), "image": str(uuid4()) + ":full"}
            )
        command = self.command()
        self.assertEqual(self.send(self.url_release, command).status_code, 404)
        self.assertEqual(self.client.get(self.url_release).json()["history"], [])
        other = User.objects.create_user("outsider")
        device = TOTPDevice.objects.create(user=other, confirmed=True)
        self.client.force_login(other)
        session = self.client.session
        session["admin_device"] = device.pk
        session.save()
        self.assertEqual(self.send(self.url_release, command).status_code, 403)
        self.assertEqual(self.client.get(self.url_release).status_code, 403)

    def test_publish_race(self) -> None:
        command = self.command()

        def submit(key: str) -> int:
            try:
                client = Client()
                client.cookies.load(self.client.cookies)
                return client.post(
                    self.url_release,
                    command,
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=key,
                ).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(
                sorted(pool.map(submit, [str(uuid4()), str(uuid4())])), [200, 409]
            )
        self.assertEqual(len(self.client.get(self.url_release).json()["history"]), 1)
