import json

from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from core.src.modules.identity.infrastructure.limits import activation_attempt
from core.src.modules.platform.infrastructure.activation import claim


# Device proof is the only credential. Never authenticate this endpoint with cookies.
@csrf_exempt
@never_cache
@require_POST
@sensitive_variables()
def activation(request: HttpRequest) -> JsonResponse:
    denied = JsonResponse({"state": "denied"}, status=403)
    if (
        not request.is_secure()
        or request.COOKIES
        or request.content_type != "application/json"
    ):
        return denied
    if not activation_attempt(request.META.get("REMOTE_ADDR", "")):
        return JsonResponse({"state": "limited"}, status=429)
    try:
        raw = request.read(2049)
        if len(raw) > 2048:
            return denied
        data = json.loads(raw)
        if not isinstance(data, dict):
            return denied
        return JsonResponse(claim(data))
    except (ValueError, PermissionDenied, RecursionError):
        return denied
