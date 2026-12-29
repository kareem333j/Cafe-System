import json
from uuid import UUID

from django.contrib.auth import authenticate, login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import grants, verify
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.tenancy.infrastructure.setup import (
    Conflict,
    save,
    scope,
    snapshot,
)

from .staff import fields


def denied() -> JsonResponse:
    return JsonResponse({"code": "forbidden"}, status=403)


@never_cache
@require_POST
@sensitive_variables()
def sign_in(request: HttpRequest) -> JsonResponse:
    data = fields(request, "username", "password") or fields(
        request, "username", "password", "token"
    )
    if not data or len(data["username"]) > 150 or len(data["password"]) > 1024:
        return JsonResponse({"code": "invalid_request"}, status=400)
    if not allow_attempt(data["username"], request.META.get("REMOTE_ADDR", "")):
        return JsonResponse(
            {"code": "rate_limited"}, status=429, headers={"Retry-After": "60"}
        )
    user = authenticate(request, username=data["username"], password=data["password"])
    device = verify(user.pk, data["token"]) if user and "token" in data else "password"
    if not user or device is None:
        return JsonResponse({"code": "invalid_credentials"}, status=401)
    with transaction.atomic():
        try:
            grants(user.pk, device)
        except PermissionDenied:
            return denied()
    request.session.flush()
    login(request, user)
    request.session["admin_device"] = device
    request.session.set_expiry(1800)
    return JsonResponse({"authenticated": True})


@never_cache
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def setup(request: HttpRequest, grant_id: UUID | None = None) -> JsonResponse:
    if not request.user.is_authenticated or "admin_device" not in request.session:
        return denied() if grant_id else JsonResponse({"grants": []})
    try:
        with transaction.atomic(durable=True):
            if not lock_live_session(request.session.session_key):
                raise PermissionDenied
            available = grants(
                request.user.pk, request.session["admin_device"], grant_id
            )
            if grant_id is None:
                if request.method != "GET":
                    return JsonResponse({"code": "invalid_request"}, status=405)
                return JsonResponse(
                    {
                        "grants": [
                            {"id": row.pk, "name": row.tenant.name, "owner": row.owner}
                            for row in available
                        ]
                    }
                )
            grant = available[0]
            scope(grant.tenant_id, grant.pk, grant.branch_id)
            if request.method == "GET":
                return JsonResponse(snapshot(grant.tenant_id, grant.branch_id))
            if request.content_type != "application/json" or len(request.body) > 16384:
                raise ValueError
            data = json.loads(request.body)
            if not isinstance(data, dict):
                raise ValueError
            key = UUID(request.headers.get("Idempotency-Key", ""))
            return JsonResponse(
                save(
                    grant.tenant_id,
                    grant.branch_id,
                    grant.pk,
                    request.user.pk,
                    key,
                    data,
                )
            )
    except PermissionDenied:
        if grant_id is None:
            request.session.flush()
            return JsonResponse({"grants": []})
        return denied()
    except (ValueError, RecursionError):
        return JsonResponse({"code": "invalid_setup"}, status=400)
    except Conflict:
        return JsonResponse({"code": "conflict"}, status=409)
