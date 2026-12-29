from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from core.src.modules.catalog.domain.menu import Missing
from core.src.modules.catalog.infrastructure.menu import Menu
from core.src.modules.catalog.infrastructure.photos import checked, rendition
from core.src.modules.catalog.infrastructure.releases import active, public_photo
from core.src.modules.floor.domain.plan import identifier
from core.src.modules.floor.infrastructure.layout import Floor
from core.src.modules.identity.infrastructure.customers import current
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.orders.infrastructure.records import Records
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches


@never_cache
@require_GET
@transaction.atomic
def visit_menu(
    request: HttpRequest,
    target: UUID,
    index: int | None = None,
    edition: UUID | None = None,
    item: UUID | None = None,
    width: int = 0,
    fmt: str = "",
) -> HttpResponse:
    session = request.session
    ctx = session.get("floor_scan")
    try:
        if not isinstance(ctx, dict) or not lock_live_session(session.session_key):
            raise PermissionDenied
        tenant = identifier(ctx["tenant"])
        site = identifier(ctx["branch"])
        lock_catalog_branches(tenant, {site})
        if not current(tenant, session.get("customer")):
            raise PermissionDenied
        order = Records(tenant, site).active_order(
            identifier(session["customer"]["id"]), identifier(ctx["nonce"]), target
        )
        if not order:
            raise PermissionDenied
        Floor(tenant, site).active_code(identifier(ctx["code"]))
        if index is not None:
            if not 0 <= index < len(order.lines):
                raise Missing
            ref = order.lines[index]["details"]["image"]
            photo = checked(tenant, site, ref, True)
            if not photo:
                raise Missing
            return HttpResponse(
                rendition(photo, ref.split(":")[1] + "-160.webp"),
                content_type="image/webp",
            )
        menu = Menu(tenant, site)
        if edition and item:
            return HttpResponse(
                public_photo(menu, edition, item, width, fmt),
                content_type="image/" + fmt,
            )
        return JsonResponse(active(menu, None))
    except (PermissionDenied, KeyError, ValueError):
        return JsonResponse({"state": "denied"}, status=403)
    except Missing:
        return JsonResponse({"state": "missing"}, status=404)
