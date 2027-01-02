"""Durable, resumable initial transfer. Never leave a DB transaction open over HTTPS."""

from base64 import b64encode
from collections.abc import Callable
from datetime import timedelta
from tempfile import TemporaryFile
from typing import BinaryIO, cast
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from core.src.modules.platform.models import HybridPart, HybridTransfer
from core.src.modules.reporting.infrastructure.replication import Event

from .archive import write_archive
from .initial_import import export
from .snapshot import begin, owner

PART = 512 * 1024
PATH = "/api/v1/platform/initial-sync/"


def prepare(job: HybridTransfer, key: str) -> None:
    with transaction.atomic(durable=True), TemporaryFile() as file:
        if begin(job.grant) != job.tenant_id:
            raise PermissionDenied
        locked = HybridTransfer.objects.select_for_update().get(
            pk=job.pk, receiver=False
        )
        if locked.phase != "queued" or not locked.approved_at:
            return
        write_archive(
            cast(BinaryIO, file),
            job.tenant_id,
            export(job.tenant_id, job.grant),
            master=key,
        )
        file.seek(0)
        while block := file.read(PART):
            HybridPart.objects.create(
                transfer=locked, number=locked.total, content=block
            )
            locked.total += 1
        locked.phase = "uploading"
        locked.save()


def advance(
    tenant: UUID, trial: UUID, grant: UUID, key: str, send: Callable[[Event], Event]
) -> str:
    if owner(grant) != tenant:
        raise PermissionDenied
    base = dict(tenant=str(tenant), trial=str(trial), grant=str(grant), version=1)
    local = HybridTransfer.objects.filter(tenant_id=tenant, trial=trial, receiver=False)
    job = local.first()
    if job and job.finished:
        return "done"
    if job and job.grant != grant:
        raise PermissionDenied
    if not job or job.phase == "offered":
        response = send(dict(base, action="probe"))
        if response.get("trial") != str(trial) or response.get("mode") != "hybrid":
            return "offline"
        job, _ = local.get_or_create(
            tenant_id=tenant,
            trial=trial,
            receiver=False,
            defaults=dict(grant=grant, seen=timezone.now()),
        )
        local.update(seen=timezone.now())
        return "offered"
    if not job.approved_at:
        raise PermissionDenied
    if job.phase == "queued":
        prepare(job, key)
        return "uploading"
    if job.phase == "conflict":
        return "conflict"
    body = dict(base, id=str(job.pk), total=job.total, number=job.position)
    if job.position < job.total:
        piece = HybridPart.objects.get(transfer=job, number=job.position)
        body.update(action="part", content=b64encode(bytes(piece.content)).decode())
    else:
        body.update(action="finish")
    reply = send(body)
    if reply.get("id") != str(job.pk) or reply.get("trial") != str(trial):
        raise ValueError
    with transaction.atomic(durable=True):
        current = local.select_for_update().get(pk=job.pk)
        if current.finished or current.position != job.position:
            return current.phase
        if owner(grant) != tenant:
            raise PermissionDenied
        current.seen = timezone.now()
        if reply.get("done") is True and job.position == job.total:
            current.phase = "done"
            current.finished = current.seen
            HybridPart.objects.filter(transfer=current).delete()
        elif reply.get("conflict") is True:
            current.phase = "conflict"
        elif type(reply.get("position")) is int and 0 <= reply["position"] <= min(
            job.total, job.position + 1
        ):
            current.position = reply["position"]
        else:
            raise ValueError
        current.save()
        return current.phase


def fresh(job: HybridTransfer) -> bool:
    return job.seen >= timezone.now() - timedelta(seconds=60)
