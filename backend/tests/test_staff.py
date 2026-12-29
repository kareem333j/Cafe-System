from __future__ import annotations

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import TYPE_CHECKING
from uuid import uuid4

from django.contrib.auth.models import AnonymousUser, User
from django.contrib.sessions.models import Session
from django.db import connection, transaction
from django.http import HttpRequest
from django.test import Client, TransactionTestCase
from django.utils import timezone

from core.src.modules.identity.models import BranchAccess
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as HttpResponse

BASE = "/api/v1/staff/"


class StaffTests(TransactionTestCase):
    def setUp(self) -> None:
        self.password = secrets.token_urlsafe()
        self.user = User.objects.create_user("operator", password=self.password)
        self.client = Client(enforce_csrf_checks=True)
        self.tenant = Tenant.objects.create(name="Cafe")
        self.other = Tenant.objects.create(name="Cafe")
        self.ids = [uuid4(), uuid4(), uuid4()]
        for tenant, key in zip(
            [self.tenant, self.tenant, self.other], self.ids, strict=True
        ):
            with transaction.atomic():
                bind_branch(tenant.pk, key)
                Branch.objects.create(pk=key, tenant=tenant, name="Central")
        self.grant = BranchAccess.objects.create(
            user=self.user, tenant=self.tenant, branch_id=self.ids[0], can_read=True
        )
        self.url = f"/api/v1/branches/{self.ids[0]}/"
        self.client.get(BASE + "session/", secure=True)

    def post(self, path: str, data: dict[str, str]) -> HttpResponse:
        return self.client.post(
            BASE + path + "/",
            data,
            content_type="application/json",
            secure=True,
            HTTP_ORIGIN="https://testserver",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )

    def login(self) -> HttpResponse:
        return self.post(
            "login", {"username": self.user.username, "password": self.password}
        )

    def select(self, index: int = 0) -> HttpResponse:
        return self.post("branch", {"branch_id": str(self.ids[index])})

    def test_desktop_login_routes_from_live_memberships(self) -> None:
        from core.src.modules.identity.models import ManagementGrant

        creds = {"username": self.user.username, "password": self.password}

        def enter(**extra: str) -> HttpResponse:
            return self.client.post(
                "/api/v1/management/login/",
                dict(creds, **extra),
                content_type="application/json",
                secure=True,
                HTTP_ORIGIN="https://testserver",
                HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
            )

        self.assertEqual(enter().json()["workspace"], "pos")
        self.assertNotIn("admin_device", self.client.session)
        self.assertEqual(self.client.session["branch_id"], str(self.ids[0]))
        manager = ManagementGrant.objects.create(
            user=self.user, tenant=self.tenant, owner=True
        )
        self.assertEqual(enter().json()["workspace"], "manage")
        self.assertTrue(self.client.get(BASE + "session/").json()["management"])
        self.assertTrue(
            self.client.get("/api/v1/management/session/").json()["operations"]
        )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(enter().json()["workspace"], "manage")
        self.assertFalse(
            self.client.get("/api/v1/management/session/").json()["operations"]
        )
        manager.active = False
        manager.save()
        self.assertEqual(enter().status_code, 401)
        self.assertEqual(enter(role="admin").status_code, 400)

    def test_branch_directory_constant_queries(self) -> None:
        from django.test.utils import CaptureQueriesContext

        from api.services import available_branches

        with CaptureQueriesContext(connection) as first:
            self.assertEqual(len(available_branches(self.user.pk)), 1)
        for branch in self.ids[1:]:
            BranchAccess.objects.create(
                user=self.user,
                tenant=self.other if branch == self.ids[2] else self.tenant,
                branch_id=branch,
                can_read=True,
            )
        with CaptureQueriesContext(connection) as many:
            rows = available_branches(self.user.pk)
        self.assertEqual({r["branch_id"] for r in rows}, {str(k) for k in self.ids})
        self.assertEqual(len(first), len(many))
        self.assertFalse(Branch.objects.exists())

    def test_session_flow_and_replay(self) -> None:
        self.assertTrue(self.user.password.startswith("argon2$argon2id$"))
        original = self.client.cookies["csrftoken"].value
        result = self.login()
        self.assertEqual(result.status_code, 200)
        self.assertNotEqual(self.client.cookies["csrftoken"].value, original)
        self.assertIn("no-store", result.headers["Cache-Control"])
        self.assertNotIn(self.password, result.content.decode())
        self.assertNotIn(str(self.ids[1]), result.content.decode())
        self.assertContains(result, str(self.ids[0]))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        before = self.client.cookies["sessionid"].value
        expiry = Session.objects.get(pk=before).expire_date
        self.assertEqual(self.select().status_code, 200)
        key = self.client.cookies["sessionid"].value
        self.assertNotEqual(key, before)
        self.assertFalse(Session.objects.filter(pk=before).exists())
        self.assertLessEqual(Session.objects.get(pk=key).expire_date, expiry)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.post("logout", {}).status_code, 204)
        self.assertEqual(self.post("logout", {}).status_code, 204)
        self.client.cookies["sessionid"] = key
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_scope_and_revocation(self) -> None:
        self.login()
        self.assertEqual(self.select(1).status_code, 404)
        self.assertEqual(self.select(2).status_code, 404)
        self.assertEqual(
            self.post(
                "branch",
                {"branch_id": str(self.ids[0]), "tenant_id": str(self.other.pk)},
            ).status_code,
            400,
        )
        self.select()
        BranchAccess.objects.create(
            user=self.user, tenant=self.tenant, branch_id=self.ids[1], can_read=True
        )
        self.assertEqual(
            self.client.get(f"/api/v1/branches/{self.ids[1]}/").status_code, 404
        )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.select().status_code, 404)
        self.assertNotContains(self.client.get(BASE + "session/"), str(self.ids[0]))

    def test_csrf_and_input(self) -> None:
        for route in ["login", "branch", "logout"]:
            self.assertEqual(
                self.client.post(BASE + route + "/", {}, secure=True).status_code, 403
            )
        self.assertEqual(self.post("login", {}).status_code, 400)
        self.assertEqual(self.post("branch", {"branch_id": "invalid"}).status_code, 401)
        self.assertEqual(self.client.get(BASE + "login/").status_code, 405)

    def test_password_and_expiry(self) -> None:
        self.login()
        self.select()
        Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.login()
        self.select()
        self.user.set_password(secrets.token_urlsafe())
        self.user.save()
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_uniform_rejection(self) -> None:
        wrong = self.post("login", {"username": "operator", "password": "invalid"})
        self.assertEqual(wrong.status_code, 401)
        for field in ["is_staff", "is_superuser"]:
            setattr(self.user, field, True)
            self.user.save()
            self.assertEqual(self.login().content, wrong.content)
            setattr(self.user, field, False)
        self.user.save()
        self.grant.can_read = False
        self.grant.save()
        self.assertEqual(self.login().content, wrong.content)
        self.assertEqual(
            self.post("login", {"username": "unknown", "password": "invalid"}).content,
            wrong.content,
        )

    def test_concurrent_limit(self) -> None:
        from core.src.modules.identity.infrastructure.limits import allow_attempt

        def attempt(_: int) -> bool:
            try:
                return allow_attempt("operator", "127.0.0.1")
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(9))), 5)
        self.assertEqual(self.login().status_code, 429)

    def test_explicit_switch_between_authorized_tenants(self) -> None:
        BranchAccess.objects.create(
            user=self.user, tenant=self.other, branch_id=self.ids[2], can_read=True
        )
        response = self.login()
        self.assertEqual(len(response.json()["branches"]), 2)
        self.assertEqual(self.select().status_code, 200)
        self.assertEqual(self.select(1).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.select(2).status_code, 200)
        self.assertEqual(self.client.session["tenant_id"], str(self.other.pk))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/v1/branches/{self.ids[2]}/").status_code, 200
        )
        self.assertEqual(
            self.client.get(BASE + "session/").json()["selected"], str(self.ids[2])
        )

    def test_disabled_user_and_admin_promotion(self) -> None:
        self.login()
        self.select()
        self.user.is_staff = True
        self.user.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertFalse(self.client.get(BASE + "session/").json()["authenticated"])
        self.user.is_staff = False
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.login().status_code, 401)

    def test_rate_window_recovers(self) -> None:
        from core.src.modules.identity.infrastructure.limits import allow_attempt

        now = timezone.now()
        for _ in range(5):
            self.assertTrue(allow_attempt("operator", "127.0.0.1", lambda: now))
        self.assertFalse(allow_attempt("operator", "127.0.0.2", lambda: now))
        self.assertTrue(
            allow_attempt("operator", "127.0.0.2", lambda: now + timedelta(minutes=1))
        )

    def test_only_one_selection_can_rotate_the_same_session(self) -> None:
        from threading import Barrier
        from unittest.mock import patch

        from django.contrib import auth

        self.login()
        old = self.client.cookies["sessionid"].value
        ready = Barrier(2)
        get_user = auth.get_user

        def loaded(request: HttpRequest) -> User | AnonymousUser:
            user = get_user(request)
            ready.wait(timeout=5)
            return user

        def select(_: int) -> int:
            client = Client()
            client.cookies["sessionid"] = old
            try:
                return client.post(
                    BASE + "branch/",
                    {"branch_id": str(self.ids[0])},
                    content_type="application/json",
                    secure=True,
                ).status_code
            finally:
                connection.close()

        with (
            patch("django.contrib.auth.get_user", loaded),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            self.assertEqual(sorted(pool.map(select, range(2))), [200, 401])
        self.assertEqual(Session.objects.count(), 1)
