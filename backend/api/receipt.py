from __future__ import annotations

import json
from hashlib import sha256
from io import BytesIO
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Func, IntegerField
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from PIL import Image, ImageOps, UnidentifiedImageError

from core.src.modules.floor.domain.plan import identifier
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.identity.models import BranchAccess
from core.src.modules.tenancy.domain.receipt import merge_receipt, validate_receipt
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.infrastructure.setup import scope as bind_setup_scope
from core.src.modules.tenancy.models import Branch, SetupEvent

from .catalog import authorize

LOGO_UPLOAD_LIMIT = 2 * 1024 * 1024
MAX_SIDE = 4096


def _process_logo(raw: bytes) -> bytes:
    if not 1 <= len(raw) <= LOGO_UPLOAD_LIMIT:
        raise ValueError
    if not (
        raw.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
        or (raw.startswith(b"RIFF") and raw[8:12] == b"WEBP")
    ):
        raise ValueError
    try:
        with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as source:
            if getattr(source, "n_frames", 1) != 1:
                raise ValueError
            w, h = source.size
            if not (16 <= w <= MAX_SIDE and 16 <= h <= MAX_SIDE):
                raise ValueError
            oriented = ImageOps.exif_transpose(source)
            converted = oriented.convert("RGBA")
            converted.thumbnail((320, 140), Image.Resampling.LANCZOS)
            out = BytesIO()
            converted.save(out, format="WEBP", quality=86, method=6)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError from exc


def _logo_response(data: bytes) -> HttpResponse:
    if not data:
        return JsonResponse({"code": "missing"}, status=404)
    response = HttpResponse(data, content_type="image/webp")
    response["X-Content-Type-Options"] = "nosniff"
    return response


@never_cache
@require_http_methods(["GET", "POST"])
def management_receipt(
    request: HttpRequest, grant_id: UUID, branch_id: UUID
) -> JsonResponse:
    try:
        with transaction.atomic():
            actor, grant, _ = authorize(request, grant_id, branch_id)
            tenant = grant.tenant_id
            bind_setup_scope(tenant, grant.pk, grant.branch_id)
            lock_catalog_branches(tenant, {branch_id})
            branch = (
                Branch.objects.select_related("tenant")
                .defer("receipt_logo")
                .annotate(
                    logo_bytes=Func(
                        F("receipt_logo"),
                        function="octet_length",
                        output_field=IntegerField(),
                    )
                )
                .get(tenant_id=tenant, pk=branch_id)
            )
            if request.method == "GET":
                return JsonResponse(
                    {
                        "branchId": str(branch.pk),
                        "branchName": branch.name,
                        "tenantName": branch.tenant.name,
                        "version": branch.receipt_version,
                        "hasLogo": bool(branch.logo_bytes),
                        "template": merge_receipt(
                            branch.receipt_template, branch.address
                        ),
                    }
                )
            if request.content_type != "application/json" or len(request.body) > 32768:
                raise ValueError
            data = json.loads(request.body)
            if not isinstance(data, dict) or set(data) != {"version", "template"}:
                raise ValueError
            key = identifier(request.headers.get("Idempotency-Key"))
            digest = sha256(
                json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            prior = SetupEvent.objects.filter(
                tenant_id=tenant, grant_id=grant.pk, actor_id=actor, key=key
            ).first()
            if prior:
                if (
                    prior.branch_id != branch_id
                    or prior.digest != digest
                    or prior.action != "receipt.updated"
                ):
                    return JsonResponse({"code": "conflict"}, status=409)
                return JsonResponse({"version": prior.version})
            if (
                type(data["version"]) is not int
                or data["version"] != branch.receipt_version
            ):
                return JsonResponse({"code": "conflict"}, status=409)
            validated = validate_receipt(data["template"])
            branch.receipt_template = validated
            branch.receipt_version += 1
            branch.save(update_fields=["receipt_template", "receipt_version"])
            SetupEvent.objects.create(
                tenant_id=tenant,
                branch_id=branch.pk,
                actor_id=actor,
                grant_id=grant.pk,
                key=key,
                digest=digest,
                action="receipt.updated",
                version=branch.receipt_version,
            )
            return JsonResponse(
                {"version": branch.receipt_version, "template": validated}
            )
    except PermissionDenied:
        return JsonResponse({"code": "forbidden"}, status=403)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"code": "invalid"}, status=400)


