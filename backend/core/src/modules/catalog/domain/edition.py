import json
from collections.abc import Callable
from hashlib import sha256
from typing import TypedDict

from .menu import Missing, current_details, estimate, identifier, version


class Entry(TypedDict):
    id: str
    category: str
    version: int
    details: dict[str, object]
    orderable: bool


class Section(TypedDict):
    id: str
    name: str
    version: int


class Edition(TypedDict):
    branch: str
    items: list[Entry]
    categories: list[Section]


def fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def effective(
    snapshot: Edition, states: dict[str, str], customer: bool = False
) -> Edition:
    items: list[Entry] = []
    for item in snapshot["items"]:
        state = states.get(item["id"], "hidden")
        if customer and state == "hidden":
            continue
        items.append(
            {
                **item,
                "details": {**current_details(item["details"]), "state": state},
                "orderable": state == "available",
            }
        )
    used = {i["category"] for i in items}
    return {
        "branch": snapshot["branch"],
        "items": items,
        "categories": [
            c for c in snapshot["categories"] if not customer or c["id"] in used
        ],
    }


def content(snapshot: Edition) -> str:
    return fingerprint(
        {
            "categories": {c["id"]: c["name"] for c in snapshot["categories"]},
            "items": {
                i["id"]: [i["category"], i["details"]] for i in snapshot["items"]
            },
        }
    )


def quote(snapshot: Edition, number: int, data: dict[str, object]) -> dict[str, object]:
    if set(data) != {"version", "id", "size", "extras"}:
        raise ValueError
    version(data["version"], number)
    target = str(identifier(data["id"]))
    for item in snapshot["items"]:
        if item["id"] == target:
            return dict(
                price=estimate(item["details"], data["size"], data["extras"]),
                currency="EGP",
                version=number,
            )
    raise Missing


def unit_prices(
    snapshot: Edition, number: int, requested: object
) -> Callable[[object, object, object], int]:
    version(requested, number)
    products = {item["id"]: item["details"] for item in snapshot["items"]}

    def price(product: object, size: object, extras: object) -> int:
        details = products.get(str(identifier(product)))
        if details is None:
            raise Missing
        return estimate(details, size, extras)

    return price
