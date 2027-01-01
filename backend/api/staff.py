import json
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_POST

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import can_manage
from core.src.modules.identity.infrastructure.sessions import lock_live_session

from .services import available_branches, choose_branch


@sensitive_variables()
def fields(request: HttpRequest, *names: str) -> dict[str, str] | None:
    if request.content_type != "application/json" or len(request.body) > 8192:
        return None
    try:
        body = json.loads(request.body)
    except (ValueError, RecursionError):
        return None
    if not isinstance(body, dict) or set(body) != set(names):
        return None
    for value in body.values():
        if not isinstance(value, str) or not value or "\x00" in value:
            return None
        try:
            value.encode("utf-8")
        except UnicodeError:
            return None
    return body


@never_cache
@ensure_csrf_cookie
@require_GET
def session(request: HttpRequest) -> JsonResponse:
    if request.user.is_authenticated:
        branches = available_branches(
            request.user.pk, request.session.get("admin_device") == "web_owner"
        )
        selected = request.session.get("branch_id")
        management = "admin_device" in request.session and can_manage(request.user.pk)
        if branches:
            if selected not in {b["branch_id"] for b in branches}:
                selected = None
            return JsonResponse(
                {
                    "authenticated": True,
                    "branches": branches,
                    "selected": selected,
                    "management": management,
                }
            )
        if not management:
            logout(request)
    return JsonResponse({"authenticated": False})


@never_cache
@require_POST
@sensitive_variables()
def sign_in(request: HttpRequest) -> JsonResponse:
    data = fields(request, "username", "password")
    if not data or len(data["username"]) > 150 or len(data["password"]) > 1024:
        return JsonResponse({"code": "invalid_request"}, status=400)
    if not allow_attempt(data["username"], request.META.get("REMOTE_ADDR", "")):
        return JsonResponse(
            {"code": "rate_limited"}, status=429, headers={"Retry-After": "60"}
        )
    user = authenticate(request, username=data["username"], password=data["password"])
    branches = available_branches(user.pk) if user else []
    if not user or not branches:
        return JsonResponse({"code": "invalid_credentials"}, status=401)
    request.session.flush()
    login(request, user)
    request.session.set_expiry(
        timezone.now() + timedelta(seconds=settings.SESSION_COOKIE_AGE)
    )
    return JsonResponse({"authenticated": True, "branches": branches, "selected": None})


@never_cache
@require_POST
@transaction.atomic(durable=True)
def select_branch(request: HttpRequest) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({"code": "authentication_required"}, status=401)
    try:
        branch_id = UUID((fields(request, "branch_id") or {}).get("branch_id", ""))
    except ValueError:
        return JsonResponse({"code": "invalid_request"}, status=400)
    # Two requests may have loaded the same cookie before the first rotation.
    if not lock_live_session(request.session.session_key):
        return JsonResponse({"code": "authentication_required"}, status=401)
    tenant_id = choose_branch(request.user.pk, branch_id)
    if tenant_id is None:
        return JsonResponse({"code": "not_found"}, status=404)
    if request.session.get("admin_device") == "web_owner":
        from core.src.modules.identity.infrastructure.management import grants

        if not any(
            g.tenant_id == tenant_id for g in grants(request.user.pk, "web_owner")
        ):
            return JsonResponse({"code": "not_found"}, status=404)
    request.session.cycle_key()
    request.session["tenant_id"] = str(tenant_id)
    request.session["branch_id"] = str(branch_id)
    request.session.save()
    return JsonResponse({"selected": str(branch_id)})


@never_cache
@require_POST
def sign_out(request: HttpRequest) -> HttpResponse:
    logout(request)
    return HttpResponse(status=204)
