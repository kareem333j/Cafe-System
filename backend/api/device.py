"""Require a provisioned workstation before serving non-customer routes."""

import secrets
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound
from django.urls import Resolver404, resolve

from .demo_assets import DEMO_FILES


def public_read(request: HttpRequest) -> bool:
    if request.method not in ("GET", "HEAD") or not request.path_info.startswith(
        "/api/v1/"
    ):
        return False
    from .public_menu import browse

    try:
        return resolve(request.path_info).func is browse
    except Resolver404:
        return False


def trusted_origin(request: HttpRequest) -> bool:
    return request.is_secure() or (
        request.META.get("REMOTE_ADDR") in ("127.0.0.1", "::1")
        and request.get_host().split(":")[0] in ("localhost", "127.0.0.1")
    )


class require_device:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        path = request.path_info
        if (
            path.startswith(("/menu/", "/api/v1/customer/"))
            or path
            in (
                "/",
                "/owner/",
                "/demo/",
                "/api/v1/scan/",
                "/control/",
                "/control/invite/",
            )
            or (
                request.method == "POST"
                and path
                in (
                    "/api/v1/platform/activation/",
                    "/api/v1/platform/expense-sync/",
                    "/api/v1/platform/initial-sync/",
                )
            )
            or (
                path.startswith("/demo/")
                and request.method in ("GET", "HEAD")
                and path[6:] in DEMO_FILES
            )
            or public_read(request)
        ):
            return self.get_response(request)
        presented = request.headers.get("X-Cafe-Device", "")
        if not (
            len(presented) == 64
            and presented.isascii()
            and any(
                secrets.compare_digest(presented, key) for key in settings.DESKTOP_KEYS
            )
        ):
            # Session and authentication middleware run before process_view.
            if not (
                path.startswith(
                    ("/api/v1/management/", "/api/v1/staff/", "/manage/", "/pos/")
                )
                and not path.endswith("/login/")
                and settings.SESSION_COOKIE_NAME in request.COOKIES
                and trusted_origin(request)
            ):
                return HttpResponseNotFound(headers={"Cache-Control": "no-store"})
            request.META["cafe.owner_required"] = True
        response = self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        return response

    def process_view(
        self,
        request: HttpRequest,
        view: object,
        args: object,
        kwargs: dict[str, object],
    ) -> HttpResponse | None:
        if not request.META.get("cafe.owner_required"):
            return None
        if (
            request.session.get("admin_device") != "web_owner"
            or not request.user.is_authenticated
        ):
            return HttpResponseNotFound()
        # Management endpoints lock the session and check owner grants in their own transactions.
        if request.path_info.startswith("/api/v1/management/"):
            return None
        from core.src.modules.identity.models import ManagementGrant

        owned = ManagementGrant.objects.filter(
            user_id=request.user.pk, active=True, owner=True, tenant__suspended=False
        )
        if request.path_info.startswith("/api/v1/staff/"):
            tenant = request.session.get("tenant_id")
            if kwargs.get("branch") and tenant:
                owned = owned.filter(tenant_id=tenant)
        return None if owned.exists() else HttpResponseNotFound()
