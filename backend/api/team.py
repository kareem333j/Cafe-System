from uuid import UUID

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    NumericPasswordValidator,
    UserAttributeSimilarityValidator,
)
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.edition import fingerprint
from core.src.modules.floor.domain.plan import identifier
from core.src.modules.identity.domain.customer import password
from core.src.modules.identity.infrastructure.customers import secret
from core.src.modules.identity.models import BranchAccess, ManagementGrant, TeamAction
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches

from .catalog import authorize
from .floor import body

FLAGS = (
    "active",
    "can_receive_orders",
    "can_collect",
    "can_create_orders",
    "can_search_history",
    "can_prepare_bar",
    "can_prepare_kitchen",
    "can_handoff",
)


def exclusive_accounts(branch: UUID) -> QuerySet[User]:
    return (
        User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
        .exclude(
            pk__in=BranchAccess.objects.exclude(branch_id=branch).values("user_id")
        )
        .exclude(pk__in=ManagementGrant.objects.values("user_id"))
        .exclude(groups__isnull=False)
        .exclude(user_permissions__isnull=False)
    )


@sensitive_variables()
def credentials(user: User, data: dict[str, object]) -> None:
    username = data["username"]
    if (
        not isinstance(username, str)
        or not username.strip()
        or not username.isprintable()
    ):
        raise ValueError
    user.username = username.strip()
    if "password" in data:
        raw = password(data["password"])
        for validator in (
            CommonPasswordValidator(),
            NumericPasswordValidator(),
            UserAttributeSimilarityValidator(),
        ):
            validator.validate(raw, user)
        user.set_password(raw)
    user.full_clean()
    user.save()


@transaction.atomic
def manage(request: HttpRequest, grant_id: UUID, branch: UUID) -> JsonResponse:
    uid, grant, _ = authorize(request, grant_id, branch)
    if not grant.owner:
        raise PermissionDenied
    lock_catalog_branches(grant.tenant_id, {branch})
    rows = (
        BranchAccess.objects.filter(
            tenant_id=grant.tenant_id,
            branch_id=branch,
            user__is_staff=False,
            user__is_superuser=False,
        )
        .select_related("user")
        .exclude(user_id=uid)
    )
    if request.method == "GET":
        editable = set(
            exclusive_accounts(branch)
            .filter(pk__in=rows.values("user_id"))
            .values_list("pk", flat=True)
        )
        return JsonResponse(
            dict(
                members=[
                    dict(
                        id=r.pk,
                        username=r.user.username,
                        archived=r.archived,
                        editable=r.user_id in editable,
                        version=r.revision,
                        flags={k: getattr(r, k) for k in FLAGS},
                    )
                    for r in rows.order_by("user__username")
                ]
            )
        )
    data = body(request)
    archive = set(data) == {"id", "version", "archived"}
    flags = dict.fromkeys(FLAGS, False) if archive else data["flags"]
    if (
        not isinstance(flags, dict)
        or set(flags) != set(FLAGS)
        or any(type(v) is not bool for v in flags.values())
        or (
            any(
                flags[k]
                for k in ("can_collect", "can_create_orders", "can_search_history")
            )
            and not flags["can_receive_orders"]
        )
    ):
        raise ValueError
    key = identifier(request.headers.get("Idempotency-Key"))
    digest = secret("team", fingerprint([str(branch), data]))
    prior = TeamAction.objects.filter(actor_id=uid, key=key).first()
    if prior:
        if prior.digest != digest:
            raise IntegrityError
        return JsonResponse(dict(saved=True))
    if set(data) == {"username", "password", "flags"}:
        user = User()
        credentials(user, data)
        access = BranchAccess(user=user, tenant_id=grant.tenant_id, branch_id=branch)
    elif (
        (
            archive
            or set(data)
            in (
                {"id", "version", "flags"},
                {"id", "version", "flags", "username"},
                {"id", "version", "flags", "username", "password"},
            )
        )
        and type(data["id"]) is int
        and type(data["version"]) is int
    ):
        access = rows.select_for_update(of=("self",)).get(pk=data["id"])
        if data["version"] != access.revision:
            raise IntegrityError
        if archive:
            if (
                type(data["archived"]) is not bool
                or data["archived"] == access.archived
            ):
                raise ValueError
            access.archived = data["archived"]
        elif access.archived:
            raise PermissionDenied
        elif "username" in data:
            user = User.objects.select_for_update().get(pk=access.user_id)
            if not exclusive_accounts(branch).filter(pk=user.pk).exists():
                raise PermissionDenied
            credentials(user, data)
        access.revision += 1
    else:
        raise ValueError
    for flag in FLAGS:
        setattr(access, flag, flags[flag])
    access.can_read = access.active
    access.save()
    TeamAction.objects.create(access=access, actor_id=uid, key=key, digest=digest)
    return JsonResponse(dict(saved=True))


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables()
def team(request: HttpRequest, grant_id: UUID, branch: UUID) -> JsonResponse:
    try:
        return manage(request, grant_id, branch)
    except (PermissionDenied, BranchAccess.DoesNotExist):
        return JsonResponse(dict(state="denied"), status=403)
    except IntegrityError:
        return JsonResponse(dict(state="changed"), status=409)
    except (ValueError, KeyError, ValidationError, RecursionError):
        return JsonResponse(dict(state="invalid"), status=422)
