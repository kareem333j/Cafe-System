import json
from io import BytesIO
from uuid import UUID, uuid4

import segno
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from core.src.modules.floor.domain.plan import Conflict, identifier
from core.src.modules.floor.infrastructure.layout import Floor, resolve, token
from core.src.modules.tenancy.infrastructure.branches import (
    describe,
    lock_catalog_branches,
)

from .catalog import authorize


def body(request: HttpRequest, *, limit: int = 4096) -> dict[str, object]:
    if request.content_type != "application/json" or len(request.body) > limit:
        raise ValueError
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError
    return data


@never_cache
@require_http_methods(["GET", "POST"])
def management(
    request: HttpRequest, grant_id: UUID, branch_id: UUID, code_id: UUID | None = None
) -> HttpResponse:
    try:
        with transaction.atomic():
            actor, grant, _ = authorize(request, grant_id, branch_id)
            tenant = grant.tenant_id
            lock_catalog_branches(tenant, {branch_id})
            floor = Floor(tenant, branch_id)
            if request.method == "POST":
                if code_id:
                    raise ValueError
                return JsonResponse(
                    floor.apply(
                        actor,
                        identifier(request.headers.get("Idempotency-Key")),
                        body(request),
                    )
                )
            if not code_id:
                return JsonResponse(floor.snapshot())
            link = (
                request.build_absolute_uri("/menu/")
                + "#"
                + token(floor.active_code(code_id))
            )
        stream = BytesIO()
        segno.make_qr(link, error="m").save(stream, kind="png", scale=9, border=4)
        return HttpResponse(stream.getvalue(), content_type="image/png")
    except Conflict:
        return JsonResponse({"code": "conflict"}, status=409)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"code": "invalid"}, status=400)


def context(request: HttpRequest, data: dict[str, object]) -> dict[str, object]:
    now = int(timezone.now().timestamp())
    if "token" in data:
        request.session.pop("floor_scan", None)
        if set(data) != {"token"}:
            raise ValueError
        found = resolve(data["token"])
        ctx = dict(
            tenant=str(found.tenant_id),
            branch=str(found.branch_id),
            code=str(found.pk),
            nonce=str(uuid4()),
            expires=now + 900,
        )
    else:
        saved = request.session.get("floor_scan")
        if not isinstance(saved, dict) or saved["expires"] <= now:
            raise PermissionDenied
        ctx = dict(saved)
    tenant = identifier(ctx["tenant"])
    branch = identifier(ctx["branch"])
    lock_catalog_branches(tenant, {branch})
    floor = Floor(tenant, branch)
    code = floor.active_code(identifier(ctx["code"]))
    if data and "token" not in data:
        if (
            set(data) != {"nonce", "table"}
            or ctx["nonce"] != data["nonce"]
            or code.table_id
        ):
            raise PermissionDenied
        ctx["selected"] = str(identifier(data["table"]))
        ctx["nonce"] = str(uuid4())
    selected = identifier(ctx["selected"]) if "selected" in ctx else None
    try:
        result = floor.selection(code, selected)
    except Conflict:
        ctx.pop("selected", None)
        request.session["floor_scan"] = ctx
        raise
    if data:
        request.session["floor_scan"] = ctx
    place = describe(tenant, branch)
    return dict(
        **result, nonce=ctx["nonce"], branch=place["name"], tenant=place["tenant"]
    )


@never_cache
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def scan(request: HttpRequest) -> JsonResponse:
    try:
        with transaction.atomic():
            if request.method == "GET" and (
                "init" in request.GET or "floor_scan" not in request.session
            ):
                return JsonResponse({"mode": None})
            data = body(request) if request.method == "POST" else {}
            return JsonResponse(context(request, data))
    except PermissionDenied:
        return JsonResponse({"code": "invalid_scan"}, status=403)
    except Conflict:
        return JsonResponse({"code": "occupied"}, status=409)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"code": "invalid"}, status=400)
