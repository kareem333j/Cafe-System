import json
from hashlib import sha256
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection

from ..domain.routing import address, parse_link
from ..models import Branch, MenuLink, MenuSite, SetupEvent, Tenant
from .setup import Conflict


def configure(
    tenant: UUID,
    branch: UUID,
    grant: UUID,
    actor: int,
    key: UUID | None = None,
    data: dict[str, object] | None = None,
) -> dict[str, object]:
    if key is not None:
        Tenant.objects.select_for_update().get(pk=tenant)
    if not Branch.objects.filter(tenant_id=tenant, pk=branch).exists():
        raise PermissionDenied
    site = MenuSite.objects.filter(tenant_id=tenant).first()
    link = MenuLink.objects.filter(site_id=tenant, branch_id=branch).first()
    if key is None:
        return dict(
            site=site.slug if site else "",
            branch=link.slug if link else "",
            enabled=bool(link and link.enabled),
            version=link.version if link else 0,
        )
    name, slug, enabled, version = parse_link(data or {})
    digest = sha256(
        json.dumps(["public-menu", str(branch), name, slug, enabled, version]).encode()
    ).hexdigest()
    prior = SetupEvent.objects.filter(
        tenant_id=tenant, grant_id=grant, actor_id=actor, key=key
    ).first()
    if prior:
        if prior.action != "public-menu" or prior.digest != digest:
            raise Conflict
        return dict(version=prior.version)
    if (
        (site and name != site.slug)
        or (link and slug != link.slug)
        or version != (link.version if link else 0)
    ):
        raise Conflict
    try:
        if not site:
            MenuSite.objects.create(tenant_id=tenant, slug=name)
        if link:
            link.enabled = enabled
            link.version += 1
            link.save(update_fields=["enabled", "version"])
        else:
            MenuLink.objects.create(
                site_id=tenant, branch_id=branch, slug=slug, enabled=enabled, version=1
            )
    except IntegrityError as exc:
        if getattr(exc.__cause__, "sqlstate", None) != "23505":
            raise
        raise Conflict from exc
    SetupEvent.objects.create(
        tenant_id=tenant,
        branch_id=branch,
        grant_id=grant,
        actor_id=actor,
        key=key,
        digest=digest,
        action="public-menu",
        version=version + 1,
    )
    return dict(version=version + 1)


def public_scope(site: str) -> None:
    if not connection.in_atomic_block or address(site) != site:
        raise ValueError
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('cafe.public_site',%s,true)", [site])


def directory(site: str) -> dict[str, object]:
    public_scope(site)
    rows = list(
        MenuLink.objects.filter(
            site__slug=site, site__tenant__suspended=False, enabled=True
        )
        .order_by("slug")
        .values_list("site__tenant__name", "slug", "branch__name")
    )
    if not rows:
        raise ValueError
    return dict(
        name=rows[0][0], branches=[dict(slug=slug, name=name) for _, slug, name in rows]
    )


def resolve_branch(site: str, branch: str) -> tuple[UUID, UUID]:
    public_scope(site)
    row = (
        MenuLink.objects.filter(
            site__slug=site, site__tenant__suspended=False, slug=branch, enabled=True
        )
        .values_list("site_id", "branch_id")
        .first()
    )
    if row is None:
        raise ValueError
    return row
