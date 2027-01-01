from datetime import date

EXPENSES = ("purchase", "loss", "ad", "renewal")
MODES = ("single", "shared", "rotation")


def text(value: object, limit: int = 120, optional: bool = False) -> str:
    if (
        not isinstance(value, str)
        or len(value) > limit
        or not value.isprintable()
        or (not optional and not value.strip())
    ):
        raise ValueError
    return value.strip()


def policy(data: dict[str, object], members: set[str]) -> dict[str, object]:
    mode = data["mode"]
    slots = data["slots"]
    if mode not in MODES or not isinstance(slots, list) or len(slots) > len(members):
        raise ValueError
    used = set()
    for row in slots:
        if (
            not isinstance(row, dict)
            or set(row) != {"id", "days"}
            or row["id"] not in members
            or row["id"] in used
            or type(row["days"]) is not int
            or not 1 <= row["days"] <= 31
        ):
            raise ValueError
        used.add(row["id"])
    if (
        (mode == "single" and len(slots) != 1)
        or (mode == "rotation" and not slots)
        or (mode == "shared" and slots)
    ):
        raise ValueError
    return dict(mode=mode, slots=slots)


def schedule(plan: dict[str, object], days: int) -> list[str]:
    slots = plan["slots"]
    if not isinstance(slots, list):
        raise ValueError
    cycle = [row["id"] for row in slots for _ in range(row["days"])]
    return [cycle[i % len(cycle)] if cycle else "" for i in range(days)]


def expense(data: dict[str, object], day: date) -> dict[str, object]:
    amount = data["amount"]
    replacement = data.get("replacement", 0)
    if (
        type(amount) is not int
        or not 0 < amount <= 999999999
        or type(replacement) is not int
        or not 0 <= replacement <= 999999999
    ):
        raise ValueError
    if replacement and data["action"] != "loss":
        raise ValueError
    expiry = text(data.get("expiry", ""), 10, True)
    if expiry and (data["action"] != "purchase" or date.fromisoformat(expiry) < day):
        raise ValueError
    return dict(
        name=text(data["name"]),
        note=text(data.get("note", ""), 500, True),
        amount=amount,
        replacement=replacement,
        expiry=expiry,
        quantity=text(data.get("quantity", ""), 60, True),
        supplier=text(data.get("supplier", ""), 100, True),
    )
