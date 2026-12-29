import json
from typing import cast
from uuid import UUID

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Exists, F, Func, JSONField, Value
from django.db.models.functions import JSONObject

from ..domain.edition import Edition, content, effective, fingerprint, quote
from ..domain.menu import Conflict, Missing, product, version
from ..models import CatalogEvent, MenuRelease, Product
from .menu import Menu
from .photos import check_release


def states(menu: Menu) -> dict[str, str]:
    return {
        str(key): state
        for key, state in Product.objects.filter(
            tenant_id=menu.tenant, branch_id=menu.branch
        ).values_list("id", "details__state")
    }


def published_snapshot(menu: Menu) -> tuple[MenuRelease, Edition]:
    latest = (
        MenuRelease.objects.filter(tenant_id=menu.tenant, branch_id=menu.branch)
        .order_by("-version")
        .first()
    )
    if not latest:
        raise Missing
    return latest, effective(latest.snapshot, states(menu), True)


def active(menu: Menu, data: dict[str, object] | None) -> dict[str, object]:
    latest, snapshot = published_snapshot(menu)
    if data is not None:
        return quote(snapshot, latest.version, data)
    return dict(menu=snapshot, version=latest.version, id=latest.pk)


def review(
    menu: Menu,
    source: UUID | None,
    uid: int = 0,
    key: UUID | None = None,
    data: dict[str, object] | None = None,
) -> dict[str, object]:
    scope = dict(tenant_id=menu.tenant, branch_id=menu.branch)
    history = MenuRelease.objects.filter(**scope).order_by("-version")
    if data is not None:
        if (
            not key
            or not uid
            or set(data) != {"kind", "source", "version", "revision"}
            or data["kind"] != ("restore" if source else "publish")
        ):
            raise ValueError
        digest = fingerprint(data)
        prior = CatalogEvent.objects.filter(
            **scope, actor_id=uid, request_id=key
        ).first()
        if prior:
            if prior.digest != digest or prior.action != data["kind"]:
                raise Conflict
            return dict(id=prior.target, version=prior.version)
    latest = history.first()
    number = latest.version if latest else 0
    availability = states(menu)
    current = effective(latest.snapshot, availability) if latest else None
    previous = None
    if source:
        previous = history.filter(pk=source).first()
        if not previous:
            raise Missing
        candidate = effective(previous.snapshot, availability)
    else:
        candidate = cast(
            Edition, json.loads(json.dumps(menu.snapshot(False), cls=DjangoJSONEncoder))
        )
    revision = fingerprint(candidate)
    changed = current is None or content(current) != content(candidate)
    if data is None:
        return dict(
            current=current,
            candidate=candidate,
            revision=revision,
            version=number,
            changed=changed,
            history=list(
                history.values("id", "version", "created_at", "restored_from")
            ),
        )
    if not key:
        raise ValueError
    version(data["version"], number)
    if not changed or not candidate["items"] or data["revision"] != revision:
        raise Conflict
    images = {str(product(item["details"])["image"]) for item in candidate["items"]}
    check_release(menu.tenant, menu.branch, images)
    release = MenuRelease.objects.create(
        **scope,
        version=number + 1,
        snapshot=candidate,
        restored_from=previous.version if previous else None,
    )
    CatalogEvent.objects.create(
        **scope,
        actor_id=uid,
        request_id=key,
        digest=digest,
        target=release.pk,
        version=release.version,
        action="restore" if source else "publish",
    )
    return dict(id=release.pk, version=release.version)


def menu_image(menu: Menu, item_id: UUID, edition_id: UUID | None = None) -> str:
    """Read only the requested image reference from the current release."""
    scope = dict(tenant_id=menu.tenant, branch_id=menu.branch)
    visible = Product.objects.filter(**scope, pk=item_id).exclude(
        details__state="hidden"
    )
    image = Func(
        F("snapshot"),
        Value("$.items[*] ? (@.id == $target).details.image"),
        JSONObject(target=Value(str(item_id))),
        function="jsonb_path_query_first",
        output_field=JSONField(),
    )
    latest = (
        MenuRelease.objects.filter(Exists(visible), **scope)
        .order_by("-version")
        .annotate(image_ref=image)
        .values_list("pk", "image_ref")
        .first()
    )
    if (
        not latest
        or (edition_id is not None and latest[0] != edition_id)
        or not isinstance(latest[1], str)
    ):
        raise Missing
    return latest[1]


def public_photo(
    menu: Menu, edition_id: UUID, item_id: UUID, width: int, fmt: str
) -> bytes:
    from .photos import checked, rendition

    if fmt not in ("webp", "jpeg") or width not in (96, 160, 320, 480, 720):
        raise Missing
    ref = menu_image(menu, item_id, edition_id)
    photo = checked(menu.tenant, menu.branch, ref, True)
    if not photo:
        raise Missing
    return rendition(photo, ref.split(":")[1] + f"-{width}.{fmt}")
