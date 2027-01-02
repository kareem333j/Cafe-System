import json
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from uuid import uuid4
from wsgiref.simple_server import make_server

from django.contrib.auth.models import User
from django.core.wsgi import get_wsgi_application
from django.db import connections, transaction
from django.test import Client, TransactionTestCase
from django.utils import timezone

from api.sync import PATH, Peer
from core.src.modules.identity.models import ManagementGrant
from core.src.modules.platform.models import ActivationTrial
from core.src.modules.reporting.infrastructure.replication import (
    PAGE,
    Event,
    merge,
    page,
)
from core.src.modules.reporting.models import Journal, SyncCursor, SyncReview
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant
from worker.replicate import cycle, deliver

from .test_activation_https import contexts


def seed(peer: Peer) -> None:
    user = User.objects.create_user("test.owner")
    tenant = Tenant.objects.create(id=peer.tenant, name="Roast", plan="pro")
    ManagementGrant.objects.create(id=peer.grant, tenant=tenant, user=user, owner=True)
    with transaction.atomic():
        bind_branch(peer.tenant, peer.branch)
        Branch.objects.create(id=peer.branch, tenant=tenant, name="Cafe")
    ActivationTrial.objects.create(
        id=peer.trial,
        tenant=tenant,
        issuer=user.pk,
        request_id=uuid4(),
        fingerprint=secrets.token_hex(32),
        plan="pro",
        mode="hybrid",
        device="device",
        challenge="challenge",
        attempt=uuid4(),
        activated=timezone.now(),
        expires=timezone.now() + timedelta(minutes=3),
    )


def movement(n: int) -> Event:
    return dict(
        id=str(uuid4()),
        command=str(uuid4()),
        revision=n,
        day="2024-02-15",
        kind="loss",
        parent="",
        data=dict(
            name="حليب",
            amount=100,
            replacement=120,
            note="",
            supplier="",
            quantity="",
            expiry="",
        ),
    )


