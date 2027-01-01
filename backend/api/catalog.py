import json
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.menu import Conflict, Missing, identifier
from core.src.modules.catalog.infrastructure.menu import Menu
from core.src.modules.catalog.infrastructure.photos import checked
from core.src.modules.catalog.infrastructure.releases import active, review
from core.src.modules.catalog.models import Photo
from core.src.modules.identity.infrastructure.management import grants
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.identity.models import ManagementGrant
from core.src.modules.tenancy.infrastructure.branches import (
    directory,
    lock_catalog_branches,
)
from core.src.modules.tenancy.infrastructure.scope import bind_branch


def authorize(
    request: HttpRequest, grant_id: UUID, branch_id: UUID
) -> tuple[int, ManagementGrant, list[ManagementGrant]]:
    if not request.user.is_authenticated or not lock_live_session(
        request.session.session_key
    ):
        raise PermissionDenied
    uid = request.user.pk
    allowed = grants(uid, request.session.get("admin_device"))
    grant = next((g for g in allowed if g.pk == grant_id), None)
    if not grant or (not grant.owner and grant.branch_id != branch_id):
        raise PermissionDenied
    return uid, grant, allowed


@transaction.atomic(durable=True)
def execute(
    request: HttpRequest,
    grant_id: UUID,
    branch_id: UUID,
    section: str,
    edition: UUID | None,
) -> dict[str, object]:
    uid, grant, allowed = authorize(request, grant_id, branch_id)
    tenant = grant.tenant_id
    data: dict[str, object] = {}
    source = None
    if request.method == "POST":
        if request.content_type != "application/json" or len(request.body) > 262144:
            raise ValueError
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError
        if len(request.body) > 65536 and not (
            section == "catalog" and data.get("kind") == "bulk"
        ):
            raise ValueError
        if section == "catalog" and data.get("kind") == "copy":
            source = identifier(data["source"])
            if source == branch_id:
                raise ValueError
            if not any(
                g.tenant_id == tenant and (g.owner or g.branch_id == source)
                for g in allowed
            ):
                raise PermissionDenied
    lock_catalog_branches(tenant, {branch_id, source} if source else {branch_id})
    bind_branch(tenant, branch_id)
    menu = Menu(tenant, branch_id)
    if section == "published":
        return active(menu, data if request.method == "POST" else None)
    if section == "releases":
        if request.method == "GET":
            return review(menu, edition)
        if edition:
            raise ValueError
        return review(
            menu,
            identifier(data["source"]) if data["source"] is not None else None,
            uid,
            identifier(request.headers.get("Idempotency-Key")),
            data,
        )
    if request.method == "GET":
        customer = request.GET.get("view") == "customer"
        result = menu.snapshot(customer)
        if not customer and not grant.owner:
            destinations = {
                g.branch_id: str(g.pk)
                for g in allowed
                if g.tenant_id == tenant and g.branch_id and g.branch_id != branch_id
            }
            result["destinations"] = [
                {**description, "grant": destinations[UUID(description["branch_id"])]}
                for description in directory(
                    uid, [(tenant, k) for k in destinations], management=True
                )
            ]
        return result

    def load_source() -> tuple[str, dict[str, object], Photo | None]:
        if not source:
            raise ValueError
        bind_branch(tenant, source)
        item = Menu(tenant, source).get_item(data)
        result = (
            item.category.name,
            item.details,
            checked(tenant, source, item.details["image"], True),
        )
        bind_branch(tenant, branch_id)
        return result

    return menu.apply(
        uid, identifier(request.headers.get("Idempotency-Key")), data, load_source
    )


@never_cache
@require_http_methods(["GET", "POST"])
def catalog(
    request: HttpRequest,
    grant_id: UUID,
    branch_id: UUID,
    section: str = "catalog",
    edition: UUID | None = None,
) -> JsonResponse:
    try:
        return JsonResponse(execute(request, grant_id, branch_id, section, edition))
    except PermissionDenied:
        return JsonResponse({"code": "forbidden"}, status=403)
    except Missing:
        return JsonResponse({"code": "not_found"}, status=404)
    except Conflict:
        return JsonResponse({"code": "conflict"}, status=409)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"code": "invalid_item"}, status=400)
