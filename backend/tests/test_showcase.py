import secrets
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.test import Client, TransactionTestCase, override_settings

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.infrastructure.setup import save, scope
from core.src.modules.tenancy.models import Tenant

from .test_setup import branch


@override_settings(MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE])
class ShowcaseTests(TransactionTestCase):
    def test_public_boundaries(self) -> None:
        for route in (
            "/",
            "/demo/",
            "/demo/shell/demo.js",
            "/demo/media/latte-320.webp",
            "/owner/",
        ):
            self.assertEqual(self.client.get(route, secure=True).status_code, 200)
        for path in ("/demo/shell/main.js", "/manage/", "/api/v1/management/session/"):
            self.assertEqual(self.client.get(path, secure=True).status_code, 404)
        self.assertEqual(
            Client(enforce_csrf_checks=True).post("/owner/", secure=True).status_code,
            403,
        )

    def test_owner_isolation(self) -> None:
        password = secrets.token_urlsafe()
        user = User.objects.create_user("reader", password=password)
        login = {"username": user.username, "password": password}
        self.assertEqual(
            self.client.post("/owner/", login, secure=True).status_code, 401
        )
        cafe = Tenant.objects.create(name="MyBeans", plan="standard")
        own = ManagementGrant.objects.create(user=user, tenant=cafe, owner=True)
        with transaction.atomic():
            scope(cafe.pk, own.pk, None)
            save(cafe.pk, None, own.pk, user.pk, uuid4(), branch())
        other = ManagementGrant.objects.create(
            user=User.objects.create_user("other"),
            tenant=Tenant.objects.create(name="SecretBeans"),
            owner=True,
        )
        self.assertEqual(
            self.client.post("/owner/", login, secure=True).status_code, 302
        )
        self.assertContains(self.client.get("/owner/", secure=True), "Dokki")
        self.assertEqual(
            self.client.get(
                "/owner/", {"cafe": str(other.pk)}, secure=True
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/owner/", {"branch": str(other.pk)}, secure=True
            ).status_code,
            403,
        )
        session = "/api/v1/management/session/"
        entry = self.client.get(session, secure=True)
        self.assertEqual(entry.status_code, 200)
        self.assertEqual([row["id"] for row in entry.json()["grants"]], [str(own.pk)])
        self.assertContains(self.client.get("/owner/", secure=True), "/manage/assets/")
        self.assertEqual(
            self.client.get(f"/api/v1/management/{other.pk}/", secure=True).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/v1/management/login/", secure=True).status_code, 404
        )
        cafe.suspended = True
        cafe.save()
        self.assertEqual(self.client.get("/owner/", secure=True).status_code, 403)