class Replication(TransactionTestCase):
    def setUp(self) -> None:
        self.p = Peer(uuid4(), uuid4(), uuid4(), uuid4())
        seed(self.p)
        self.key = secrets.token_urlsafe(32)
        self.env = json.dumps(
            {
                sha256(self.key.encode()).hexdigest(): dict(
                    self.p.scope(), grant=str(self.p.grant)
                )
            }
        )
        self.payload: Event = dict(
            scope=self.p.scope(), batch=str(uuid4()), after=0, events=[movement(1)]
        )

    def post(self, status: int = 200, secure: bool = True) -> Event:
        with patch.dict(os.environ, CAFE_SYNC_PEERS=self.env):
            r = self.client.post(
                PATH,
                self.payload,
                secure=secure,
                content_type="application/json",
                HTTP_AUTHORIZATION="Bearer " + self.key,
            )
        self.assertEqual(r.status_code, status)
        return dict(r.json())

    def test_replay_review_and_scope(self) -> None:
        self.post(403, False)
        self.post()
        self.post()
        first = self.payload["events"][0]
        self.payload["events"] = [
            dict(first, data=dict(first["data"], amount=555)),
            movement(2),
        ]
        self.assertEqual(self.post()["rejected"], {first["id"]: "identity"})
        self.post()
        with transaction.atomic():
            self.assertFalse(SyncReview.objects.exists())
            self.p.lock()
            self.assertEqual(SyncReview.objects.count(), 1)
            self.assertEqual(Journal.objects.count(), 2)
            self.assertEqual(Journal.objects.get(pk=first["id"]).data["amount"], 100)
        self.payload.update(after=1, anchor=str(uuid4()))
        self.post(409)
        self.payload["scope"]["branch"] = str(uuid4())
        self.post(403)
        self.payload["scope"] = self.p.scope()
        self.payload["events"] = [movement(1), dict(movement(2), kind="password")]
        self.payload["after"] = 0
        self.post(403)
        ActivationTrial.objects.update(mode="offline")
        self.payload["events"] = []
        self.post(403)
        ActivationTrial.objects.update(mode="hybrid")
        Tenant.objects.update(suspended=True)
        self.post(403)
        Tenant.objects.update(suspended=False)
        ManagementGrant.objects.update(active=False)
        self.post(403)

    def test_void_dependency_and_paging(self) -> None:
        p = self.p
        with transaction.atomic():
            actor, today = p.lock()
            events = [movement(n + 1) for n in range(PAGE)]
            merge(p.tenant, p.branch, actor, today, events)
            parent = events[0]["id"]
            void = dict(
                movement(PAGE + 1),
                kind="void",
                data=dict(id=parent, reason="تصحيح"),
                parent="a" * 64,
            )
            self.assertEqual(
                merge(p.tenant, p.branch, actor, today, [void, movement(PAGE + 2)]),
                {void["id"]: "parent"},
            )
            rows, more = page(Journal.objects.all(), 0)
            self.assertTrue(more)
            self.assertEqual(len(rows), PAGE)
            self.assertEqual(len(page(Journal.objects.all(), PAGE)[0]), 1)

    def test_lease_and_failure(self) -> None:
        def fail(body: Event) -> Event:
            self.assertFalse(transaction.get_connection().in_atomic_block)
            self.assertEqual(cycle(self.p, fail), "waiting")
            raise TimeoutError

        self.assertEqual(cycle(self.p, fail), "retry")
        with transaction.atomic():
            self.p.lock()
            cursor = SyncCursor.objects.get()
            self.assertEqual((cursor.sent, cursor.received, cursor.failures), (0, 0, 1))
            self.assertGreater(cursor.due, timezone.now())
        url = f"/api/v1/management/{self.p.grant}/partners/{self.p.branch}/sync/"
        self.assertEqual(Client().get(url, secure=True).status_code, 403)

        owner = User.objects.get(username="test.owner")
        password = secrets.token_urlsafe()
        owner.set_password(password)
        owner.save()
        self.assertEqual(
            self.client.post(
                "/owner/", dict(username=owner.username, password=password), secure=True
            ).status_code,
            302,
        )
        info = self.client.get(url, secure=True).json()
        self.assertEqual(info["status"], "retry")
        result = self.client.post(
            url, dict(action="sync"), secure=True, content_type="application/json"
        )
        self.assertEqual(result.json()["status"], "queued")

    def test_lost_ack_and_local_write_during_transfer(self) -> None:
        p = self.p
        source = movement(1)
        other = movement(2)

        def write(item: Event) -> None:
            with transaction.atomic():
                actor, today = p.lock()
                merge(p.tenant, p.branch, actor, today, [item])

        write(source)

        def drop(body: Event) -> Event:
            self.payload = body
            self.post()
            raise TimeoutError

        self.assertEqual(cycle(p, drop), "retry")
        with transaction.atomic():
            p.lock()
            SyncCursor.objects.update(due=timezone.now())

        def recover(body: Event) -> Event:
            self.assertEqual(body["events"], [source])
            self.payload = body
            reply = self.post()
            write(movement(2))
            reply["events"].append(other)
            return reply

        self.assertEqual(cycle(p, recover), "queued")
        with transaction.atomic():
            p.lock()
            cursor = SyncCursor.objects.get()
            self.assertEqual((cursor.sent, cursor.received), (1, 2))
            self.assertEqual(Journal.objects.count(), 3)
            self.assertEqual(Journal.objects.filter(pk=source["id"]).count(), 1)
            self.assertTrue(Journal.objects.filter(pk=other["id"]).exists())

    def test_parallel_replay(self) -> None:
        def submit(_: int) -> int:
            try:
                return (
                    Client()
                    .post(
                        PATH,
                        self.payload,
                        secure=True,
                        content_type="application/json",
                        HTTP_AUTHORIZATION="Bearer " + self.key,
                    )
                    .status_code
                )
            finally:
                connections.close_all()

        self.payload["events"] = [movement(n + 1) for n in range(PAGE)]
        with (
            patch.dict(os.environ, CAFE_SYNC_PEERS=self.env),
            ThreadPoolExecutor(max_workers=3) as pool,
        ):
            self.assertEqual(list(pool.map(submit, range(3))), [200] * 3)
        with transaction.atomic():
            self.p.lock()
            self.assertEqual(Journal.objects.count(), PAGE)
            self.assertEqual(SyncReview.objects.count(), 0)

    def test_https_drop_after_commit(self) -> None:
        with (
            TemporaryDirectory() as tmp,
            patch.dict(os.environ, CAFE_SYNC_PEERS=self.env),
            make_server("127.0.0.1", 0, get_wsgi_application()) as server,
        ):
            tls, trust = contexts(Path(tmp))
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            server.base_environ["HTTPS"] = "on"
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            endpoint = f"https://127.0.0.1:{server.server_port}"
            try:

                def send(body: Event) -> Event:
                    return deliver(endpoint, self.key, body, trust)

                with self.assertRaises(ValueError):
                    deliver(
                        endpoint.replace("https:", "http:"),
                        self.key,
                        self.payload,
                        trust,
                    )
                send(self.payload)
                response = send(dict(self.payload, batch=str(uuid4())))
                self.assertEqual(response["events"], self.payload["events"])
                self.assertEqual(response["rejected"], {})
            finally:
                server.shutdown()
                thread.join()
        with transaction.atomic():
            self.p.lock()
            self.assertEqual(Journal.objects.count(), 1)
