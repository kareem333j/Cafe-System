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


def require_device(
    get_response: Callable[[HttpRequest], HttpResponse],
) -> Callable[[HttpRequest], HttpResponse]:
    def gate(request: HttpRequest) -> HttpResponse:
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
            or (request.method == "POST" and path == "/api/v1/platform/activation/")
            or (
                path.startswith("/demo/")
                and request.method in ("GET", "HEAD")
                and path[6:] in DEMO_FILES
            )
            or public_read(request)
        ):
            return get_response(request)
        presented = request.headers.get("X-Cafe-Device", "")
        if not (
            len(presented) == 64
            and presented.isascii()
            and any(
                secrets.compare_digest(presented, key) for key in settings.DESKTOP_KEYS
            )
        ):
            return HttpResponseNotFound(headers={"Cache-Control": "no-store"})
        response = get_response(request)
        response["Cache-Control"] = "private, no-store"
        return response

    return gate
