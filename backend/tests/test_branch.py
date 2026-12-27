from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TransactionTestCase

from api.services import read_branch
from core.src.modules.audit.models import AccessDecision
from core.src.modules.identity.models import BranchAccess
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch, Tenant


class AccessTests(TransactionTestCase):
    def setUp(self) -> None:
        self.staff = User.objects.create(username="staff")
        self.tenant = Tenant.objects.create(name="Cafe")
        self.other = Tenant.objects.create(name="Cafe")
        self.ids = [uuid4() for _ in range(3)]
        for branch_id, tenant in zip(
            self.ids, [self.tenant, self.tenant, self.other], strict=True
        ):
            with transaction.atomic():
                bind_branch(tenant.pk, branch_id)
                Branch.objects.create(pk=branch_id, tenant=tenant, name="Central")
        self.grant = BranchAccess.objects.create(
            user=self.staff, tenant=self.tenant, branch_id=self.ids[0], can_read=True
        )
        self.url = f"/api/v1/branches/{self.ids[0]}/"
        self.login_as(self.staff)

    def login_as(self, user: User) -> None:
        self.client.force_login(user)
        session = self.client.session
        session["branch_id"] = str(self.ids[0])
        session["tenant_id"] = str(self.tenant.pk)
        session.save()

    def test_branch_and_audit(self) -> None:
        result = self.client.get(self.url, {"phone": "secret", "notes": "private"})
        self.assertEqual(result.json(), {"id": str(self.ids[0]), "name": "Central"})
        self.assertIn("no-store", result.headers["Cache-Control"])
        event = AccessDecision.objects.values().get()
        self.assertTrue(event["allowed"])
        self.assertEqual(
            set(event),
            {"id", "tenant_id", "user_id", "branch_id", "allowed", "created_at"},
        )

    def test_scope_cannot_be_supplied_by_caller(self) -> None:
        for key in [*self.ids[1:], uuid4()]:
            self.assertEqual(
                self.client.get(
                    f"/api/v1/branches/{key}/", HTTP_X_TENANT_ID=str(self.other.pk)
                ).status_code,
                404,
            )
        self.login_as(User.objects.create(username="other"))
        self.assertEqual(self.client.get(self.url, {"table": 12}).status_code, 404)
        self.assertEqual(AccessDecision.objects.filter(allowed=False).count(), 4)

    def test_revocation_and_missing_permission(self) -> None:
        for active, read in [(False, True), (True, False)]:
            self.grant.active = active
            self.grant.can_read = read
            self.grant.save()
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_no_session_or_wrong_tenant(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        session = self.client.session
        session["branch_id"] = str(self.ids[0])
        session["tenant_id"] = str(self.other.pk)
        session.save()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_database_scope_expires_between_transactions(self) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT row_security_active('tenancy_branch')")
            self.assertTrue(cursor.fetchone()[0])
        for tenant, key in [(self.tenant, self.ids[0]), (self.other, self.ids[2])]:
            with transaction.atomic():
                bind_branch(tenant.pk, key)
                self.assertEqual(
                    list(Branch.objects.values_list("pk", flat=True)), [key]
                )
            self.assertFalse(Branch.objects.exists())

    def test_mismatched_tenant_grant_fails_in_database(self) -> None:
        with self.assertRaises(IntegrityError), transaction.atomic():
            BranchAccess.objects.create(
                user=self.staff, tenant=self.other, branch_id=self.ids[0], can_read=True
            )

    def test_audit_failure_discloses_nothing(self) -> None:
        with (
            patch(
                "api.services.record", side_effect=DatabaseError("audit unavailable")
            ),
            self.assertRaises(DatabaseError),
        ):
            read_branch(self.staff.pk, self.tenant.pk, self.ids[0], self.ids[0])
        self.assertFalse(Branch.objects.exists())
        self.assertFalse(AccessDecision.objects.exists())

    def test_concurrent_revocation_wins_before_read(self) -> None:
        def concurrent_read() -> dict[str, str] | None:
            try:
                return read_branch(
                    self.staff.pk, self.tenant.pk, self.ids[0], self.ids[0]
                )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=1) as executor:
            with transaction.atomic():
                BranchAccess.objects.filter(pk=self.grant.pk).update(active=False)
                pending = executor.submit(concurrent_read)
                deadline = monotonic() + 5
                with connection.cursor() as cursor:
                    while monotonic() < deadline:
                        cursor.execute(
                            "SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))"
                        )
                        if cursor.fetchone()[0]:
                            break
                    else:
                        self.fail(
                            "The concurrent authorization did not wait for the membership lock"
                        )
            self.assertIsNone(pending.result(timeout=5))
        self.assertFalse(AccessDecision.objects.get().allowed)
