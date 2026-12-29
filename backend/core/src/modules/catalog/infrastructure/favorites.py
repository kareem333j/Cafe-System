from uuid import UUID

from ..domain.edition import fingerprint, quote
from ..domain.menu import Conflict, Missing, identifier, version
from ..models import FavoriteEvent
from .menu import Menu
from .releases import published_snapshot


def recipes(
    menu: Menu, customer: UUID, command: tuple[UUID, dict[str, object]] | None
) -> dict[str, object]:
    # The scan context holds the branch lock for the transaction.
    release, snapshot = published_snapshot(menu)
    visible = {identifier(item["id"]): item for item in snapshot["items"]}
    events = FavoriteEvent.objects.filter(
        tenant_id=menu.tenant, branch_id=menu.branch, customer_id=customer
    )
    latest = (
        events.filter(product_id__in=visible.keys())
        .order_by("product_id", "-version")
        .distinct("product_id")
    )
    if not command:
        return dict(
            menuVersion=release.version,
            items=[
                dict(
                    id=e.product_id,
                    version=e.version,
                    selection=e.selection,
                    notify=e.notify,
                    state=visible[e.product_id]["details"]["state"],
                )
                for e in latest
            ],
        )
    key, data = command
    digest = fingerprint(data)
    replay = events.filter(request_id=key).first()
    if replay:
        if replay.digest != digest:
            raise Conflict
        return dict(version=replay.version)
    target = identifier(data["id"])
    if target not in visible:
        raise Missing
    previous = events.filter(product_id=target).order_by("-version").first()
    number = previous.version if previous else 0
    version(data["version"], number)
    notify = False
    selection: dict[str, object] | None
    if set(data) == {"id", "version", "menuVersion", "size", "extras"}:
        selection = dict(size=data["size"], extras=data["extras"])
        quote(
            snapshot,
            release.version,
            dict(id=str(target), version=data["menuVersion"], **selection),
        )
    elif set(data) not in ({"id", "version", "remove"}, {"id", "version", "notify"}):
        raise ValueError
    elif not previous or previous.selection is None:
        raise Conflict
    elif set(data) == {"id", "version", "remove"} and data["remove"] is True:
        selection = None
    elif set(data) == {"id", "version", "notify"} and isinstance(data["notify"], bool):
        notify = data["notify"]
        if notify and visible[target]["orderable"]:
            raise Conflict
        selection = previous.selection
    else:
        raise ValueError
    events.create(
        tenant_id=menu.tenant,
        branch_id=menu.branch,
        customer_id=customer,
        product_id=target,
        request_id=key,
        digest=digest,
        version=number + 1,
        selection=selection,
        notify=notify,
    )
    return dict(version=number + 1)
