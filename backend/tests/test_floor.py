from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.utils import timezone

from core.src.modules.floor.models import DiningTable, TableCode, Visit
from core.src.modules.tenancy.infrastructure.scope import bind_branch

from .test_catalog import CatalogFixture


class FloorTests(CatalogFixture):
    def setUp(self) -> None:
        super().setUp()
        self.floor = f"/api/v1/management/{self.grant.pk}/floor/{self.a}/"
        self.scan = "/api/v1/scan/"
        self.guest = Client()
        self.assertEqual(
            self.send(
                self.floor, dict(kind="area", name="Terrace", version=0)
            ).status_code,
            200,
        )
        self.area = self.client.get(self.floor).json()["areas"][0]["id"]
        self.batch = dict(kind="batch", area=self.area, start=11, count=2, version=1)
        self.key = str(uuid4())
        self.assertEqual(self.send(self.floor, self.batch, self.key).status_code, 200)
        self.plan = self.client.get(self.floor).json()

    def test_concurrent_batches(self) -> None:
        def submit(start: int) -> int:
            try:
                client = Client()
                client.cookies.load(self.client.cookies)
                return client.post(
                    self.floor,
                    {**self.batch, "start": start, "version": 2},
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit, [20, 21])), [200, 409])
        self.assertEqual(len(self.client.get(self.floor).json()["tables"]), 4)

    def test_expiry_csrf_and_old_selection(self) -> None:
        self.send(self.floor, dict(kind="mode", mode="shared", version=2))
        token = self.client.get(self.floor).json()["codes"][0]["token"]
        protected = Client(enforce_csrf_checks=True)
        self.assertEqual(
            protected.post(
                self.scan, dict(token=token), content_type="application/json"
            ).status_code,
            403,
        )
        before = self.send(self.scan, dict(token=token)).json()
        self.send(self.scan, dict(token=token))
        self.assertEqual(
            self.send(
                self.scan,
                dict(nonce=before["nonce"], table=before["available"][0]["id"]),
            ).status_code,
            403,
        )
        session = self.client.session
        session["floor_scan"]["expires"] = 1
        session.save()
        self.assertEqual(self.client.get(self.scan).status_code, 403)
        self.assertEqual(
            self.send(self.scan, dict(token=token, table=str(uuid4()))).status_code, 400
        )

    def test_fixed_and_replace(self) -> None:
        code = self.plan["codes"][0]
        response = self.client.get(self.floor + code["id"] + "/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"\x89PNG"))
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.guest.get(self.floor + code["id"] + "/").status_code, 403)
        result = self.guest.post(
            self.scan, {"token": code["token"]}, content_type="application/json"
        ).json()
        self.assertEqual(result["table"]["id"], code["table"])
        self.assertEqual(result["available"], [])
        self.assertEqual(
            self.guest.post(
                self.scan,
                dict(nonce=result["nonce"], table=self.plan["codes"][1]["table"]),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(self.guest.get(self.scan).json()["table"], result["table"])
        self.assertEqual(
            self.send(
                self.floor, dict(kind="replace", version=2, code=code["id"])
            ).status_code,
            200,
        )
        self.assertEqual(self.guest.get(self.scan).status_code, 403)
        self.assertEqual(
            self.guest.post(
                self.scan, {"token": code["token"]}, content_type="application/json"
            ).status_code,
            403,
        )

    def test_shared_until_checkout(self) -> None:
        self.send(self.floor, dict(kind="mode", mode="shared", version=2))
        plan = self.client.get(self.floor).json()
        self.assertEqual(len(plan["codes"]), 1)
        self.assertEqual(
            self.send(
                self.scan, dict(token=self.plan["codes"][0]["token"])
            ).status_code,
            403,
        )
        token = plan["codes"][0]["token"]
        result = self.send(self.scan, dict(token=token)).json()
        self.assertIsNone(result["table"])
        self.assertEqual(len(result["available"]), 2)
        other = self.guest.post(
            self.scan, dict(token=token), content_type="application/json"
        ).json()
        table = result["available"][0]["id"]
        self.assertEqual(
            self.send(self.scan, dict(nonce=result["nonce"], table=table)).json()[
                "table"
            ]["number"],
            11,
        )
        self.assertEqual(len(self.guest.get(self.scan).json()["available"]), 2)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            visit = Visit.objects.create(
                tenant=self.tenant, branch_id=self.a, table_id=table
            )
            with self.assertRaises(IntegrityError), transaction.atomic():
                Visit.objects.create(
                    tenant=self.tenant, branch_id=self.a, table_id=table
                )
        self.assertEqual(
            self.guest.post(
                self.scan,
                dict(nonce=other["nonce"], table=table),
                content_type="application/json",
            ).status_code,
            409,
        )
        self.assertEqual(len(self.guest.get(self.scan).json()["available"]), 1)
        self.assertEqual(self.client.get(self.scan).status_code, 409)
        with transaction.atomic():
            bind_branch(self.tenant.pk, self.a)
            visit.closed_at = timezone.now()
            visit.save()
        self.assertEqual(len(self.guest.get(self.scan).json()["available"]), 2)
        self.send(
            self.floor, dict(kind="revoke", code=plan["codes"][0]["id"], version=3)
        )
        self.assertEqual(self.guest.get(self.scan).status_code, 403)
        self.assertEqual(
            self.send(
                self.floor, dict(kind="issue", table=None, version=4)
            ).status_code,
            200,
        )

    def test_scope_retry_and_stale_versions(self) -> None:
        self.assertFalse(DiningTable.objects.exists())
        self.assertFalse(TableCode.objects.exists())
        self.assertEqual(
            self.send(self.floor, self.batch, self.key).json()["version"], 2
        )
        self.assertEqual(
            self.send(self.floor, {**self.batch, "count": 7}, self.key).status_code, 409
        )
        self.assertEqual(
            self.send(self.floor, {**self.batch, "start": 1}).status_code, 409
        )
        self.assertEqual(
            self.send(self.floor, {**self.batch, "version": 2}).status_code, 409
        )
        self.assertEqual(len(self.client.get(self.floor).json()["tables"]), 2)
        other = self.floor.replace(str(self.a), str(self.b))
        self.assertEqual(
            self.send(other, {**self.batch, "version": 0}).status_code, 403
        )
        self.assertEqual(
            self.client.get(self.floor.replace(str(self.a), str(self.c))).status_code,
            403,
        )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(self.client.get(self.floor).status_code, 403)
