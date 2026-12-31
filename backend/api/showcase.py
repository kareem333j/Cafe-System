from datetime import timedelta
from secrets import compare_digest, token_urlsafe

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Sum
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.middleware.csrf import get_token, rotate_token
from django.template import Context
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_safe

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import grants
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.identity.models import ManagementGrant
from core.src.modules.orders.models import Order, Payment
from core.src.modules.platform.infrastructure.prices import prices
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import scope
from core.src.modules.tenancy.models import Branch

from .sales import business_day
from .seller import templates


def render(template: str, status: int = 200, **data: object) -> HttpResponse:
    nonce = token_urlsafe(18)
    response = HttpResponse(
        templates.get_template(template).render(
            Context(dict(data, nonce=nonce), use_l10n=False)
        ),
        status=status,
    )
    response["Content-Security-Policy"] = (
        f"default-src 'none'; style-src 'nonce-{nonce}'; font-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    response["Referrer-Policy"] = "same-origin"
    return response


@require_safe
def home(request: HttpRequest) -> HttpResponse:
    return render("home.html", pricing=prices())


@transaction.atomic
def overview(request: HttpRequest) -> dict[str, object]:
    if not lock_live_session(request.session.session_key):
        raise PermissionDenied
    user = User.objects.filter(pk=request.session["reader"], is_active=True).first()
    if not user or not compare_digest(
        user.get_session_auth_hash(), request.session.get("reader_hash", "")
    ):
        raise PermissionDenied
    accounts = [g for g in grants(user.pk, "password") if g.owner]
    selected = request.GET.get("cafe")
    grant = next((g for g in accounts if not selected or str(g.pk) == selected), None)
    if not grant:
        raise PermissionDenied
    tenant = grant.tenant_id
    scope(tenant, grant.pk, None)
    branches = list(
        Branch.objects.only("name", "day_start", "timezone")
        .filter(tenant_id=tenant)
        .order_by("name", "pk")
    )
    key = request.GET.get("branch")
    branch = next((b for b in branches if not key or str(b.pk) == key), None)
    if key and not branch:
        raise PermissionDenied
    result: dict[str, object] = dict(
        accounts=accounts, grant=grant, branches=branches, branch=branch
    )
    if branch:
        bind_branch(tenant, branch.pk)
        start = business_day(branch)
        filters = dict(tenant_id=tenant, branch_id=branch.pk)
        amounts = Payment.objects.filter(
            **filters, created_at__gte=start, created_at__lt=start + timedelta(days=1)
        ).aggregate(value=Sum("amount", default=0), paid=Count("pk"))
        value = amounts["value"]
        pending = Order.objects.filter(**filters, payment__isnull=True).count()
        result.update(
            day=start.date().isoformat(),
            total=f"{value // 100:,}.{value % 100:02}",
            paid=amounts["paid"],
            pending=pending,
        )
    return result


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters()
@sensitive_variables()
def owner(request: HttpRequest) -> HttpResponse:
    local = request.META.get("REMOTE_ADDR") in (
        "127.0.0.1",
        "::1",
    ) and request.get_host().split(":")[0] in ("localhost", "127.0.0.1")
    if not request.is_secure() and not local:
        return HttpResponse(status=403)
    if (
        request.method == "POST"
        and int(request.META.get("CONTENT_LENGTH") or 0) > 16384
    ):
        return HttpResponse(status=400)

    def screen(status: int = 200, /, **context: object) -> HttpResponse:
        return render("owner.html", status, csrf_token=get_token(request), **context)

    if request.method == "POST":
        if request.POST.get("action") == "logout":
            if "reader" in request.session:
                request.session.flush()
                rotate_token(request)
            return HttpResponseRedirect("/owner/")
        name = request.POST.get("username", "")[:150]
        password = request.POST.get("password", "")
        if not allow_attempt(name, request.META.get("REMOTE_ADDR", "")):
            return screen(429, limited=True)
        user = (
            authenticate(request, username=name, password=password)
            if 0 < len(password) <= 1024
            else None
        )
        if (
            not user
            or not ManagementGrant.objects.filter(
                user=user, active=True, owner=True, tenant__suspended=False
            ).exists()
        ):
            return screen(401, failed=True)
        request.session.flush()
        rotate_token(request)
        request.session.update(
            dict(reader=user.pk, reader_hash=user.get_session_auth_hash())
        )
        request.session.set_expiry(1800)
        return HttpResponseRedirect("/owner/")
    if "reader" not in request.session:
        return screen()
    try:
        return screen(**overview(request))
    except PermissionDenied:
        return screen(403, denied=True)
