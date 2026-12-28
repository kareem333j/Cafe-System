from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.edition import fingerprint
from core.src.modules.catalog.domain.menu import Conflict as MenuConflict
from core.src.modules.catalog.domain.menu import Missing
from core.src.modules.floor.domain.plan import Conflict, identifier
from core.src.modules.identity.infrastructure.customers import current, secret
from core.src.modules.identity.infrastructure.grants import may_receive
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.orders.infrastructure.records import Records, Stale
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches

from .floor import body
from .order_service import confirm


@sensitive_variables()
@transaction.atomic(durable=True)
def handle(request: HttpRequest, branch: UUID | None) -> JsonResponse:
    session = request.session
    if not lock_live_session(session.session_key):
        raise PermissionDenied
    if branch:
        if not request.user.is_authenticated or str(branch) != session.get("branch_id"):
            raise PermissionDenied
        tenant = identifier(session.get("tenant_id"))
        if not may_receive(request.user.pk, tenant, branch):
            raise PermissionDenied
        lock_catalog_branches(tenant, {branch})
        book = Records(tenant, branch)
        if request.method == "GET":
            return JsonResponse({"orders": book.pending()})
        data = body(request)
        if set(data) != {"id", "version"}:
            raise ValueError
        return JsonResponse(
            book.accept(
                request.user.pk,
                identifier(request.headers.get("Idempotency-Key")),
                identifier(data["id"]),
                data["version"],
            )
        )
    ctx = session.get("floor_scan")
    if not isinstance(ctx, dict):
        raise PermissionDenied
    tenant = identifier(ctx["tenant"])
    site = identifier(ctx["branch"])
    lock_catalog_branches(tenant, {site})
    if not current(tenant, session.get("customer")):
        raise PermissionDenied
    customer = identifier(session["customer"]["id"])
    key = identifier(request.headers.get("Idempotency-Key"))
    nonce = identifier(ctx["nonce"])
    book = Records(tenant, site)
    prior = book.previous(customer, key)
    if prior and prior.selection != nonce:
        raise PermissionDenied
    if request.method == "GET":
        if not prior:
            return JsonResponse({"state": "missing"}, status=404)
        return JsonResponse(book.receipt(prior))
    if request.headers.get("X-Selection") != str(nonce):
        raise PermissionDenied
    payload = body(request, limit=600000)
    digest = secret("order", fingerprint(payload))
    if prior:
        if prior.digest != digest:
            raise Stale
        return JsonResponse(book.receipt(prior))
    result = confirm(request, book, customer, key, nonce, digest, payload)
    return JsonResponse(
        result, status=409 if result["state"] in ("closed", "disabled") else 200
    )


@never_cache
@require_http_methods(["GET", "POST"])
def orders(request: HttpRequest, branch: UUID | None = None) -> JsonResponse:
    try:
        return handle(request, branch)
    except PermissionDenied:
        return JsonResponse({"state": "denied"}, status=403)
    except Conflict:
        return JsonResponse({"state": "occupied"}, status=409)
    except Stale:
        return JsonResponse({"state": "stale"}, status=409)
    except (MenuConflict, Missing, signing.BadSignature):
        return JsonResponse({"state": "changed"}, status=409)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"state": "invalid"}, status=422)
