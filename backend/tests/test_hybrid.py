import json
import os
import secrets
from base64 import b64encode
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import transaction
from django.test import Client, TransactionTestCase, override_settings
from django.utils import timezone

from core.src.modules.catalog.models import Photo
from core.src.modules.identity.models import BranchAccess, ManagementGrant
from core.src.modules.platform.models import (
    ActivationTrial,
    HybridPart,
    HybridTransfer,
    Subscription,
    SubscriptionEvent,
)
from core.src.modules.reporting.infrastructure.replication import Event
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant
from worker.archive import write_archive
from worker.hybrid import PATH, advance


@override_settings(DESKTOP_KEYS=("c" * 64,))
class Hybrid(TransactionTestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user("cafe.owner")
        self.t = Tenant.objects.create(name="Roast", plan="standard")
        self.g = ManagementGrant.objects.create(
            tenant=self.t, user=self.user, owner=True
        )
        self.trial = ActivationTrial.objects.create(
            tenant=self.t,
            issuer=self.user.pk,
            request_id=uuid4(),
            fingerprint=secrets.token_hex(32),
            plan="standard",
            mode="hybrid",
            device="d",
            challenge="c",
            attempt=uuid4(),
            activated=timezone.now(),
            expires=timezone.now() + timedelta(minutes=3),
        )
        sub = Subscription.objects.create(
            trial=self.trial, owner=self.user, invite_expires=timezone.now()
        )
        SubscriptionEvent.objects.create(
            account=sub,
            operator=self.user.pk,
            request_id=uuid4(),
            action="hybrid",
            digest="a" * 64,
            version=2,
            reason="owner",
        )
        self.client = Client(HTTP_X_CAFE_DEVICE="c" * 64)
        self.client.force_login(self.user)
        session = self.client.session
        session["admin_device"] = "password"
        session.save()
        self.key = secrets.token_urlsafe(32)
        self.config = dict(
            tenant=str(self.t.pk), trial=str(self.trial.pk), grant=str(self.g.pk)
        )
        self.url = f"/api/v1/management/{self.g.pk}/hybrid/"

    def test_consent_resume(self) -> None:
        def send(body: Event) -> Event:
            self.assertFalse(transaction.get_connection().in_atomic_block)
            self.assertEqual(body["action"], "probe")
            self.assertNotIn("content", body)
            return dict(trial=str(self.trial.pk), mode="hybrid")

        for _ in range(2):
            self.assertEqual(
                advance(self.t.pk, self.trial.pk, self.g.pk, self.key, send), "offered"
            )
        self.assertFalse(HybridPart.objects.exists())
        offer = self.client.get(self.url, secure=True).json()
        self.assertEqual(offer["phase"], "offered")

        def agree() -> int:
            return self.client.post(
                self.url,
                dict(id=offer["id"], action="sync"),
                secure=True,
                content_type="application/json",
            ).status_code

        HybridTransfer.objects.update(seen=timezone.now() - timedelta(minutes=2))
        self.assertEqual(agree(), 409)
        HybridTransfer.objects.update(seen=timezone.now())
        self.assertEqual(agree(), 200)
        self.assertEqual(agree(), 200)
        self.assertEqual(
            advance(self.t.pk, self.trial.pk, self.g.pk, self.key, send), "uploading"
        )
        self.assertEqual(HybridPart.objects.count(), 1)

        def offline(body: Event) -> Event:
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            advance(self.t.pk, self.trial.pk, self.g.pk, self.key, offline)
        self.assertEqual(HybridTransfer.objects.get().position, 0)

        def ack(body: Event) -> Event:
            return dict(
                trial=body["trial"],
                id=body["id"],
                position=1,
                done=body["action"] == "finish",
            )

        for state in ("uploading", "done", "done"):
            self.assertEqual(
                advance(self.t.pk, self.trial.pk, self.g.pk, self.key, ack), state
            )
        self.assertFalse(HybridPart.objects.exists())

    def post(self, data: Event, status: int = 200) -> Event:
        with patch.dict(
            os.environ,
            CAFE_HYBRID_PEERS=json.dumps(
                {sha256(self.key.encode()).hexdigest(): self.config}
            ),
        ):
            response = Client().post(
                PATH,
                data,
                content_type="application/json",
                secure=True,
                HTTP_AUTHORIZATION="Bearer " + self.key,
            )
        self.assertEqual(response.status_code, status)
        return dict(response.json())

    def test_cloud_denials(self) -> None:
        probe = dict(self.config, version=1, action="probe")
        self.assertEqual(self.post(probe)["mode"], "hybrid")
        self.post(dict(probe, tenant=str(uuid4())), 403)
        ActivationTrial.objects.update(mode="offline")
        self.assertEqual(self.post(probe)["mode"], "offline")
        self.post(dict(probe, action="part"), 403)
        Tenant.objects.update(suspended=True)
        self.post(probe, 403)
        self.assertFalse(HybridTransfer.objects.exists())

    def test_tampered_footer_rolls_back(self) -> None:
        data = BytesIO()
        rows: list[list[object]] = [
            ["", "initial.v1", dict(grant=str(self.g.pk), user=self.user.pk)],
            ["", "tenancy.tenant", dict(id=str(self.t.pk), name="Changed", version=4)],
        ]
        write_archive(data, self.t.pk, rows, master=self.key)
        content = bytearray(data.getvalue())
        content[-1] ^= 1
        block = dict(
            self.config,
            id=str(uuid4()),
            version=1,
            number=0,
            total=1,
            action="part",
            content=b64encode(content).decode(),
        )
        self.assertEqual(self.post(block)["position"], 1)
        self.assertTrue(self.post(dict(block, number=1, action="finish"))["conflict"])
        self.t.refresh_from_db()
        self.assertEqual(self.t.name, "Roast")
        self.assertIsNone(HybridTransfer.objects.get().finished)

    def test_import_photo_and_staff_once(self) -> None:
        from django.db.models import Model

        from worker.snapshot import scalar

        branch = Branch(tenant=self.t, name="Cafe", receipt_logo=b"logo")
        person = User(id=44, username="barista", password="!")
        access = BranchAccess(
            pk=18, branch=branch, user=person, tenant=self.t, can_collect=True
        )
        photo = Photo(
            tenant=self.t,
            branch=branch,
            grant_id=self.g.pk,
            digest="b" * 64,
            original=b"source",
            bundle=b"webp",
        )
        items: list[list[object]] = [
            ["", "initial.v1", dict(grant=str(self.g.pk), user=self.user.pk)]
        ]
        objects: list[Model] = [
            self.t,
            self.user,
            person,
            branch,
            self.g,
            access,
            photo,
        ]
        for obj in objects:
            items.append(
                [
                    "",
                    obj._meta.label_lower,
                    {
                        f.attname: scalar(getattr(obj, f.attname))
                        for f in obj._meta.concrete_fields
                    },
                ]
            )
        data = BytesIO()
        write_archive(data, self.t.pk, items, master=self.key)
        block = dict(
            self.config,
            id=str(uuid4()),
            version=1,
            number=0,
            total=1,
            action="part",
            content=b64encode(data.getvalue()).decode(),
        )
        for _ in range(2):
            self.assertEqual(self.post(block)["position"], 1)
        finish = dict(block, number=1, action="finish")
        for _ in range(2):
            self.assertTrue(self.post(finish)["done"])
        with transaction.atomic():
            bind_branch(self.t.pk, branch.pk)
            self.assertEqual(bytes(Photo.objects.get().bundle), b"webp")
            self.assertEqual(bytes(Branch.objects.get().receipt_logo), b"logo")
            self.assertTrue(
                BranchAccess.objects.get(user__username="barista").can_collect
            )
        self.assertFalse(HybridPart.objects.exists())
