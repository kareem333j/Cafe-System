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
from core.src.modules.catalog.domain.menu import Missing, current_details
from core.src.modules.floor.domain.plan import Conflict, identifier
from core.src.modules.identity.infrastructure.customers import current, secret
from core.src.modules.identity.infrastructure.grants import may_receive
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.orders.infrastructure.records import Records, Stale
from core.src.modules.orders.models import Payment, VisitSignal
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches

from .floor import body
from .order_service import confirm


def current_receipt(receipt: dict[str, object]) -> dict[str, object]:
    """Project historical lines without changing stored financial snapshots."""
    lines = receipt["lines"]
    if not isinstance(lines, list):
        raise ValueError
    return {
        **receipt,
        "lines": [
            {**line, "details": current_details(line["details"])} for line in lines
        ],
    }


@sensitive_variables()
@transaction.atomic(durable=True)
def handle(request: HttpRequest, branch: UUID | None, service: bool) -> JsonResponse:
    session = request.session
    if not lock_live_session(session.session_key):
        raise PermissionDenied
    if branch:
        if not request.user.is_authenticated or str(branch) != session.get("branch_id"):
            raise PermissionDenied
        tenant = identifier(session.get("tenant_id"))
        lock_catalog_branches(tenant, {branch})
        if not may_receive(request.user.pk, tenant, branch):
            raise PermissionDenied
        book = Records(tenant, branch)
        if request.method == "GET":
            return JsonResponse(
                {"orders": [current_receipt(order) for order in book.pending()]}
            )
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
    key = identifier(
        request.headers.get("X-Order-Key" if service else "Idempotency-Key")
    )
    nonce = identifier(ctx["nonce"])
    book = Records(tenant, site)
    prior = book.previous(customer, key)
    if prior and prior.selection != nonce:
        raise PermissionDenied
    if service:
        if not prior:
            raise PermissionDenied
        signals = VisitSignal.objects.filter(**book.scope, order=prior)
        paid = Payment.objects.filter(**book.scope, order=prior).exists()
        if request.method == "POST":
            attempt = identifier(request.headers.get("Idempotency-Key"))
            payload = body(request)
            kind = payload["kind"]
            stars = payload.get("stars", 0)
            note = payload.get("note", "")
            if (
                not isinstance(kind, str)
                or kind not in ("water", "help", "bill", "rating")
                or type(stars) is not int
                or not isinstance(note, str)
                or len(note) > 250
                or not note.isprintable()
                and note
            ):
                raise ValueError
            if kind == "rating":
                if (
                    set(payload) != {"kind", "stars", "note"}
                    or not 1 <= stars <= 5
                    or book.receipt(prior)["state"] != "served"
                ):
                    raise ValueError
            elif set(payload) != {"kind"}:
                raise ValueError
            previous = signals.filter(request_id=attempt).first()
            if previous:
                if (previous.kind, previous.stars, previous.note) != (
                    kind,
                    stars,
                    note,
                ):
                    raise Stale
            elif kind == "rating" and signals.filter(kind="rating").exists():
                raise Stale
            elif kind != "rating" and (
                paid or signals.filter(kind=kind, visitsignal__isnull=True).exists()
            ):
                raise Stale
            else:
                signals.create(
                    **book.scope,
                    order=prior,
                    request_id=attempt,
                    kind=kind,
                    stars=stars,
                    note=note,
                )
        return JsonResponse(
            dict(
                paid=paid,
                rated=signals.filter(kind="rating").exists(),
                pending=[]
                if paid
                else list(
                    signals.filter(
                        kind__in=["help", "water", "bill"], visitsignal__isnull=True
                    ).values_list("kind", flat=True)
                ),
            )
        )
    if request.method == "GET":
        if not prior:
            return JsonResponse({"state": "missing"}, status=404)
        receipt = book.receipt(prior)
        if (
            receipt["state"] == "served"
            and Payment.objects.filter(**book.scope, order=prior).exists()
        ):
            receipt["paid"] = True
        return JsonResponse(current_receipt(receipt))
    if request.headers.get("X-Selection") != str(nonce):
        raise PermissionDenied
    payload = body(request, limit=600000)
    digest = secret("order", fingerprint(payload))
    if prior:
        if prior.digest != digest:
            raise Stale
        return JsonResponse(current_receipt(book.receipt(prior)))
    result = confirm(request, book, customer, key, nonce, digest, payload)
    return JsonResponse(
        result, status=409 if result["state"] in ("closed", "disabled") else 200
    )


@never_cache
@require_http_methods(["GET", "POST"])
def orders(
    request: HttpRequest, branch: UUID | None = None, service: bool = False
) -> JsonResponse:
    try:
        return handle(request, branch, service)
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
