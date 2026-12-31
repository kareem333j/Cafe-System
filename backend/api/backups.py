from tempfile import TemporaryFile
from typing import BinaryIO, cast
from uuid import UUID

from cryptography.exceptions import InvalidTag
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from core.src.modules.identity.infrastructure.management import grants
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from worker.snapshot import compare, create


@transaction.atomic
def authorize(request: HttpRequest, grant_id: UUID) -> None:
    if not request.user.is_authenticated or not lock_live_session(
        request.session.session_key
    ):
        raise PermissionDenied
    grant = grants(request.user.pk, request.session.get("admin_device"), grant_id)[0]
    if not grant.owner or grant.branch_id is not None:
        raise PermissionDenied


@never_cache
@require_POST
def backup(request: HttpRequest, grant_id: UUID) -> HttpResponse | FileResponse:
    try:
        authorize(request, grant_id)
        if len(settings.CAFE_BACKUP_KEY) < 32:
            return JsonResponse({"code": "unconfigured"}, status=503)
        if request.content_type == "multipart/form-data":
            upload = request.FILES.get("archive")
            if not upload or upload.file is None:
                raise ValueError
            counts = compare(grant_id, cast(BinaryIO, upload.file))
            authorize(request, grant_id)
            return JsonResponse(counts)
        if request.content_type != "application/json" or request.body != b"{}":
            raise ValueError
        output = TemporaryFile(mode="w+b")
        try:
            create(grant_id, cast(BinaryIO, output))
            authorize(request, grant_id)
            output.seek(0)
            return FileResponse(
                output,
                as_attachment=True,
                filename="CustomCafe.cafebackup",
                content_type="application/octet-stream",
            )
        except BaseException:
            output.close()
            raise
    except PermissionDenied:
        return JsonResponse({"code": "forbidden"}, status=403)
    except (ValueError, InvalidTag):
        return JsonResponse({"code": "invalid_backup"}, status=400)
    except BlockingIOError:
        return JsonResponse({"code": "busy"}, status=409)
