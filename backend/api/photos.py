from uuid import UUID

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.menu import Conflict, Missing, identifier
from core.src.modules.catalog.infrastructure.photos import LIMIT, rendition, upload
from core.src.modules.catalog.models import Photo
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches

from .catalog import authorize


@never_cache
@require_http_methods(["POST", "GET"])
def photos(
    request: HttpRequest,
    grant_id: UUID,
    branch_id: UUID,
    photo_id: UUID | None = None,
    file: str = "",
) -> HttpResponse:
    try:
        raw = b""
        if request.method == "POST":
            if photo_id or len(request.FILES.getlist("photo")) != 1:
                raise ValueError
            data = request.FILES["photo"]
            if (
                not isinstance(data, UploadedFile)
                or data.size is None
                or data.size > LIMIT
            ):
                raise ValueError
            raw = data.read(LIMIT + 1)
        with transaction.atomic():
            uid, grant, _ = authorize(request, grant_id, branch_id)
            tenant = grant.tenant_id
            lock_catalog_branches(tenant, {branch_id})
            if request.method == "POST":
                photo = upload(
                    tenant,
                    branch_id,
                    grant_id,
                    uid,
                    identifier(request.headers.get("Idempotency-Key")),
                    raw,
                )
            else:
                rows = Photo.objects.defer("original").filter(
                    tenant_id=tenant, branch_id=branch_id
                )
                if not file:
                    rows = rows.defer("bundle")
                if not photo_id:
                    raise Missing
                photo = rows.get(pk=photo_id)
                if file:
                    return HttpResponse(
                        rendition(photo, file),
                        content_type="image/" + file.split(".")[-1],
                    )
            return JsonResponse(
                dict(id=photo.pk, status=photo.status, **photo.manifest)
            )
    except (Photo.DoesNotExist, Missing):
        return JsonResponse({"code": "missing"}, status=404)
    except Conflict:
        return JsonResponse({"code": "conflict"}, status=409)
    except ValueError:
        return JsonResponse({"code": "invalid_photo"}, status=400)
