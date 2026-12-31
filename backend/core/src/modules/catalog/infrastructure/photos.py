from hashlib import sha256
from io import BytesIO
from uuid import UUID
from zipfile import ZipFile

from ..domain.menu import Conflict, Missing, identifier
from ..models import CatalogEvent, Photo

LIMIT = 8 * 1024 * 1024


def upload(
    tenant: UUID, branch: UUID, grant: UUID, actor: int, key: UUID, raw: bytes
) -> Photo:
    if not 1 <= len(raw) <= LIMIT or not (
        raw.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"))
        or (raw.startswith(b"RIFF") and raw[8:12] == b"WEBP")
    ):
        raise ValueError
    digest = sha256(raw).hexdigest()
    prior = CatalogEvent.objects.filter(
        tenant_id=tenant, branch_id=branch, actor_id=actor, request_id=key
    ).first()
    if prior:
        if prior.action != "upload" or prior.digest != digest:
            raise Conflict
        return Photo.objects.defer("original", "bundle").get(pk=prior.target)
    photo, new = Photo.objects.select_for_update().get_or_create(
        tenant_id=tenant,
        branch_id=branch,
        digest=digest,
        defaults=dict(grant_id=grant, original=raw),
    )
    if not new and (
        photo.status == "failed"
        or (photo.status != "ready" and photo.grant_id != grant)
    ):
        photo.version += 1
        photo.status = "queued"
        photo.lease = None
        photo.grant_id = grant
        photo.original = raw
        photo.save(update_fields=["grant_id", "version", "status", "lease", "original"])
    CatalogEvent.objects.create(
        tenant_id=tenant,
        branch_id=branch,
        actor_id=actor,
        request_id=key,
        action="upload",
        target=photo.pk,
        version=photo.version,
        digest=digest,
    )
    return photo


def rendition(photo: Photo, file: str) -> bytes:
    if photo.status != "ready" or file not in photo.manifest["files"]:
        raise Missing
    with ZipFile(BytesIO(bytes(photo.bundle))) as archive:
        return archive.read(file)


def checked(
    tenant: UUID, branch: UUID, image: object, copy: bool = False
) -> Photo | None:
    if not isinstance(image, str) or ":" not in image:
        return None
    key, mode = image.split(":", 1)
    rows = Photo.objects.filter(
        tenant_id=tenant, branch_id=branch, pk=identifier(key), status="ready"
    ).defer("original")
    if not copy:
        rows = rows.defer("bundle")
    photo = rows.first()
    if not photo or mode + "-96.webp" not in photo.manifest["files"]:
        raise Missing
    return photo


def duplicate(photo: Photo, tenant: UUID, branch: UUID, mode: str) -> str:
    if photo.tenant_id != tenant or photo.branch_id == branch:
        raise Missing
    digest = "copy:" + str(photo.id)
    target, _ = Photo.objects.get_or_create(
        tenant_id=tenant,
        branch_id=branch,
        digest=digest,
        defaults=dict(
            grant_id=photo.grant_id,
            status="ready",
            original=b"",
            manifest=photo.manifest,
            bundle=photo.bundle,
        ),
    )
    return f"{target.pk}:{mode}"


def check_release(tenant: UUID, branch: UUID, images: set[str]) -> None:
    references = [image.split(":", 1) for image in images if ":" in image]
    if not references:
        return
    manifests = {
        str(key): manifest
        for key, manifest in Photo.objects.filter(
            tenant_id=tenant,
            branch_id=branch,
            status="ready",
            pk__in=[identifier(key) for key, _ in references],
        ).values_list("id", "manifest")
    }
    for key, mode in references:
        if key not in manifests or mode + "-96.webp" not in manifests[key]["files"]:
            raise Missing
