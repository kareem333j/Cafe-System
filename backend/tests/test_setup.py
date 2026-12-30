import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.test import Client, TransactionTestCase, override_settings
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.infrastructure.setup import scope
from core.src.modules.tenancy.models import SetupEvent, Tenant

ROOT = "/api/v1/management/"


def branch() -> dict[str, object]:
    return dict(
        name="Dokki",
        address="Tahrir",
        opens="08:00",
        closes="02:00",
        day_start="04:00",
        timezone="Africa/Cairo",
        closed_dates=["2027-01-01"],
        version=0,
    )


class SetupTests(TransactionTestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user("owner", password=secrets.token_urlsafe())
        self.tenant = Tenant.objects.create(name="Cafe")
        self.owner = ManagementGrant.objects.create(
            user=self.user, tenant=self.tenant, owner=True
        )
        self.url = ROOT + str(self.owner.pk) + "/"
        self.device = TOTPDevice(user=self.user, confirmed=True)
        self.device.save()
        self.client.force_login(self.user)
        self.authorize()

    def authorize(self) -> None:
        session = self.client.session
        session["admin_device"] = self.device.pk
        session.save()

    def save(self, data: dict[str, object], key: str = "", url: str = "") -> int:
        return self.client.post(
            url or self.url,
            data,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=key or str(uuid4()),
        ).status_code

    def test_receipt_retry_stays_in_branch(self) -> None:
        self.assertEqual(self.save(branch()), 200)
        self.assertEqual(self.save(dict(branch(), name="Second")), 200)
        first, second = self.client.get(self.url).json()["branches"]
        urls = [self.url + "receipt/" + r["id"] + "/" for r in (first, second)]
        template = self.client.get(urls[0]).json()["template"]
        payload = dict(version=0, template=template)
        key = str(uuid4())
        self.assertEqual(self.save(payload, key, urls[0]), 200)
        self.assertEqual(self.save(payload, key, urls[0]), 200)
        self.assertEqual(self.save(payload, key, urls[1]), 409)
        self.assertEqual(self.client.get(urls[1]).json()["version"], 0)

    def test_team(self) -> None:
        self.assertEqual(self.save(branch()), 200)
        site = self.client.get(self.url).json()["branches"][0]["id"]
        url = self.url + "team/" + site + "/"
        flags = dict(
            active=True,
            can_receive_orders=True,
            can_collect=True,
            can_create_orders=True,
            can_search_history=True,
            can_prepare_bar=True,
            can_prepare_kitchen=False,
            can_handoff=True,
        )
        raw = secrets.token_urlsafe()
        create: dict[str, object] = dict(username="cashier", password=raw, flags=flags)
        key = str(uuid4())
        self.assertEqual(self.save(create, key, url), 200)
        self.assertEqual(self.save(create, key, url), 200)
        (member,) = self.client.get(url).json()["members"]
        self.assertNotIn("password", member)
        worker = Client()
        self.assertEqual(
            worker.post(
                "/api/v1/staff/login/",
                dict(username="cashier", password=raw),
                content_type="application/json",
            ).status_code,
            200,
        )
        self.assertEqual(worker.get(url).status_code, 403)
        command = dict(id=member["id"], version=1, flags=dict(flags, active=False))
        self.assertEqual(self.save(command, url=url), 200)
        self.assertEqual(self.save(command, url=url), 409)
        self.assertFalse(worker.get("/api/v1/staff/session/").json()["authenticated"])

        self.assertTrue(member["editable"])
        new_password = secrets.token_hex(4)
        update = dict(
            id=member["id"],
            version=2,
            flags=flags,
            username="shiftlead",
            password=new_password,
        )
        self.assertEqual(self.save(update, url=url), 200)
        employee = User.objects.get(username="shiftlead")
        self.assertTrue(employee.check_password(new_password))
        self.assertFalse(employee.check_password(raw))
        remove = dict(id=member["id"], version=3, archived=True)
        self.assertEqual(self.save(remove, url=url), 200)
        archived = self.client.get(url).json()["members"][0]
        self.assertTrue(archived["archived"])
        self.assertFalse(any(archived["flags"].values()))
        self.assertEqual(
            self.save(dict(remove, version=4, archived=False), url=url), 200
        )
        self.assertFalse(self.client.get(url).json()["members"][0]["flags"]["active"])
        ManagementGrant.objects.create(
            user=employee, tenant_id=self.tenant.pk, owner=True
        )
        self.assertEqual(self.save(dict(update, version=5), url=url), 403)

    def test_replay_version_and_scope(self) -> None:
        key = str(uuid4())
        self.assertEqual(self.save(branch(), key), 200)
        self.assertEqual(self.save(branch(), key), 200)
        self.assertEqual(self.save({**branch(), "name": "Other"}, key), 409)
        result = self.client.get(self.url).json()["branches"]
        self.assertEqual(len(result), 1)
        current = result[0]
        self.assertEqual(current["closes"], "02:00")
        self.assertEqual(self.save(current), 200)
        self.assertEqual(self.save(current), 409)
        other = Tenant.objects.create(name="Cafe")
        outsider = ManagementGrant.objects.create(
            user=User.objects.create_user("other"), tenant=other, owner=True
        )
        self.assertEqual(
            self.client.get(ROOT + str(outsider.pk) + "/").status_code, 403
        )
        self.assertEqual(self.save(branch(), url=ROOT + str(outsider.pk) + "/"), 403)
        with transaction.atomic():
            scope(self.tenant.pk, self.owner.pk, None)
            self.assertEqual(SetupEvent.objects.count(), 2)
        self.assertEqual(SetupEvent.objects.count(), 0)  # RLS resets after the request

    def test_manager_isolation(self) -> None:
        for _ in range(2):
            self.assertEqual(self.save(branch()), 200)
        first, second = self.client.get(self.url).json()["branches"]
        self.owner.active = False
        self.owner.save()
        grant = ManagementGrant.objects.create(
            user=self.user, tenant=self.tenant, branch_id=first["id"]
        )
        url = ROOT + str(grant.pk) + "/"
        self.assertEqual(self.client.get(url).json()["branches"], [first])
        self.assertEqual(
            self.save(
                dict(
                    first,
                    order_policy=dict(
                        enabled=True,
                        discount="0",
                        service="0",
                        tax="0",
                        tax_service=False,
                    ),
                ),
                url=url,
            ),
            403,
        )
        self.assertEqual(self.save(first, url=url), 200)
        self.assertEqual(self.save(second, url=url), 403)
        self.assertEqual(self.save(branch(), url=url), 403)
        self.assertEqual(
            self.save({"tenant_name": "Other", "version": 1}, url=url), 403
        )
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_validation_and_revocation(self) -> None:
        patches: list[dict[str, object]] = [
            {"order_policy": {"enabled": True}},
            {
                "order_policy": dict(
                    enabled=True,
                    discount="0",
                    tax="101",
                    service="0",
                    tax_service=False,
                )
            },
            {"timezone": "bad"},
            {"closes": "08:00"},
            {"day_start": "25:00"},
            {"tenant_id": str(uuid4())},
            {"closed_dates": ["2027-02-30"]},
        ]
        for patch in patches:
            self.assertEqual(self.save({**branch(), **patch}), 400)
        self.device.delete()
        self.assertEqual(self.save(branch()), 403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_concurrency(self) -> None:
        self.save(branch())
        data = self.client.get(self.url).json()["branches"][0]

        def submit(name: str) -> int:
            try:
                client = Client()
                client.cookies.load(self.client.cookies)
                return client.post(
                    self.url,
                    {**data, "name": name},
                    content_type="application/json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid4()),
                ).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit, ["East", "West"])), [200, 409])

    def test_admin_factor_and_replay(self) -> None:
        password = secrets.token_urlsafe()
        self.user.set_password(password)
        self.user.save()
        self.client.logout()
        args = {
            "username": "owner",
            "password": password,
            "token": f"{totp(self.device.bin_key):06d}",
        }
        self.assertEqual(
            self.client.post(
                ROOT + "login/", args, content_type="application/json"
            ).status_code,
            200,
        )
        self.client.logout()
        self.assertEqual(
            self.client.post(
                ROOT + "login/", args, content_type="application/json"
            ).status_code,
            401,
        )
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_platform_setup(self) -> None:
        from django.core.exceptions import PermissionDenied

        from api.provision import create_place
        from core.src.modules.tenancy.infrastructure.setup import Conflict

        operator = User.objects.create_user("operator")
        key = uuid4()
        with self.assertRaises(PermissionDenied):
            create_place(operator.pk, self.user.pk, key, "Cafe")
        operator.is_superuser = True
        operator.save()
        place = create_place(operator.pk, self.user.pk, key, "Cafe")
        self.assertEqual(create_place(operator.pk, self.user.pk, key, "Cafe"), place)
        with self.assertRaises(Conflict):
            create_place(operator.pk, self.user.pk, key, "Changed")
        grant = ManagementGrant.objects.get(tenant_id=place)
        self.assertEqual(grant.user_id, self.user.pk)
        self.assertEqual(self.save(branch(), url=ROOT + str(grant.pk) + "/"), 200)
        foreign = self.client.get(ROOT + str(grant.pk) + "/").json()["branches"][0]
        self.assertEqual(self.save(foreign), 403)
        self.assertEqual(self.client.get(self.url).json()["branches"], [])

    @override_settings(PLATFORM_MFA=True)
    def test_setup_command_requires_mfa(self) -> None:
        from io import StringIO
        from unittest.mock import patch

        from django.core.management import CommandError, call_command

        password = secrets.token_urlsafe()
        actor = User.objects.create_superuser("platform", password=password)
        device = TOTPDevice(user=actor, confirmed=True)
        device.save()
        key = uuid4()
        args = [
            "create_place",
            "--operator",
            actor.username,
            "--owner-id",
            str(self.user.pk),
            "--request-id",
            str(key),
            "--name",
            "Cafe",
        ]
        output = StringIO()
        with (
            patch(
                "core.src.modules.tenancy.management.commands.create_place.getpass",
                side_effect=[password, "invalid"],
            ),
            self.assertRaises(CommandError),
        ):
            call_command(*args, stdout=output)
        self.assertFalse(Tenant.objects.filter(pk=key).exists())
        with patch(
            "core.src.modules.tenancy.management.commands.create_place.getpass",
            side_effect=[password, f"{totp(device.bin_key):06d}"],
        ):
            call_command(*args, stdout=output)
        self.assertEqual(output.getvalue().strip(), str(key))
        self.assertTrue(
            ManagementGrant.objects.filter(
                user=self.user, tenant_id=key, owner=True
            ).exists()
        )
