from pathlib import Path
from secrets import token_urlsafe

from django.contrib.auth import authenticate, login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import (
    FileResponse,
    Http404,
    HttpRequest,
    HttpResponse,
    HttpResponseRedirect,
)
from django.middleware.csrf import get_token, rotate_token
from django.template import Context
from django.utils.html import escape
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_safe

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import grants
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.identity.models import ManagementGrant
from core.src.modules.platform.infrastructure.prices import prices
from core.src.modules.tenancy.infrastructure.setup import scope
from core.src.modules.tenancy.models import Branch

from .device import trusted_origin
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
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; font-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    response["Referrer-Policy"] = "same-origin"
    return response


@require_safe
def home(request: HttpRequest) -> HttpResponse:
    return render("home.html", pricing=prices())


@transaction.atomic
def overview(request: HttpRequest) -> dict[str, str]:
    if not lock_live_session(request.session.session_key):
        raise PermissionDenied
    if not request.user.is_authenticated:
        raise PermissionDenied
    accounts = grants(request.user.pk, "web_owner")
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
    return dict(place=grant.tenant.name, branch=branch.name if branch else "")


ROOT = Path(__file__).resolve().parents[2]
ADMIN = ROOT / "frontend" / "admin" / "dist" / "site"
POS = ROOT / "desktop" / "pos" / "dist" / "site"


@require_safe
def workspace(
    request: HttpRequest, station: bool = False, place: str = "", branch: str = ""
) -> HttpResponse:
    page = ((POS if station else ADMIN) / "index.html").read_text(encoding="utf8")
    if request.session.get("admin_device") == "web_owner":
        page = page.replace("<html ", '<html data-owner="true" ', 1)
        page = page.replace(
            '<div id="root"></div>',
            f'<div id="root">{escape(place)} {escape(branch)}</div>',
        )
    return HttpResponse(
        page,
        headers={
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "same-origin",
        },
    )


@require_safe
def asset(request: HttpRequest, path: str, station: bool = False) -> FileResponse:
    directory = POS if station else ADMIN
    file = (directory / path).resolve()
    if (
        not file.is_relative_to(directory.resolve())
        or file.suffix not in {".js", ".css", ".webp", ".woff2", ".svg", ".png", ".jpg"}
        or not file.is_file()
    ):
        raise Http404
    return FileResponse(file.open("rb"))


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters()
@sensitive_variables()
def owner(request: HttpRequest) -> HttpResponse:
    if not trusted_origin(request):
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
            if request.session.get("admin_device") == "web_owner":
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
        login(request, user)
        request.session["admin_device"] = "web_owner"
        request.session.set_expiry(1800)
        return HttpResponseRedirect("/owner/")
    if request.session.get("admin_device") != "web_owner":
        return screen()
    try:
        data = overview(request)
        return workspace(request, place=data["place"], branch=data["branch"])
    except PermissionDenied:
        return screen(403, denied=True)
