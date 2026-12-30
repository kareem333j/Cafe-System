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


def can_manage(uid: int) -> bool:
    return ManagementGrant.objects.filter(
        user_id=uid, active=True, tenant__suspended=False, user__is_active=True
    ).exists()


def grants(
    uid: int, device: object, grant_id: UUID | None = None
) -> list[ManagementGrant]:
    devices = apps.get_model("otp_totp", "TOTPDevice")
    if device != "password" and (
        not isinstance(device, int)
        or not devices.objects.select_for_update()
        .filter(pk=device, user_id=uid, confirmed=True, user__is_active=True)
        .exists()
    ):
        raise PermissionDenied
    rows = (
        ManagementGrant.objects.filter(
            active=True, tenant__suspended=False, user_id=uid, user__is_active=True
        )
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


def grant_owner(tenant_id: UUID, owner: int) -> None:
    ManagementGrant.objects.create(
        pk=tenant_id, user_id=owner, tenant_id=tenant_id, owner=True
    )


def photo_grants() -> list[UUID]:
    return list(
        ManagementGrant.objects.filter(
            active=True, tenant__suspended=False, user__is_active=True
        ).values_list("pk", flat=True)
    )


def live_grant(key: UUID) -> ManagementGrant | None:
    return (
        ManagementGrant.objects.select_for_update(of=("self", "user"))
        .select_related("user")
        .filter(pk=key, active=True, tenant__suspended=False, user__is_active=True)
        .first()
    )


def new_owner(username: str) -> int:
    import re

    from django.contrib.auth.models import User

    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,63}", username):
        raise ValueError
    if User.objects.filter(username__iexact=username).exists():
        raise FileExistsError
    return User.objects.create_user(username, is_active=False).pk


def activate_owner(owner: int, password: str) -> None:
    from django.contrib.auth.models import User

    user = (
        User.objects.select_for_update()
        .filter(pk=owner, is_active=False, is_staff=False, is_superuser=False)
        .first()
    )
    if (
        not user
        or user.has_usable_password()
        or len(password) < 12
        or len(password) > 128
        or password.isdecimal()
        or user.username.casefold() in password.casefold()
        or not password.strip()
    ):
        raise ValueError
    user.set_password(password)
    user.is_active = True
    user.save(update_fields=["password", "is_active"])
