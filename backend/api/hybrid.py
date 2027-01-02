import json
import os
import zlib
from base64 import b64decode
from hashlib import sha256
from tempfile import TemporaryFile
from typing import BinaryIO, cast
from uuid import UUID

from cryptography.exceptions import InvalidTag
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DataError, IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from core.src.modules.identity.infrastructure.management import grants, live_grant
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.platform.models import (
    ActivationTrial,
    HybridPart,
    HybridTransfer,
    SubscriptionEvent,
)
from core.src.modules.reporting.infrastructure.replication import Event
from worker.hybrid import PART, fresh
from worker.initial_import import install


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def consent(request: HttpRequest, grant_id: UUID) -> JsonResponse:
    if (
        not request.user.is_authenticated
        or not lock_live_session(request.session.session_key)
        or request.session.get("admin_device") == "web_owner"
    ):
        raise PermissionDenied
    g = grants(request.user.pk, request.session.get("admin_device"), grant_id)[0]
    if not g.owner or g.branch_id:
        raise PermissionDenied
    jobs = HybridTransfer.objects.filter(
        tenant_id=g.tenant_id, receiver=False, grant=grant_id
    )
    if request.method == "POST":
        jobs = jobs.select_for_update()
    job = jobs.order_by("-seen").first()
    if not job or (job.phase == "offered" and not fresh(job)):
        return JsonResponse(
            {"phase": "none" if os.getenv("CAFE_HYBRID_TARGET") else "disabled"},
            status=200 if request.method == "GET" else 409,
        )
    if request.method == "POST":
        try:
            raw = request.read(513)
            if len(raw) > 512:
                raise ValueError
            data = json.loads(raw)
        except ValueError:
            return JsonResponse({}, status=400)
        if request.content_type != "application/json" or data != {
            "id": str(job.pk),
            "action": "sync",
        }:
            return JsonResponse({}, status=409)
        if job.phase == "offered":
            job.approved_by = request.user.pk
            job.approved_at = timezone.now()
            job.phase = "queued"
            job.save()
        elif job.phase == "conflict" and job.approved_at:
            job.phase = "uploading"
            job.save()
    return JsonResponse(
        dict(
            id=str(job.id),
            phase=job.phase,
            position=job.position,
            total=job.total,
            connected=fresh(job),
        )
    )


@transaction.atomic(durable=True)
def receive(config: Event, key: str, body: Event) -> Event:
    tenant, trial, grant = (UUID(config[k]) for k in ("tenant", "trial", "grant"))
    if body.get("version") != 1 or any(
        body[k] != config[k] for k in ("tenant", "trial", "grant")
    ):
        raise PermissionDenied
    license = ActivationTrial.objects.select_for_update(of=("self",)).get(
        pk=trial, tenant_id=tenant, activated__isnull=False, tenant__suspended=False
    )
    principal = live_grant(grant)
    if not principal or principal.tenant_id != tenant or not principal.owner:
        raise PermissionDenied
    changed = SubscriptionEvent.objects.filter(
        account_id=trial, action="hybrid"
    ).exists()
    allowed = license.mode == "hybrid" and changed
    if body["action"] == "probe":
        return dict(trial=str(trial), mode="hybrid" if allowed else "offline")
    if not allowed:
        raise PermissionDenied
    total = body["total"]
    number = body["number"]
    if (
        type(total) is not int
        or type(number) is not int
        or not 0 <= number <= total
        or not 1 <= total <= int(config.get("maxParts", 32768))
    ):
        raise ValueError
    job, _ = HybridTransfer.objects.select_for_update().get_or_create(
        tenant_id=tenant,
        trial=trial,
        receiver=True,
        defaults=dict(
            id=UUID(body["id"]),
            grant=grant,
            seen=timezone.now(),
            total=total,
            phase="uploading",
        ),
    )
    if str(job.pk) != body["id"] or job.grant != grant or job.total != total:
        raise PermissionDenied
    result = dict(id=str(job.pk), trial=str(trial))
    if job.finished:
        return dict(result, done=True, position=job.position)
    if number != job.position:
        return dict(result, position=job.position)
    if body["action"] == "part" and number < total:
        block = b64decode(body["content"], validate=True)
        if not 0 < len(block) <= PART or (number + 1 < total and len(block) != PART):
            raise ValueError
        HybridPart.objects.create(transfer=job, number=number, content=block)
        job.position += 1
    elif body["action"] == "finish" and number == total:
        with TemporaryFile() as src:
            for piece in (
                HybridPart.objects.filter(transfer=job)
                .order_by("number")
                .iterator(chunk_size=2)
            ):
                src.write(bytes(piece.content))
            src.seek(0)
            try:
                install(tenant, grant, cast(BinaryIO, src), key)
            except (
                TypeError,
                KeyError,
                ValueError,
                OverflowError,
                PermissionDenied,
            ) as exc:
                raise FileExistsError from exc
        job.phase = "done"
        job.finished = timezone.now()
        HybridPart.objects.filter(transfer=job).delete()
    else:
        raise ValueError
    job.seen = timezone.now()
    job.save()
    return dict(result, position=job.position, done=bool(job.finished))


@csrf_exempt
@never_cache
@require_POST
@sensitive_variables()
def initial_sync(request: HttpRequest) -> JsonResponse:
    denied = JsonResponse({}, status=403)
    auth = request.headers.get("Authorization", "")
    if (
        not request.is_secure()
        or request.COOKIES
        or request.headers.get("Origin")
        or request.content_type != "application/json"
        or not auth.startswith("Bearer ")
        or not 50 <= len(auth) <= 180
    ):
        return denied
    key = auth[7:]
    try:
        config = json.loads(os.getenv("CAFE_HYBRID_PEERS", "{}")).get(
            sha256(key.encode()).hexdigest()
        )
        if not config:
            return denied
        raw = request.read(750001)
        if len(raw) > 750000:
            return denied
        body = json.loads(raw)
        if not isinstance(body, dict):
            return denied
        try:
            return JsonResponse(receive(config, key, body))
        except (
            IntegrityError,
            FileExistsError,
            DataError,
            ValidationError,
            InvalidTag,
            zlib.error,
        ):
            return JsonResponse(
                dict(id=body["id"], trial=config["trial"], conflict=True)
            )
    except (
        PermissionDenied,
        ValueError,
        ActivationTrial.DoesNotExist,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        OverflowError,
    ):
        return denied