@never_cache
@require_http_methods(["GET", "POST", "DELETE"])
def management_receipt_logo(
    request: HttpRequest, grant_id: UUID, branch_id: UUID
) -> HttpResponse:
    try:
        with transaction.atomic():
            actor, grant, _ = authorize(request, grant_id, branch_id)
            tenant = grant.tenant_id
            bind_setup_scope(tenant, grant.pk, grant.branch_id)
            lock_catalog_branches(tenant, {branch_id})
            branch = Branch.objects.get(tenant_id=tenant, pk=branch_id)
            if request.method == "GET":
                return _logo_response(bytes(branch.receipt_logo))
            key = identifier(request.headers.get("Idempotency-Key"))
            if request.method == "DELETE":
                digest = sha256(b"receipt.logo.deleted").hexdigest()
                prior = SetupEvent.objects.filter(
                    tenant_id=tenant, grant_id=grant.pk, actor_id=actor, key=key
                ).first()
                if prior:
                    if (
                        prior.branch_id != branch_id
                        or prior.digest != digest
                        or prior.action != "receipt.logo.deleted"
                    ):
                        return JsonResponse({"code": "conflict"}, status=409)
                    return JsonResponse({"hasLogo": False, "version": prior.version})
                branch.receipt_logo = b""
                branch.receipt_version += 1
                branch.save(update_fields=["receipt_logo", "receipt_version"])
                SetupEvent.objects.create(
                    tenant_id=tenant,
                    branch_id=branch.pk,
                    actor_id=actor,
                    grant_id=grant.pk,
                    key=key,
                    digest=digest,
                    action="receipt.logo.deleted",
                    version=branch.receipt_version,
                )
                return JsonResponse(
                    {"hasLogo": False, "version": branch.receipt_version}
                )
            uploaded = request.FILES.get("file")
            if (
                not uploaded
                or uploaded.size is None
                or uploaded.size > LOGO_UPLOAD_LIMIT
            ):
                raise ValueError
            raw = uploaded.read(LOGO_UPLOAD_LIMIT + 1)
            processed = _process_logo(raw)
            digest = sha256(processed).hexdigest()
            prior = SetupEvent.objects.filter(
                tenant_id=tenant, grant_id=grant.pk, actor_id=actor, key=key
            ).first()
            if prior:
                if (
                    prior.branch_id != branch_id
                    or prior.digest != digest
                    or prior.action != "receipt.logo.updated"
                ):
                    return JsonResponse({"code": "conflict"}, status=409)
                return JsonResponse({"hasLogo": True, "version": prior.version})
            branch.receipt_logo = processed
            branch.receipt_version += 1
            branch.save(update_fields=["receipt_logo", "receipt_version"])
            SetupEvent.objects.create(
                tenant_id=tenant,
                branch_id=branch.pk,
                actor_id=actor,
                grant_id=grant.pk,
                key=key,
                digest=digest,
                action="receipt.logo.updated",
                version=branch.receipt_version,
            )
            return JsonResponse({"hasLogo": True, "version": branch.receipt_version})
    except PermissionDenied:
        return JsonResponse({"code": "forbidden"}, status=403)
    except (ValueError, KeyError):
        return JsonResponse({"code": "invalid"}, status=400)


@never_cache
@require_http_methods(["GET"])
def staff_receipt_logo(request: HttpRequest, branch: UUID) -> HttpResponse:
    try:
        with transaction.atomic():
            if (
                not request.user.is_authenticated
                or str(branch) != request.session.get("branch_id")
                or not lock_live_session(request.session.session_key)
            ):
                raise PermissionDenied
            tenant = identifier(request.session["tenant_id"])
            bind_branch(tenant, branch)
            allowed = BranchAccess.objects.filter(
                tenant_id=tenant,
                branch_id=branch,
                user_id=request.user.pk,
                user__is_active=True,
                user__is_staff=False,
                user__is_superuser=False,
                active=True,
                archived=False,
                can_read=True,
                can_receive_orders=True,
            ).exists()
            if not allowed:
                raise PermissionDenied
            place = (
                Branch.objects.only("receipt_logo")
                .filter(tenant_id=tenant, pk=branch)
                .first()
            )
            if not place:
                return JsonResponse({"code": "missing"}, status=404)
            return _logo_response(bytes(place.receipt_logo))
    except PermissionDenied:
        return JsonResponse({"code": "forbidden"}, status=403)
