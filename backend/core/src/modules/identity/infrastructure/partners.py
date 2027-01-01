from uuid import UUID

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.views.decorators.debug import sensitive_variables

from ..domain.customer import password
from ..models import ManagementGrant


def owners(tenant: UUID) -> list[dict[str, str]]:
    return [
        dict(
            id=str(g.pk),
            username=g.user.username,
            name=g.user.first_name or g.user.username,
        )
        for g in ManagementGrant.objects.filter(
            tenant_id=tenant,
            owner=True,
            active=True,
            branch__isnull=True,
            user__is_active=True,
        )
        .select_related("user")
        .order_by("user_id")
    ]


@sensitive_variables()
def credentials(tenant: UUID, actor: int, data: dict[str, object]) -> User:
    user = User.objects.select_for_update().get(pk=actor, is_active=True)
    current = data["current"]
    if (
        not isinstance(current, str)
        or not current
        or len(current) > 128
        or not user.check_password(current)
    ):
        raise PermissionDenied
    new = password(data["password"])
    if data["action"] == "partner":
        name, username = data["name"], data["username"]
        if (
            not isinstance(name, str)
            or not name.strip()
            or not name.isprintable()
            or len(name) > 100
            or not isinstance(username, str)
            or not username.strip()
            or not username.isprintable()
            or len(username) > 150
        ):
            raise ValueError
        user = User(username=username.strip(), first_name=name.strip())
        user.set_password(new)
        user.full_clean()
        user.save(force_insert=True)
        ManagementGrant.objects.create(user=user, tenant_id=tenant, owner=True)
    else:
        user.set_password(new)
        user.save(update_fields=["password"])
    return user
