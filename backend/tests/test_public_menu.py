from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection, connections, transaction
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.infrastructure.setup import scope
from core.src.modules.tenancy.models import MenuLink, MenuSite
from worker.photos import sweep

from .test_catalog import CatalogFixture, sample
from .test_photos import sample as photo


class PublicMenuTests(CatalogFixture):
    def setUp(self) -> None:
        super().setUp()
        self.path = f"/api/v1/management/{self.grant.pk}/public-menu/{self.a}/"
        self.data: dict[str, object] = dict(
            site="Cafe1", branch="dokki", enabled=True, version=0
        )
        self.base = "/api/v1/cafe1/"
        self.menu = self.base + "branches/dokki/menu"
        self.guest = Client()

    def publish(self, prefix: str) -> None:
        url = prefix + "releases/"
        result = self.send(
            url,
            dict(
                kind="publish",
                source=None,
                version=0,
                revision=self.client.get(url).json()["revision"],
            ),
        )
        self.assertEqual(result.status_code, 200)

    def test_isolated_menus_and_private_drafts(self) -> None:
        self.assertEqual(self.guest.get(self.menu).status_code, 404)
        self.assertEqual(self.send(self.path, self.data).status_code, 200)
        self.assertEqual(self.guest.get(self.menu).status_code, 404)
        self.publish(self.first)
        grant = ManagementGrant.objects.create(
            user=self.user, tenant=self.other, owner=True
        )
        path = f"/api/v1/management/{grant.pk}/"
        route = path + f"public-menu/{self.c}/"
        self.assertEqual(self.send(route, self.data).status_code, 409)
        self.assertEqual(
            self.send(route, dict(self.data, site="cafe2")).status_code, 200
        )
        prefix = path + f"catalog/{self.c}/"
        category = self.send(prefix, dict(kind="category", name="Tea")).json()["id"]
        self.send(
            prefix,
            dict(
                kind="product", category=category, details=dict(sample(), name="Mint")
            ),
        )
        self.publish(prefix)
        a = self.guest.get(self.menu)
        b = self.guest.get(self.menu.replace("cafe1", "cafe2"))
        self.assertContains(a, "Latte")
        self.assertNotContains(a, "Mint")
        self.assertNotContains(a, "station")
        self.assertNotContains(a, str(self.a))
        self.assertContains(b, "Mint")
        self.assertNotContains(b, "Latte")
        self.assertEqual(
            self.guest.get(self.menu, HTTP_IF_NONE_MATCH=a["ETag"]).status_code, 304
        )
        self.assertEqual(
            self.guest.get(
                self.menu.replace("cafe1", "cafe2"), HTTP_IF_NONE_MATCH=a["ETag"]
            ).status_code,
            200,
        )

    def test_owner_only_stable_addresses_and_pause(self) -> None:
        self.assertEqual(self.guest.get(self.path).status_code, 403)
        self.assertEqual(
            self.send(
                self.path.replace(str(self.a), str(self.c)), self.data
            ).status_code,
            403,
        )
        for site in ("management", "admin", "ab", "a/b", "-test", "x" * 49):
            self.assertEqual(
                self.send(self.path, dict(self.data, site=site)).status_code, 400
            )
        key = str(uuid4())
        self.assertEqual(self.send(self.path, self.data, key).json(), {"version": 1})
        self.assertEqual(self.send(self.path, self.data).status_code, 409)
        self.assertEqual(
            self.send(self.path, dict(self.data, enabled=False), key).status_code, 409
        )
        self.assertEqual(
            self.send(self.path, dict(self.data, version=1, site="new")).status_code,
            409,
        )
        second = self.path.replace(str(self.a), str(self.b))
        self.assertEqual(self.send(second, self.data).status_code, 409)
        with CaptureQueriesContext(connection) as one:
            self.guest.get(self.base)
        self.assertEqual(
            self.send(second, dict(self.data, branch="giza")).status_code, 200
        )
        with CaptureQueriesContext(connection) as two:
            self.assertEqual(len(self.guest.get(self.base).json()["branches"]), 2)
        self.assertEqual(len(one), len(two))
        self.publish(self.first)
        tag = self.guest.get(self.menu)["ETag"]
        self.assertEqual(
            self.send(self.path, dict(self.data, version=1, enabled=False)).status_code,
            200,
        )
        self.assertEqual(self.send(self.path, self.data, key).json(), {"version": 1})
        self.assertEqual(
            self.guest.get(self.menu, HTTP_IF_NONE_MATCH=tag).status_code, 404
        )
        self.assertNotContains(self.guest.get(self.base), "dokki")
        self.assertFalse(self.client.get(self.path).json()["enabled"])

    @override_settings(
        MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE], DESKTOP_KEYS=[]
    )
    def test_gate_only_allows_public_reads(self) -> None:
        with self.settings(MIDDLEWARE=settings.MIDDLEWARE[1:]):
            self.assertEqual(self.send(self.path, self.data).status_code, 200)
        self.assertEqual(self.guest.get(self.base).status_code, 200)
        for path in (
            self.path,
            "/api/v1/management/session/",
            "/api/v1/staff/session/",
            self.base + "orders/",
        ):
            self.assertEqual(self.guest.get(path).status_code, 404)
        self.assertEqual(self.guest.post(self.base).status_code, 404)

    def test_public_photo_checks_visibility_and_scope(self) -> None:
        upload = self.client.post(
            self.first + "photos/",
            {"photo": SimpleUploadedFile("drink.png", photo())},
            HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        ).json()
        self.assertEqual(sweep(), 1)
        self.assertEqual(
            self.send(
                self.first,
                dict(
                    kind="product",
                    id=self.product,
                    category=self.category,
                    version=1,
                    details=dict(sample(), image=upload["id"] + ":cut"),
                ),
            ).status_code,
            200,
        )
        self.publish(self.first)
        self.send(self.path, self.data)
        listing = self.guest.get(self.menu)
        self.assertNotContains(listing, upload["id"])
        url = f"{self.menu}/{listing.json()['id']}/{self.product}/160.webp/"
        result = self.guest.get(url)
        self.assertEqual(result["Content-Type"], "image/webp")
        self.assertEqual(
            self.guest.get(url.replace("160.webp", "161.webp")).status_code, 404
        )
        self.assertEqual(
            self.guest.get(url.replace(self.product, str(uuid4()))).status_code, 404
        )
        self.send(
            self.path.replace(str(self.a), str(self.b)), dict(self.data, branch="giza")
        )
        self.assertEqual(
            self.send(self.second, dict(self.copy, version=2)).status_code, 200
        )
        self.publish(self.second)
        self.assertEqual(self.guest.get(url.replace("dokki", "giza")).status_code, 404)
        self.assertEqual(
            self.send(
                self.first,
                dict(kind="state", id=self.product, version=2, state="hidden"),
            ).status_code,
            200,
        )
        self.assertNotContains(self.guest.get(self.menu), "Latte")
        self.assertEqual(
            self.guest.get(url, HTTP_IF_NONE_MATCH=result["ETag"]).status_code, 404
        )

    def test_database_boundary_and_branch_manager(self) -> None:
        manager = ManagementGrant.objects.create(
            user=self.user, tenant=self.tenant, branch_id=self.a, owner=False
        )
        path = self.path.replace(str(self.grant.pk), str(manager.pk))
        self.assertEqual(self.send(path, self.data).status_code, 403)
        self.assertEqual(self.send(self.path, self.data).status_code, 200)
        self.assertFalse(MenuSite.objects.exists())
        self.assertFalse(MenuLink.objects.exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            scope(self.tenant.pk, self.grant.pk, None)
            MenuLink.objects.create(
                site_id=self.tenant.pk, branch_id=self.c, slug="cross", version=1
            )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(self.client.get(self.path).status_code, 403)

    def test_page_escapes_names_and_respects_pause(self) -> None:
        self.tenant.name = "</script><img src=x>"
        self.tenant.save()
        self.send(self.path, self.data)
        page = self.guest.get(self.base + "menu")
        self.assertContains(page, 'id="menu-directory"')
        self.assertNotContains(page, self.tenant.name)
        self.send(self.path, dict(self.data, enabled=False, version=1))
        self.assertEqual(
            self.guest.get(
                self.base + "menu", HTTP_IF_NONE_MATCH=page["ETag"]
            ).status_code,
            404,
        )

    def test_concurrent_reservation(self) -> None:
        grant = ManagementGrant.objects.create(
            user=self.user, tenant=self.other, owner=True
        )
        other = Client()
        other.force_login(self.user)
        session = other.session
        session["admin_device"] = self.client.session["admin_device"]
        session.save()
        barrier = Barrier(2)

        def attempt(client: Client, path: str) -> int:
            try:
                barrier.wait(timeout=10)
                return client.post(
                    path,
                    self.data,
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(attempt, self.client, self.path)
            second = pool.submit(
                attempt, other, f"/api/v1/management/{grant.pk}/public-menu/{self.c}/"
            )
            self.assertEqual(sorted([first.result(), second.result()]), [200, 409])
