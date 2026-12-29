"""Require a provisioned workstation before serving non-customer routes."""

import secrets
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound


def require_device(
    get_response: Callable[[HttpRequest], HttpResponse],
) -> Callable[[HttpRequest], HttpResponse]:
    def gate(request: HttpRequest) -> HttpResponse:
        path = request.path_info
        if path.startswith(("/menu/", "/api/v1/customer/")) or path == "/api/v1/scan/":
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
