import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.contrib.auth.models import Permission, User
from django.core.exceptions import PermissionDenied
from django.core.management import CommandError, call_command
from django.db import connections
from django.test import Client, TransactionTestCase, override_settings
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.src.modules.platform.infrastructure.activation import claim, issue
from core.src.modules.platform.models import ActivationTrial, TrialEvent
from core.src.modules.tenancy.models import Tenant


def device_request(
    token: str, private: ec.EllipticCurvePrivateKey, attempt: str, challenge: str = ""
) -> dict[str, str]:
    step = "confirm" if challenge else "reserve"
    public = (
        private.public_key()
        .public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        .hex()
    )
    message = "\n".join(
        ["custom-cafe-trial-v1", step, attempt, public, token, challenge]
    ).encode("ascii")
    proof = private.sign(message, ec.ECDSA(hashes.SHA256())).hex()
    return dict(
        step=step,
        attempt=attempt,
        public=public,
        token=token,
        challenge=challenge,
        proof=proof,
    )


@override_settings(
    MIDDLEWARE=["api.device.require_device", *settings.MIDDLEWARE], DESKTOP_KEYS=[]
)
class ActivationTests(TransactionTestCase):
    url = "/api/v1/platform/activation/"

    def setUp(self) -> None:
        self.actor = User.objects.create_user("issuer")
        self.tenant = Tenant.objects.create(name="Cafe")
        self.actor.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="platform", codename="add_activationtrial"
            )
        )
        self.request_id = uuid4()
        self.token = issue(
            self.actor.pk, self.tenant.pk, self.request_id, "standard", "hybrid"
        )
        self.attempt = str(uuid4())
        self.device = ec.generate_private_key(ec.SECP256R1())

    def test_issue_is_restricted_and_one_time(self) -> None:
        other = User.objects.create_user("other")
        with self.assertRaises(PermissionDenied):
            issue(other.pk, self.tenant.pk, uuid4(), "pro", "online")
        with self.assertRaises(ValueError):
            issue(self.actor.pk, self.tenant.pk, self.request_id, "standard", "hybrid")
        self.assertEqual(ActivationTrial.objects.count(), 1)
        self.assertNotIn(self.token, str(ActivationTrial.objects.values().get()))
        self.assertEqual(TrialEvent.objects.count(), 1)

    def test_two_devices_one_key(self) -> None:
        devices = [self.device, ec.generate_private_key(ec.SECP256R1())]
        barrier = Barrier(2)

        def reserve(device: ec.EllipticCurvePrivateKey) -> int:
            try:
                data = device_request(self.token, device, self.attempt)
                barrier.wait(timeout=10)
                return (
                    Client()
                    .post(self.url, data, content_type="application/json", secure=True)
                    .status_code
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, devices))
        self.assertEqual(sorted(results), [200, 403])
        winner = devices[results.index(200)]
        first = device_request(self.token, winner, self.attempt)
        response = self.client.post(
            self.url, first, content_type="application/json", secure=True
        )
        challenge = response.json()["challenge"]
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotIn(self.token, str(response.json()))
        with self.assertRaises(PermissionDenied):
            claim(device_request(self.token, winner, str(uuid4())))
        with self.assertRaises(PermissionDenied):
            claim(device_request(self.token, winner, self.attempt, "a" * 64))
        with self.assertRaises(PermissionDenied):
            claim(
                device_request(
                    self.token, devices[results.index(403)], self.attempt, challenge
                )
            )
        confirm = device_request(self.token, winner, self.attempt, challenge)
        activated = claim(confirm)
        self.assertEqual(activated["state"], "active")
        self.assertEqual(claim(confirm), activated)
        self.assertEqual(claim(first), activated)
        self.assertEqual(TrialEvent.objects.count(), 3)

    def test_expired_reservation_never_reopens(self) -> None:
        data = device_request(self.token, self.device, self.attempt)
        now = timezone.now()
        challenge = claim(data, clock=lambda: now)["challenge"]
        for command in [
            data,
            device_request(self.token, self.device, self.attempt, challenge),
        ]:
            with self.assertRaises(PermissionDenied):
                claim(command, clock=lambda: now + timedelta(minutes=10))
        self.assertEqual(TrialEvent.objects.count(), 2)

    def test_transport_and_proof(self) -> None:
        data = device_request(self.token, self.device, self.attempt)
        self.assertEqual(
            self.client.post(
                self.url, data, content_type="application/json"
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get(self.url, secure=True).status_code, 404)
        self.assertEqual(
            self.client.get("/api/v1/management/session/", secure=True).status_code, 404
        )
        tampered = dict(data, attempt=str(uuid4()))
        self.assertEqual(
            self.client.post(
                self.url, tampered, content_type="application/json", secure=True
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                self.url,
                dict(data, proof="ff"),
                content_type="application/json",
                secure=True,
            ).status_code,
            403,
        )
        self.assertEqual(TrialEvent.objects.count(), 1)

    def test_public_gate_rejects_cookies_and_throttles_invalid_requests(self) -> None:
        browser = Client(enforce_csrf_checks=True)
        browser.cookies["sessionid"] = "unused"
        data = device_request(self.token, self.device, self.attempt)
        self.assertEqual(
            browser.post(
                self.url, data, content_type="application/json", secure=True
            ).status_code,
            403,
        )
        agent = Client(enforce_csrf_checks=True)
        for _ in range(30):
            self.assertEqual(
                agent.post(
                    self.url, {}, content_type="application/json", secure=True
                ).status_code,
                403,
            )
        self.assertEqual(
            agent.post(
                self.url, data, content_type="application/json", secure=True
            ).status_code,
            429,
        )
        self.assertEqual(TrialEvent.objects.count(), 1)

    def test_confirm_after_lost_response(self) -> None:
        agent = Client(enforce_csrf_checks=True)
        data = device_request(self.token, self.device, self.attempt)
        reserved = agent.post(
            self.url, data, content_type="application/json", secure=True
        ).json()
        self.assertEqual(reserved["state"], "reserved")
        command = device_request(
            self.token, self.device, self.attempt, reserved["challenge"]
        )
        agent.post(self.url, command, content_type="application/json", secure=True)
        trial = ActivationTrial.objects.get()
        self.assertIsNotNone(trial.activated)
        response = Client(enforce_csrf_checks=True).post(
            self.url, command, content_type="application/json", secure=True
        )
        self.assertEqual(
            response.json(),
            dict(state="active", plan="standard", mode="hybrid", receipt=str(trial.pk)),
        )
        self.assertEqual(TrialEvent.objects.filter(action="activated").count(), 1)

    @override_settings(PLATFORM_MFA=True)
    def test_operator_command_requires_interactive_output_and_mfa(self) -> None:
        password = secrets.token_urlsafe()
        self.actor.set_password(password)
        self.actor.save()
        device = TOTPDevice(user=self.actor, confirmed=True)
        device.save()

        class Terminal(StringIO):
            def isatty(self) -> bool:
                return True

        output = Terminal()
        args = [
            "--operator",
            self.actor.username,
            "--tenant",
            str(self.tenant.pk),
            "--request-id",
            str(uuid4()),
            "--plan",
            "pro",
            "--mode",
            "offline",
        ]
        with self.assertRaises(CommandError):
            call_command("issue_trial", *args, stdout=StringIO())
        prompt = "core.src.modules.platform.management.commands.issue_trial.getpass"
        with (
            patch(prompt, side_effect=[password, "invalid"]),
            self.assertRaises(CommandError),
        ):
            call_command("issue_trial", *args, stdout=output)
        self.assertEqual(output.getvalue(), "")
        with patch(prompt, side_effect=[password, f"{totp(device.bin_key):06d}"]):
            call_command("issue_trial", *args, stdout=output)
        self.assertTrue(output.getvalue().strip().startswith("CCT1-"))
        self.assertEqual(
            ActivationTrial.objects.filter(plan="pro", mode="offline").count(), 1
        )
