import secrets
from datetime import date, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import transaction
from django.http import FileResponse
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from core.src.modules.catalog.models import CatalogEvent, MenuRelease, Photo
from core.src.modules.identity.models import ManagementGrant
from core.src.modules.orders.models import Order, Payment, ShiftEvent
from core.src.modules.payroll.models import Entry
from core.src.modules.reporting.models import Journal
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant
from worker.archive import read_archive
from worker.management.commands.backup_worker import sweep
from worker.management.commands.cafe_backup import save
from worker.snapshot import compare, create, recover


@override_settings(CAFE_BACKUP_KEY=secrets.token_hex(32), DESKTOP_KEYS=("x" * 64,))
class BackupTests(TransactionTestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user("owner")
        self.cafe = Tenant.objects.create(name="Private cafe")
        self.grant = ManagementGrant.objects.create(
            tenant=self.cafe, user=self.user, owner=True
        )
        self.branch = uuid4()
        with transaction.atomic():
            bind_branch(self.cafe.pk, self.branch)
            branch = Branch.objects.create(
                pk=self.branch, tenant=self.cafe, name="A", receipt_logo=b"LOGO"
            )
            order = Order.objects.create(
                tenant=self.cafe,
                branch=branch,
                request_id=uuid4(),
                selection=uuid4(),
                digest="d" * 64,
                table_number=3,
                edition=uuid4(),
                menu_version=2,
                lines=[],
                total=4550,
            )
            shift = ShiftEvent.objects.create(
                tenant=self.cafe,
                branch=branch,
                actor=self.user.pk,
                shift=uuid4(),
                request_id=uuid4(),
                closing=False,
            )
            Payment.objects.create(
                tenant=self.cafe,
                branch=branch,
                actor=self.user.pk,
                order=order,
                shift=shift,
                request_id=uuid4(),
                amount=4550,
            )
            Photo.objects.create(
                tenant=self.cafe,
                branch=branch,
                grant_id=self.grant.pk,
                digest="a" * 64,
                original=b"ORIGINAL",
                bundle=b"WEBP",
            )
        self.other = Tenant.objects.create(name="Elsewhere")
        self.url = f"/api/v1/management/{self.grant.pk}/backup/"

    def test_only_old_unreferenced_media_is_reclaimed(self) -> None:
        with transaction.atomic():
            bind_branch(self.cafe.pk, self.branch)
            old = Photo.objects.get()
            old.status = "ready"
            old.save()
            retained = Photo.objects.create(
                tenant=self.cafe,
                branch_id=self.branch,
                grant_id=self.grant.pk,
                digest="b" * 64,
                status="ready",
                original=b"used",
            )
            for photo in (old, retained):
                CatalogEvent.objects.create(
                    tenant=self.cafe,
                    branch_id=self.branch,
                    actor_id=self.user.pk,
                    request_id=uuid4(),
                    action="upload",
                    digest=photo.digest,
                    target=photo.pk,
                )
            CatalogEvent.objects.all().update(
                created_at=timezone.now() - timedelta(days=45)
            )
            MenuRelease.objects.create(
                tenant=self.cafe,
                branch_id=self.branch,
                snapshot={"items": [{"details": {"image": f"{retained.pk}:cover"}}]},
            )
        args = [
            "cafe_media",
            "--grant",
            str(self.grant.pk),
            "--branch",
            str(self.branch),
        ]
        call_command(*args, stdout=StringIO())
        with transaction.atomic():
            bind_branch(self.cafe.pk, self.branch)
            self.assertEqual(bytes(Photo.objects.get(pk=old.pk).original), b"ORIGINAL")
        call_command(*args, "--apply", stdout=StringIO())
        with transaction.atomic():
            bind_branch(self.cafe.pk, self.branch)
            self.assertEqual(bytes(Photo.objects.get(pk=old.pk).original), b"")
            self.assertEqual(bytes(Photo.objects.get(pk=retained.pk).original), b"used")

    def test_owner_only(self) -> None:
        self.client.defaults["HTTP_X_CAFE_DEVICE"] = "x" * 64
        self.client.force_login(self.user)
        session = self.client.session
        session["admin_device"] = "password"
        session.save()
        response = self.client.post(self.url, {}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        assert isinstance(response, FileResponse)
        raw = b"".join(response)
        self.assertNotIn(b"Private cafe", raw)
        uploaded = SimpleUploadedFile("copy.cafebackup", raw)
        self.assertEqual(
            self.client.post(self.url, {"archive": uploaded}).json()["changed"], 0
        )
        foreign = ManagementGrant.objects.create(
            tenant=self.other, user=User.objects.create_user("other"), owner=True
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/management/{foreign.pk}/backup/",
                {},
                content_type="application/json",
            ).status_code,
            403,
        )
        self.grant.active = False
        self.grant.save()
        self.assertEqual(
            self.client.post(self.url, {}, content_type="application/json").status_code,
            403,
        )

    def test_server_schedule_does_not_rotate_client_downloads(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            local = root / "customer.cafebackup"
            local.write_bytes(b"client")
            self.assertEqual(sweep(root), (1, 0))
            self.assertEqual(sweep(root), (0, 0))
            for name in ("next", "latest"):
                self.cafe.name = name
                self.cafe.save()
                (root / str(self.cafe.pk) / ".last-success").unlink()
                self.assertEqual(sweep(root), (1, 0))
            self.assertEqual(
                len(list((root / str(self.cafe.pk)).glob("*.cafebackup"))), 2
            )
            self.assertEqual(local.read_bytes(), b"client")

    def test_diff_and_retention(self) -> None:
        with TemporaryDirectory() as folder:
            first = save(self.grant.pk, Path(folder), 2)
            self.assertEqual(first, save(self.grant.pk, Path(folder), 2))
            self.cafe.name = "Updated"
            self.cafe.save()
            with first.open("rb") as stream:
                self.assertEqual(compare(self.grant.pk, stream)["changed"], 1)
            save(self.grant.pk, Path(folder), 2)
            self.cafe.name = "Latest"
            self.cafe.save()
            save(self.grant.pk, Path(folder), 2)
            self.assertFalse(first.exists())
            self.assertEqual(len(list(first.parent.glob("*.cafebackup"))), 2)

    @override_settings(CAFE_RECOVERY_TARGET=True)
    def test_atomic_recovery(self) -> None:
        with transaction.atomic():
            bind_branch(self.cafe.pk, self.branch)
            Journal.objects.create(
                tenant=self.cafe,
                branch_id=self.branch,
                revision=1,
                day=date(2024, 2, 1),
                actor=self.user.pk,
                command=uuid4(),
                digest="b" * 64,
                kind="purchase",
                data={"amount": 3100, "replacement": 0},
            )
            Entry.objects.create(
                tenant=self.cafe,
                branch_id=self.branch,
                revision=1,
                period=date(2024, 2, 1),
                actor=self.user.pk,
                command=uuid4(),
                digest="a" * 64,
                kind="close",
                data={"rows": [{"net": 9876}]},
            )
        output = BytesIO()
        tenant = self.cafe.pk
        create(self.grant.pk, output)
        data = output.getvalue()
        rows = list(read_archive(BytesIO(data), tenant))
        self.assertNotIn("Elsewhere", str(rows))
        with self.assertRaises(ValueError):
            list(read_archive(BytesIO(data), self.other.pk))
        with self.assertRaises(PermissionDenied):
            recover(tenant, BytesIO(data))
        call_command("flush", interactive=False, verbosity=0)
        with self.assertRaises(InvalidTag):
            recover(tenant, BytesIO(data[:-1] + bytes([data[-1] ^ 1])))
        self.assertFalse(Tenant.objects.exists())
        self.assertEqual(recover(tenant, BytesIO(data)), len(rows))
        self.assertFalse(User.objects.get().is_active)
        with transaction.atomic():
            bind_branch(tenant, self.branch)
            self.assertEqual(Journal.objects.get().data["amount"], 3100)
            self.assertEqual(Entry.objects.get().data["rows"][0]["net"], 9876)
            self.assertEqual(bytes(Branch.objects.get().receipt_logo), b"LOGO")
            photo = Photo.objects.get()
            self.assertEqual(bytes(photo.original), b"ORIGINAL")
            self.assertEqual(bytes(photo.bundle), b"WEBP")
            self.assertEqual(Payment.objects.get().amount, 4550)
            self.assertEqual(Payment.objects.get().order.total, 4550)
