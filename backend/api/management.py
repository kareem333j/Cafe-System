import json
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth import authenticate, login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from core.src.modules.identity.infrastructure.grants import staff_choices
from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import (
    can_manage,
    grants,
    verify,
)
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.tenancy.infrastructure.routes import configure
from core.src.modules.tenancy.infrastructure.setup import (
    Conflict,
    save,
    scope,
    snapshot,
)

from .services import choose_branch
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
    management = can_manage(user.pk)
    selected = None
    if not management:
        with transaction.atomic():
            choices = staff_choices(user.pk)
            if "token" in data or not choices:
                return JsonResponse({"code": "invalid_credentials"}, status=401)
            if len(choices) == 1:
                tenant, branch = choices[0]
                if choose_branch(user.pk, branch) != tenant:
                    return denied()
                selected = (str(tenant), str(branch))
    request.session.flush()
    login(request, user)
    if management:
        request.session["admin_device"] = device
        request.session.set_expiry(1800)
    else:
        request.session.set_expiry(
            timezone.now() + timedelta(seconds=settings.SESSION_COOKIE_AGE)
        )
        if selected:
            request.session["tenant_id"], request.session["branch_id"] = selected
    return JsonResponse(
        {"authenticated": True, "workspace": "manage" if management else "pos"}
    )


@never_cache
@ensure_csrf_cookie
@require_http_methods(["GET", "POST"])
def setup(
    request: HttpRequest,
    grant_id: UUID | None = None,
    public_branch: UUID | None = None,
) -> JsonResponse:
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
                        "operations": any(
                            request.session["admin_device"] != "web_owner"
                            or tenant_id in {g.tenant_id for g in available}
                            for tenant_id, _ in staff_choices(request.user.pk)
                        ),
                        "grants": [
                            {"id": row.pk, "name": row.tenant.name, "owner": row.owner}
                            for row in available
                        ],
                    }
                )
            grant = available[0]
            if public_branch and (not grant.owner or grant.branch_id is not None):
                raise PermissionDenied
            scope(grant.tenant_id, grant.pk, grant.branch_id)
            if request.method == "GET":
                if public_branch:
                    return JsonResponse(
                        configure(
                            grant.tenant_id, public_branch, grant.pk, request.user.pk
                        )
                    )
                return JsonResponse(snapshot(grant.tenant_id, grant.branch_id))
            if request.content_type != "application/json" or len(request.body) > 16384:
                raise ValueError
            data = json.loads(request.body)
            if not isinstance(data, dict):
                raise ValueError
            key = UUID(request.headers.get("Idempotency-Key", ""))
            if public_branch:
                return JsonResponse(
                    configure(
                        grant.tenant_id,
                        public_branch,
                        grant.pk,
                        request.user.pk,
                        key,
                        data,
                    )
                )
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
