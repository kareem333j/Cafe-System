from typing import TypedDict
from uuid import UUID

STATES = ("available", "hidden", "unavailable", "sold_out")
FIELDS = {
    "name",
    "description",
    "station",
    "image",
    "state",
    "price",
    "sizes",
    "extras",
    "notes",
}


class Conflict(Exception):
    pass


class Missing(Exception):
    pass


def text(value: object, limit: int = 100, optional: bool = False) -> str:
    if (
        not isinstance(value, str)
        or len(value) > limit
        or not value.isprintable()
        or (not optional and not value.strip())
    ):
        raise ValueError
    return value.strip()


def identifier(value: object) -> UUID:
    return UUID(text(value, 36))


def money(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 999999999:
        raise ValueError
    return value


def version(value: object, actual: int) -> None:
    if type(value) is not int:
        raise ValueError
    if value != actual:
        raise Conflict


def current_details(data: dict[str, object]) -> dict[str, object]:
    """Strip retired fields on read without rewriting historical releases."""
    result = data.copy()
    result.pop("allergens", None)
    extras = result.get("extras")
    if isinstance(extras, list):
        result["extras"] = [
            {k: v for k, v in o.items() if k != "allergens"}
            if isinstance(o, dict)
            else o
            for o in extras
        ]
    return result


def options(value: object, extra: bool) -> list[dict[str, object]]:
    if not isinstance(value, list) or len(value) > 60:
        raise ValueError
    names = set()
    result = []
    for row in value:
        required = (
            {"name", "price", "limit", "available"} if extra else {"name", "price"}
        )
        if extra and isinstance(row, dict) and "group" in row:
            required.add("group")
            if row.get("limit") != 1:
                raise ValueError
            if row["group"] != "milk" and (
                row["group"] != "sugar" or row.get("price") != 0
            ):
                raise ValueError
        if not isinstance(row, dict) or set(row) != required:
            raise ValueError
        name = text(row["name"], 70)
        if name.casefold() in names:
            raise ValueError
        names.add(name.casefold())
        if extra and (
            type(row["limit"]) is not int
            or not 1 <= row["limit"] <= 99
            or not isinstance(row["available"], bool)
        ):
            raise ValueError
        result.append({**row, "name": name, "price": money(row["price"])})
    sugar = [row for row in result if row.get("group") == "sugar"]
    if sugar and not any(row["available"] for row in sugar):
        raise ValueError
    return result


def product(data: object) -> dict[str, object]:
    if isinstance(data, dict):
        data = current_details(data)
    if not isinstance(data, dict) or set(data) - {"groups", "conflicts"} != FIELDS:
        raise ValueError
    if (
        data["state"] not in STATES
        or data["station"] not in ("bar", "kitchen")
        or not isinstance(data["notes"], bool)
    ):
        raise ValueError
    if data["image"] not in ("", "latte", "cappuccino", "cheesecake", "croissant"):
        key, mode = text(data["image"]).split(":")
        if str(identifier(key)) != key or mode not in ("full", "cut"):
            raise ValueError
    extras = options(data["extras"], True)
    groups = extra_groups(data.get("groups", []), extras)
    if "groups" in data:
        data = {**data, "groups": groups}
    if "conflicts" in data:
        check_conflicts(data["conflicts"], extras, groups)
    return {
        **data,
        "name": text(data["name"]),
        "description": text(data["description"], 500, True),
        "price": money(data["price"]),
        "sizes": options(data["sizes"], False),
        "extras": extras,
    }


def estimate(details: dict[str, object], size: object, extras: object) -> int:
    if details["state"] == "hidden":
        raise Missing
    if details["state"] != "available":
        raise Conflict
    sizes = {o["name"]: o["price"] for o in options(details["sizes"], False)}
    if sizes:
        price = money(sizes.get(text(size)))
    else:
        if size != "":
            raise ValueError
        price = money(details["price"])
    variants = {o["name"]: o for o in options(details["extras"], True)}
    if not isinstance(extras, dict):
        raise ValueError
    sugar = {
        name for name, option in variants.items() if option.get("group") == "sugar"
    }
    if sugar and len(sugar.intersection(extras)) != 1:
        raise ValueError
    selected_milk(list(variants.values()), extras)
    pairs = details.get("conflicts", [])
    if not isinstance(pairs, list) or any(
        a in extras and b in extras for a, b in pairs
    ):
        raise ValueError
    for name, count in extras.items():
        option = variants.get(name)
        if (
            not option
            or not option["available"]
            or type(count) is not int
            or not 1 <= count <= money(option["limit"])
        ):
            raise ValueError
        price += count * money(option["price"])
    for group in extra_groups(details.get("groups", []), list(variants.values())):
        total = 0
        remaining = group["free"]
        for member in group["members"]:
            n = extras.get(member, 0)
            total += n
            waived = min(n, remaining)
            remaining -= waived
            price -= waived * money(variants[member]["price"])
        if not group["minimum"] <= total <= group["maximum"]:
            raise ValueError
    return price


def selected_milk(
    choices: list[dict[str, object]], extras: dict[str, int]
) -> dict[str, object] | None:
    selected = [o for o in choices if o.get("group") == "milk" and o["name"] in extras]
    if len(selected) > 1:
        raise ValueError
    return selected[0] if selected else None


class ExtraGroup(TypedDict):
    name: str
    minimum: int
    maximum: int
    free: int
    members: list[str]


def extra_groups(value: object, choices: list[dict[str, object]]) -> list[ExtraGroup]:
    if not isinstance(value, list) or len(value) > len(choices):
        raise ValueError
    available = {o["name"]: o for o in choices if "group" not in o}
    names: set[str] = set()
    result: list[ExtraGroup] = []
    for row in value:
        if not isinstance(row, dict) or set(row) != {
            "name",
            "minimum",
            "maximum",
            "free",
            "members",
        }:
            raise ValueError
        name = text(row["name"], 70)
        members = row["members"]
        if name.casefold() in names or not isinstance(members, list) or not members:
            raise ValueError
        names.add(name.casefold())
        low, high, free = row["minimum"], row["maximum"], row["free"]
        if any(type(n) is not int for n in (low, high, free)) or not (
            0 <= low <= high and 1 <= high <= 99 and 0 <= free <= high
        ):
            raise ValueError
        capacity = 0
        for member in members:
            if not isinstance(member, str) or member not in available:
                raise ValueError
            option = available.pop(member)
            if option["available"]:
                capacity += money(option["limit"])
        if capacity < low:
            raise ValueError
        result.append(
            ExtraGroup(name=name, minimum=low, maximum=high, free=free, members=members)
        )
    return result


def check_conflicts(
    value: object, choices: list[dict[str, object]], groups: list[ExtraGroup]
) -> None:
    if not isinstance(value, list):
        raise ValueError
    limits = {str(o["name"]): money(o["limit"]) for o in choices if o["available"]}
    names = {o["name"] for o in choices}
    pairs: set[tuple[str, str]] = set()
    for pair in value:
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(isinstance(n, str) and n in names for n in pair)
        ):
            raise ValueError
        a, b = sorted(pair)
        if a == b or (a, b) in pairs:
            raise ValueError
        pairs.add((a, b))
    if not pairs:
        return
    required = [(g["members"], g["minimum"]) for g in groups if g["minimum"]]
    sugar = [str(o["name"]) for o in choices if o.get("group") == "sugar"]
    if sugar:
        required.append((sugar, 1))
    relevant = {n for members, _ in required for n in members if n in limits}
    # Only choices needed for minima can make a recipe impossible.
    edges = sorted((a, b) for a, b in pairs if a in relevant and b in relevant)
    budget = 4096

    def feasible(active: set[str]) -> bool:
        nonlocal budget
        budget -= 1
        if budget < 0:
            raise ValueError
        for members, minimum in required:
            if sum(limits[n] for n in members if n in active) < minimum:
                return False
        for a, b in edges:
            if a in active and b in active:
                return feasible(active - {a}) or feasible(active - {b})
        return True

    if not feasible(relevant):
        raise ValueError
