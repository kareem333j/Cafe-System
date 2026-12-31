"""Reclaim old unreferenced uploads only after an explicit maintenance request."""

from datetime import timedelta
from uuid import UUID, uuid4

from django.db.models import Max
from django.utils import timezone

from ..models import CatalogEvent, MenuRelease, Photo, Product


def candidates(tenant: UUID, branch: UUID, days: int) -> tuple[int, list[UUID]]:
    if days < 30:
        raise ValueError
    query = dict(tenant_id=tenant, branch_id=branch)
    events = CatalogEvent.objects.filter(**query)
    revision = events.count()
    expired = (
        events.filter(action__in=("upload", "photo_ready", "photo_failed"))
        .values("target")
        .annotate(last=Max("created_at"))
        .filter(last__lt=timezone.now() - timedelta(days=days))
        .values("target")
    )
    ids = set(
        Photo.objects.filter(**query, pk__in=expired, status__in=("ready", "failed"))
        .exclude(original=b"")
        .values_list("pk", flat=True)
    )
    if not ids:
        return revision, []

    def protect(image: object) -> None:
        if isinstance(image, str) and ":" in image:
            ids.discard(UUID(image.split(":", 1)[0]))

    for image in (
        Product.objects.filter(**query)
        .values_list("details__image", flat=True)
        .iterator()
    ):
        protect(image)
    for edition in (
        MenuRelease.objects.filter(**query)
        .values_list("snapshot", flat=True)
        .iterator(chunk_size=1)
    ):
        for item in edition["items"]:
            protect(item["details"]["image"])
    return revision, sorted(ids)[:32]


def reclaim(
    tenant: UUID, branch: UUID, actor: int, revision: int, ids: list[UUID]
) -> int:
    # The caller owns the same branch lock as the catalog write paths.
    query = dict(tenant_id=tenant, branch_id=branch)
    if CatalogEvent.objects.filter(**query).count() != revision:
        raise ValueError("Catalog changed during review")
    rows = list(
        Photo.objects.select_for_update(skip_locked=True)
        .filter(**query, pk__in=ids, status__in=("ready", "failed"))
        .defer("original", "bundle", "manifest")
    )
    for row in rows:
        row.original = b""
        row.bundle = b""
        row.manifest = {}
        row.status = "failed"
        row.version += 1
    Photo.objects.bulk_update(
        rows, ["original", "bundle", "manifest", "status", "version"]
    )
    CatalogEvent.objects.bulk_create(
        [
            CatalogEvent(
                tenant_id=tenant,
                branch_id=branch,
                actor_id=actor,
                request_id=uuid4(),
                digest=row.digest,
                action="photo_expired",
                target=row.pk,
                version=row.version,
            )
            for row in rows
        ]
    )
    return len(rows)
