from uuid import UUID

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest
from django.utils import timezone

from core.src.modules.catalog.domain.edition import Edition, fingerprint, unit_prices
from core.src.modules.catalog.domain.menu import Conflict as MenuConflict
from core.src.modules.catalog.domain.menu import options, selected_milk
from core.src.modules.catalog.infrastructure.menu import Menu
from core.src.modules.catalog.infrastructure.releases import published_snapshot
from core.src.modules.floor.domain.plan import identifier
from core.src.modules.floor.infrastructure.layout import Floor
from core.src.modules.orders.infrastructure.records import Records
from core.src.modules.pricing.domain.cart import calculate
from core.src.modules.pricing.domain.charges import charges
from core.src.modules.tenancy.infrastructure.branches import enabled_policy, serving

from .floor import context


def proof(
    customer: str, nonce: str, payload: dict[str, object], policy: dict[str, object]
) -> str:
    return fingerprint([customer, nonce, payload, policy])


def confirm(
    request: HttpRequest,
    records: Records,
    customer: UUID,
    key: UUID,
    nonce: UUID,
    digest: str,
    payload: dict[str, object],
) -> dict[str, object]:
    if set(payload) != {"cart", "quote", "notes"}:
        raise ValueError
    cart, token, notes = payload["cart"], payload["quote"], payload["notes"]
    if (
        not isinstance(cart, dict)
        or not isinstance(token, str)
        or not isinstance(notes, list)
    ):
        raise ValueError
    policy = enabled_policy(records.tenant, records.branch)
    if not policy:
        return {"state": "disabled"}
    if signing.loads(token, salt="customer.cart", max_age=300) != proof(
        str(customer), str(nonce), cart, policy
    ):
        raise MenuConflict
    selected = context(request, {})
    seat = selected["table"]
    if not isinstance(seat, dict):
        raise PermissionDenied
    if not serving(records.tenant, records.branch, timezone.now()):
        return {"state": "closed"}
    release, snapshot = published_snapshot(Menu(records.tenant, records.branch))
    lines, bill, total = price_lines(snapshot, release.version, cart, notes, policy)
    visit = Floor(records.tenant, records.branch).open_visit(
        identifier(str(seat["id"]))
    )
    saved = records.submit(
        customer,
        key,
        nonce,
        digest,
        visit.pk,
        seat["number"],
        release.pk,
        release.version,
        lines,
        total,
        dict(bill=bill, policy=policy),
    )
    return records.receipt(saved)


def price_lines(
    snapshot: Edition,
    version: int,
    cart: dict[str, object],
    notes: list[object],
    policy: dict[str, object],
) -> tuple[list[dict[str, object]], dict[str, int], int]:
    price = unit_prices(snapshot, version, cart["version"])
    result = calculate(price, version, cart)
    rows = cart["lines"]
    bill = charges(result["total"], policy)
    total = bill["total"]
    if not isinstance(rows, list) or len(notes) != len(rows) or type(total) is not int:
        raise ValueError
    products = {item["id"]: item["details"] for item in snapshot["items"]}
    lines = []
    for row, note in zip(rows, notes, strict=True):
        details = products[str(identifier(row["id"]))]
        if (
            not isinstance(note, str)
            or len(note) > 250
            or not note.isprintable()
            or (note and not details["notes"])
        ):
            raise ValueError
        milk = selected_milk(options(details["extras"], True), row["extras"])
        lines.append(
            dict(
                **row,
                note=note,
                details={**details, "allergens": milk["allergens"]}
                if milk
                else details,
                **({"milk": milk["name"]} if milk else {}),
                unit=price(row["id"], row["size"], row["extras"]),
            )
        )
    return lines, bill, total
