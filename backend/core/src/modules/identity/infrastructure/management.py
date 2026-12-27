from uuid import UUID

from django.apps import apps
from django.core.exceptions import PermissionDenied
from django.db import transaction

from ..models import ManagementGrant


@transaction.atomic
def verify(user_id: int, token: str) -> int | None:
    devices = apps.get_model("otp_totp", "TOTPDevice")
    if not token.isascii() or not token.isdecimal() or len(token) != 6:
        return None
    for device in (
        devices.objects.select_for_update()
        .filter(user_id=user_id, confirmed=True)
        .order_by("pk")
    ):
        if device.verify_token(token):
            return int(device.pk)
    return None


def grants(
    uid: int, device: object, grant_id: UUID | None = None
) -> list[ManagementGrant]:
    devices = apps.get_model("otp_totp", "TOTPDevice")
    if (
        not isinstance(device, int)
        or not devices.objects.select_for_update()
        .filter(pk=device, user_id=uid, confirmed=True, user__is_active=True)
        .exists()
    ):
        raise PermissionDenied
    rows = (
        ManagementGrant.objects.filter(active=True, user_id=uid)
        .select_related("tenant")
        .select_for_update(of=("self",))
    )
    if grant_id:
        rows = rows.filter(pk=grant_id)
    result = list(rows.order_by("id"))
    if not result:
        raise PermissionDenied
    return result


def verify_provisioning(actor: int, owner: int) -> None:
    from django.contrib.auth.models import User

    accounts = {
        u.pk: u
        for u in User.objects.select_for_update()
        .filter(pk__in=[actor, owner], is_active=True)
        .order_by("pk")
    }
    if len(accounts) != 2 or not accounts[actor].has_perm("tenancy.add_tenant"):
        raise PermissionDenied
    devices = apps.get_model("otp_totp", "TOTPDevice")
    if (
        not devices.objects.select_for_update()
        .filter(user_id=owner, confirmed=True)
        .exists()
    ):
        raise PermissionDenied


def grant_owner(tenant_id: UUID, owner: int) -> None:
    ManagementGrant.objects.create(
        pk=tenant_id, user_id=owner, tenant_id=tenant_id, owner=True
    )


def photo_grants() -> list[UUID]:
    return list(
        ManagementGrant.objects.filter(active=True, user__is_active=True).values_list(
            "pk", flat=True
        )
    )


def live_grant(key: UUID) -> ManagementGrant | None:
    return (
        ManagementGrant.objects.select_for_update(of=("self", "user"))
        .select_related("user")
        .filter(pk=key, active=True, user__is_active=True)
        .first()
    )
