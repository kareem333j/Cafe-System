from datetime import timedelta
from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.middleware.csrf import rotate_token
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.edition import unit_prices
from core.src.modules.catalog.domain.menu import Conflict as MenuConflict
from core.src.modules.catalog.domain.menu import Missing
from core.src.modules.catalog.infrastructure.favorites import recipes
from core.src.modules.catalog.infrastructure.menu import Menu
from core.src.modules.catalog.infrastructure.releases import (
    active,
    public_photo,
    published_snapshot,
)
from core.src.modules.floor.domain.plan import Conflict, identifier
from core.src.modules.identity.infrastructure.customers import (
    Unconfigured,
    challenge,
    current,
    perform,
    secret,
)
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.orders.infrastructure.records import Records
from core.src.modules.pricing.domain.cart import calculate
from core.src.modules.pricing.domain.charges import charges
from core.src.modules.tenancy.infrastructure.branches import enabled_policy

from .floor import body, context
from .order_service import proof


@sensitive_variables()
@transaction.atomic
def handle(
    request: HttpRequest,
    edition: UUID | None,
    item: UUID | None,
    width: int,
    fmt: str,
    cart: bool,
    history: bool,
    favorites: bool,
) -> HttpResponse:
    session = request.session
    key = session.session_key
    if not key or not lock_live_session(key):
        raise PermissionDenied
    selected = context(request, {})
    ctx = session["floor_scan"]
    if not selected["table"] or (
        not item and request.headers.get("X-Selection") != ctx["nonce"]
    ):
        raise PermissionDenied
    tenant = identifier(ctx["tenant"])
    menu = Menu(tenant, identifier(ctx["branch"]))
    device = secret("device", key)
    valid = current(tenant, session.get("customer"))
    if favorites:
        if not valid:
            raise PermissionDenied
        try:
            command = (
                (
                    identifier(request.headers.get("Idempotency-Key")),
                    body(request, limit=32768),
                )
                if request.method == "POST"
                else None
            )
            return JsonResponse(
                recipes(menu, identifier(session["customer"]["id"]), command)
            )
        except (MenuConflict, Missing):
            return JsonResponse({"state": "changed"}, status=409)
    if history:
        if not valid or request.method != "GET":
            raise PermissionDenied
        if set(request.GET) - {"before"} or len(request.GET.getlist("before")) > 1:
            raise ValueError
        before = identifier(request.GET["before"]) if "before" in request.GET else None
        book = Records(tenant, menu.branch)
        return JsonResponse(book.history(identifier(session["customer"]["id"]), before))
    if cart:
        if not valid or request.method != "POST":
            raise PermissionDenied
        try:
            release, snapshot = published_snapshot(menu)
            payload = body(request, limit=524288)
            lookup = unit_prices(snapshot, release.version, payload["version"])
            priced = calculate(lookup, release.version, payload)
            policy = enabled_policy(tenant, menu.branch)
            if policy:
                priced["bill"] = charges(priced["total"], policy)
                priced["quote"] = signing.dumps(
                    proof(session["customer"]["id"], ctx["nonce"], payload, policy),
                    salt="customer.cart",
                )
            return JsonResponse(priced)
        except (Missing, MenuConflict):
            return JsonResponse({"state": "changed"}, status=409)
        except (ValueError, KeyError, RecursionError):
            return JsonResponse({"state": "invalid"}, status=422)
    if item and edition:
        if not valid or request.method != "GET":
            raise PermissionDenied
        return HttpResponse(
            public_photo(menu, edition, item, width, fmt), content_type="image/" + fmt
        )
    if request.method == "POST":
        data = body(request)
        if valid and data.get("action") != "logout":
            return JsonResponse({"state": "refresh"}, status=409)
        result, account = perform(
            tenant,
            device,
            request.META.get("REMOTE_ADDR", ""),
            identifier(request.headers.get("Idempotency-Key")),
            data,
        )
        if result == "logout" or account:
            session.pop("customer", None)
            if account:
                session["customer"] = dict(
                    tenant=str(tenant),
                    id=str(account.pk),
                    expires=int((timezone.now() + timedelta(hours=8)).timestamp()),
                )
            session.cycle_key()
            rotate_token(request)
        return JsonResponse(
            {"state": result}, status=429 if result == "limited" else 200
        )
    if not valid:
        return JsonResponse(
            {"state": "verify" if challenge(tenant, device) else "welcome"}
        )
    try:
        published = active(menu, None)
    except Missing:
        return JsonResponse({"state": "empty"})
    return JsonResponse({"state": "menu", **published})


@never_cache
@require_http_methods(["GET", "POST"])
def customer(
    request: HttpRequest,
    edition: UUID | None = None,
    item: UUID | None = None,
    width: int = 0,
    fmt: str = "",
    cart: bool = False,
    history: bool = False,
    favorites: bool = False,
) -> HttpResponse:
    try:
        return handle(request, edition, item, width, fmt, cart, history, favorites)
    except PermissionDenied:
        return JsonResponse({"state": "rescan"}, status=403)
    except Missing:
        return JsonResponse({"state": "missing"}, status=404)
    except Conflict:
        return JsonResponse({"state": "occupied"}, status=409)
    except Unconfigured:
        return JsonResponse({"state": "unconfigured"}, status=503)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"state": "invalid"}, status=400)
