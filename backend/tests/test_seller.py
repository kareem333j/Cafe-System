from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as HttpResponse
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import Permission, User
from django.db import connections
from django.test import Client, TransactionTestCase, override_settings
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.models import Tenant

from .test_setup import branch


@override_settings(
    MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE],
    DESKTOP_KEYS=("a" * 64,),
)
class SellerTests(TransactionTestCase):
    def setUp(self) -> None:
        self.password = secrets.token_urlsafe()
        self.user = User.objects.create_user("seller", password=self.password)
        self.user.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="platform",
                codename__in=["manage_subscriptions", "add_activationtrial"],
            )
        )
        self.device = TOTPDevice(user=self.user, confirmed=True)
        self.device.save()
        self.client = Client(enforce_csrf_checks=True)
        self.url = "/control/"
        self.assertEqual(self.client.get(self.url, secure=True).status_code, 200)
        result = self.post(
            dict(
                action="login",
                username="seller",
                password=self.password,
            )
        )
        self.assertEqual(result.status_code, 302)
        self.create = dict(
            action="issue",
            name="Demo Café",
            username="demo.owner",
            plan="standard",
            mode="hybrid",
            key=str(uuid4()),
        )

    def test_public_prices(self) -> None:
        data = dict(
            action="prices",
            key=str(uuid4()),
            revision="0",
            standard="349.75",
            pro="",
            period="year",
            currency="EGP",
        )
        self.assertEqual(self.post(data).status_code, 302)
        self.assertEqual(self.post(data).status_code, 302)
        self.assertContains(self.client.get("/", secure=True), "349.75")
        self.assertEqual(self.post(dict(data, key=str(uuid4()))).status_code, 409)
        self.assertEqual(
            self.post(
                dict(data, key=str(uuid4()), revision="1", standard="-1")
            ).status_code,
            400,
        )
        self.assertEqual(
            self.post(
                dict(data, key=str(uuid4()), revision="1", standard="")
            ).status_code,
            302,
        )
        self.assertNotContains(self.client.get("/", secure=True), "349.75")

    def post(self, data: dict[str, str], path: str = "/control/") -> HttpResponse:
        return self.client.post(
            path,
            data,
            secure=True,
            HTTP_ORIGIN="https://testserver",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )

    def test_mfa_switch_rechecks_existing_session(self) -> None:
        with override_settings(PLATFORM_MFA=True):
            self.assertEqual(self.post(self.create).status_code, 403)
            self.assertFalse(Tenant.objects.exists())
            data = dict(
                action="login", username=self.user.username, password=self.password
            )
            self.assertEqual(self.post(data).status_code, 401)
            self.assertEqual(
                self.post(
                    dict(data, otp=f"{totp(self.device.bin_key):06d}")
                ).status_code,
                302,
            )
            self.assertEqual(self.client.get(self.url, secure=True).status_code, 200)

    def test_console_enrollment_and_reset(self) -> None:
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import CommandError, call_command

        class Terminal(StringIO):
            def isatty(self) -> bool:
                return True

        prompt = "core.src.modules.platform.management.commands.create_seller.getpass"

        def change(name: str, raw: str, reset: bool = True) -> None:
            with (
                patch("builtins.input", return_value=name),
                patch(prompt, side_effect=[raw, raw]),
            ):
                call_command("create_seller", reset=reset, stdout=Terminal())

        raw = str(secrets.randbelow(100000000)).zfill(8)
        with self.assertRaises(CommandError):
            change("another", raw[:7], False)
        change("another", raw, False)
        another = User.objects.get(username="another")
        self.assertTrue(another.check_password(raw))
        self.assertFalse(TOTPDevice.objects.filter(user=another).exists())
        normal = User.objects.create_user("normal")
        with self.assertRaises(CommandError):
            change(normal.username, raw)
        change(self.user.username, raw)
        self.assertEqual(self.post(self.create).status_code, 403)
        self.assertFalse(Tenant.objects.exists())
        self.assertEqual(
            self.post(
                dict(
                    action="login", username=self.user.username, password=self.password
                )
            ).status_code,
            401,
        )
        self.assertEqual(
            self.post(
                dict(action="login", username=self.user.username, password=raw)
            ).status_code,
            302,
        )

    def test_boundary(self) -> None:
        self.assertEqual(
            self.client.get("/api/v1/management/session/", secure=True).status_code, 404
        )
        self.assertEqual(
            self.client.post(self.url, self.create, secure=True).status_code, 403
        )
        self.assertEqual(
            self.client.get(self.url, REMOTE_ADDR="192.0.2.1").status_code, 403
        )
        self.user.user_permissions.clear()
        self.assertEqual(self.post(self.create).status_code, 403)
        self.assertFalse(Tenant.objects.exists())

    def test_hybrid_upgrade(self) -> None:
        self.assertEqual(self.post(dict(self.create, mode="offline")).status_code, 200)
        tenant = Tenant.objects.get()
        change = dict(
            action="hybrid",
            tenant=str(tenant.pk),
            key=str(uuid4()),
            version="1",
            confirm=tenant.name,
            reason="owner upgrade",
        )
        self.assertContains(
            self.client.get(self.url, secure=True), 'value="hybrid" name="action"'
        )
        self.assertEqual(self.post(change).status_code, 302)
        self.assertEqual(self.post(change).status_code, 302)
        self.assertEqual(self.post(dict(change, key=str(uuid4()))).status_code, 409)
        from core.src.modules.platform.models import ActivationTrial

        self.assertEqual(ActivationTrial.objects.get().mode, "hybrid")
        tenant.refresh_from_db()
        self.assertFalse(tenant.pro_pending)
        dashboard = self.client.get(self.url, secure=True)
        self.assertContains(dashboard, "بانتظار بدء النقل من جهاز المالك")
        self.assertContains(dashboard, "ترقية من محلي إلى مزدوج")

    def test_lifecycle(self) -> None:
        response = self.post(self.create)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        token = html.split('id="trial-key">')[1].split("<")[0]
        invite = html.split('id="owner-code">')[1].split("<")[0]
        self.assertTrue(token.startswith("CCT1-"))
        self.assertIn("no-store", response["Cache-Control"])
        replay = self.post(self.create)
        self.assertNotContains(replay, token, status_code=409)
        self.assertNotContains(self.client.get(self.url, secure=True), invite)
        self.assertEqual(
            self.post(dict(self.create, key=str(uuid4()))).status_code, 409
        )
        self.assertEqual(Tenant.objects.count(), 1)
        tenant = Tenant.objects.get()
        owner = User.objects.get(username="demo.owner")
        self.assertFalse(owner.has_usable_password())
        password = secrets.token_urlsafe()
        payload = dict(
            action="redeem",
            code=invite,
            username=owner.username,
            password=password,
            confirm=password,
        )
        self.assertEqual(self.post(payload, "/control/invite/").status_code, 200)
        self.assertEqual(self.post(payload, "/control/invite/").status_code, 400)
        owner.refresh_from_db()
        self.assertTrue(owner.check_password(password))
        grant = ManagementGrant.objects.get(user=owner)
        prefix = f"/api/v1/management/{grant.pk}/"

        def station() -> Client:
            client = Client(HTTP_X_CAFE_DEVICE="a" * 64)
            client.force_login(owner)
            session = client.session
            session["admin_device"] = "password"
            session.save()
            return client

        def add(index: int) -> int:
            try:
                return (
                    station()
                    .post(
                        prefix,
                        dict(branch(), name=str(index)),
                        content_type="application/json",
                        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                    )
                    .status_code
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(add, [1, 2])), [200, 409])

        def change(action: str, version: int) -> int:
            return self.post(
                dict(
                    action=action,
                    tenant=str(tenant.pk),
                    key=str(uuid4()),
                    version=str(version),
                    confirm=tenant.name,
                    reason="requested by owner",
                )
            ).status_code

        self.assertEqual(change("offer", 1), 302)
        self.assertEqual(add(3), 409)
        client = station()
        self.assertTrue(client.get(prefix).json()["proPending"])
        self.assertEqual(
            client.post(
                prefix,
                {"action": "accept_pro"},
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY=str(uuid4()),
            ).status_code,
            200,
        )
        self.assertEqual(add(4), 200)
        self.assertEqual(change("suspend", 1), 409)
        self.assertEqual(change("suspend", 2), 302)
        self.assertEqual(client.get(prefix).status_code, 403)
        self.assertEqual(change("resume", 3), 302)
        self.assertEqual(len(station().get(prefix).json()["branches"]), 2)

    def test_replace_and_expire_invite(self) -> None:
        from django.utils import timezone

        from core.src.modules.platform.models import Subscription

        first = (
            self.post(self.create)
            .content.decode()
            .split('id="owner-code">')[1]
            .split("<")[0]
        )
        tenant = Tenant.objects.get()
        change = dict(
            action="invite",
            tenant=str(tenant.pk),
            key=str(uuid4()),
            version="1",
            confirm=tenant.name,
            reason="replace",
        )
        second = (
            self.post(change)
            .content.decode()
            .split('id="owner-code">')[1]
            .split("<")[0]
        )
        self.assertNotEqual(first, second)
        self.assertEqual(self.post(change).status_code, 409)
        password = secrets.token_urlsafe()
        data = dict(
            username="demo.owner", code=first, password=password, confirm=password
        )
        self.assertEqual(self.post(data, "/control/invite/").status_code, 400)
        Subscription.objects.update(invite_expires=timezone.now())
        self.assertEqual(
            self.post(dict(data, code=second), "/control/invite/").status_code, 400
        )
        self.assertFalse(User.objects.get(username="demo.owner").is_active)

    @override_settings(PLATFORM_MFA=True)
    def test_operator_enrollment(self) -> None:
        from base64 import b32decode
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import CommandError, call_command

        class Terminal(StringIO):
            def isatty(self) -> bool:
                return True

        output = Terminal()
        password = secrets.token_urlsafe()

        def reply(prompt: str) -> str:
            if prompt.startswith("Current"):
                secret = output.getvalue().splitlines()[-1]
                return f"{totp(b32decode(secret)):06d}"
            return password

        with self.assertRaises(CommandError):
            call_command("create_seller", stdout=StringIO())
        with (
            patch("builtins.input", return_value="new.seller"),
            patch(
                "core.src.modules.platform.management.commands.create_seller.getpass",
                side_effect=reply,
            ),
        ):
            call_command("create_seller", stdout=output)
        user = User.objects.get(username="new.seller")
        self.assertTrue(user.has_perm("platform.manage_subscriptions"))
        self.assertTrue(user.has_perm("platform.add_activationtrial"))
        self.assertFalse(user.is_superuser)
        self.assertFalse(ManagementGrant.objects.filter(user=user).exists())
