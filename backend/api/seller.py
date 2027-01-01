from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.middleware.csrf import get_token, rotate_token
from django.template import Context, Engine
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.management import verify
from core.src.modules.platform.infrastructure.subscriptions import operator
from core.src.modules.tenancy.infrastructure.setup import Conflict

from .seller_service import process, setup_password

templates = Engine(
    dirs=[str(Path(__file__).with_name("templates"))],
    loaders=[
        (
            "django.template.loaders.cached.Loader",
            ["django.template.loaders.filesystem.Loader"],
        )
    ],
)


def page(
    request: HttpRequest, view: str, status: int = 200, /, **kwargs: object
) -> HttpResponse:
    nonce = token_urlsafe(18)
    context = Context(
        dict(
            view=view,
            require_otp=settings.PLATFORM_MFA,
            csrf_token=get_token(request),
            key=str(uuid4()),
            nonce=nonce,
            **kwargs,
        ),
        use_l10n=False,
    )
    response = HttpResponse(
        templates.get_template("seller.html").render(context), status=status
    )
    response["Content-Security-Policy"] = (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; font-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    response["Referrer-Policy"] = "same-origin"
    return response


@sensitive_variables()
def login(request: HttpRequest) -> HttpResponse:
    data = request.POST
    username = data.get("username", "")[:150]
    if not allow_attempt(username, request.META.get("REMOTE_ADDR", "")):
        return page(request, "limited", 429)
    user = authenticate(request, username=username, password=data.get("password", ""))
    if not user:
        return page(request, "login", 401, failed=True)
    device = verify(user.pk, data.get("otp", "")) if settings.PLATFORM_MFA else None
    if settings.PLATFORM_MFA and not device:
        return page(request, "login", 401, failed=True)
    signature = user.get_session_auth_hash()
    with transaction.atomic():
        operator(user.pk, device, signature)
    request.session.flush()
    rotate_token(request)
    request.session.update(
        dict(seller=user.pk, seller_device=device, seller_hash=signature)
    )
    request.session.set_expiry(900)
    return HttpResponseRedirect("/control/")


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters()
@sensitive_variables()
def seller(request: HttpRequest, invite: bool = False) -> HttpResponse:
    local = request.META.get("REMOTE_ADDR") in (
        "127.0.0.1",
        "::1",
    ) and request.get_host().split(":")[0] in ("localhost", "127.0.0.1")
    if not request.is_secure() and not local:
        return HttpResponse(status=403)
    if request.method == "POST" and (
        request.content_type != "application/x-www-form-urlencoded"
        and request.content_type != "multipart/form-data"
        or int(request.META.get("CONTENT_LENGTH") or 0) > 16384
    ):
        return HttpResponse(status=400)
    try:
        if invite:
            if request.method == "GET":
                return page(request, "invite")
            data = request.POST
            username = data["username"].strip().lower()
            if not allow_attempt(username, request.META.get("REMOTE_ADDR", "")):
                return page(request, "limited", 429)
            setup_password(
                username, data["code"].strip(), data["password"], data["confirm"]
            )
            return page(request, "done")
        action = request.POST.get("action")
        if action == "login":
            return login(request)
        if "seller" not in request.session:
            return page(request, "login", 403 if request.method == "POST" else 200)
        if action == "logout":
            request.session.flush()
            rotate_token(request)
            return HttpResponseRedirect("/control/")
        result = process(request)
        if request.method == "GET":
            return page(request, "dashboard", **result)
        if action == "prices":
            return HttpResponseRedirect("/control/#pricing")
        if result:
            return page(request, "issued", **result)
        return HttpResponseRedirect("/control/")
    except PermissionDenied:
        if "seller" in request.session:
            request.session.flush()
        return page(request, "login", 403, failed=True)
    except (FileExistsError, Conflict, IntegrityError):
        return page(request, "conflict", 409)
    except (ValueError, KeyError):
        return page(request, "invite" if invite else "invalid", 400, failed=True)
