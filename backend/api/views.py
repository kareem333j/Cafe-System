from uuid import UUID

from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .services import read_branch


@never_cache
@require_GET
def branch_detail(request: HttpRequest, branch_id: UUID) -> JsonResponse:
    if not request.user.is_authenticated:
        return JsonResponse({"code": "authentication_required"}, status=401)
    try:
        selected = UUID(str(request.session.get("branch_id")))
        tenant_id = UUID(str(request.session.get("tenant_id")))
    except ValueError:
        return JsonResponse({"code": "scope_required"}, status=403)
    branch = read_branch(request.user.pk, tenant_id, branch_id, selected)
    if branch is None:
        return JsonResponse({"code": "not_found"}, status=404)
    return JsonResponse(branch)
