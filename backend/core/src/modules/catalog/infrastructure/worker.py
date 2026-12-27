from collections.abc import Callable
from datetime import timedelta
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from PIL import Image

from ..models import CatalogEvent, Photo
from .render import render


def event(photo: Photo, actor: int) -> None:
    CatalogEvent.objects.create(
        tenant_id=photo.tenant_id,
        branch_id=photo.branch_id,
        actor_id=actor,
        request_id=uuid4(),
        digest=photo.digest,
        target=photo.pk,
        version=photo.version,
        action="photo_" + photo.status,
    )


def process(
    key: UUID, branch: UUID, authorize: Callable[[UUID, UUID], tuple[UUID, int] | None]
) -> bool:
    with transaction.atomic():
        access = authorize(key, branch)
        if not access:
            return False
        tenant, actor = access
        row = (
            Photo.objects.select_for_update(skip_locked=True)
            .filter(tenant_id=tenant, branch_id=branch, grant_id=key)
            .filter(Q(status="queued") | Q(status="working", lease__lt=timezone.now()))
            .first()
        )
        if not row:
            return False
        row.status = "working"
        row.lease = timezone.now() + timedelta(minutes=5)
        row.version += 1
        row.save(update_fields=["status", "lease", "version"])
        event(row, actor)
    try:
        manifest, bundle = render(bytes(row.original))
        status = "ready"
    except (
        ValueError,
        OverflowError,
        SyntaxError,
        OSError,
        Image.DecompressionBombError,
    ):
        manifest, bundle, status = {}, b"", "failed"
    with transaction.atomic():
        access = authorize(key, branch)
        if not access:
            return False
        tenant, actor = access
        if tenant != row.tenant_id:
            return False
        current = (
            Photo.objects.select_for_update()
            .filter(pk=row.pk, version=row.version, status="working", grant_id=key)
            .first()
        )
        if not current:
            return False
        current.status = status
        current.version += 1
        current.lease = None
        current.bundle = bundle
        current.manifest = manifest
        current.save(update_fields=["status", "version", "lease", "bundle", "manifest"])
        event(current, actor)
    return True
