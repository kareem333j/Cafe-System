from uuid import UUID

STATES = ("available", "hidden", "unavailable", "sold_out")
FIELDS = {
    "name",
    "description",
    "allergens",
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
            if row["group"] == "milk":
                required.add("allergens")
                row = {**row, "allergens": text(row.get("allergens"), 250)}
            elif row["group"] != "sugar" or row.get("price") != 0:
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
    if not isinstance(data, dict) or set(data) != FIELDS:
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
    milk = any(o.get("group") == "milk" for o in extras)
    return {
        **data,
        "name": text(data["name"]),
        "description": text(data["description"], 500, True),
        "allergens": text(data["allergens"], 250, not milk),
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
    return price


def selected_milk(
    choices: list[dict[str, object]], extras: dict[str, int]
) -> dict[str, object] | None:
    selected = [o for o in choices if o.get("group") == "milk" and o["name"] in extras]
    if len(selected) > 1:
        raise ValueError
    return selected[0] if selected else None
