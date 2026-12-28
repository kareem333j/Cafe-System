import re
from datetime import date, time
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def text(data: dict[str, object], key: str, limit: int = 160) -> str:
    value = data.get(key)
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or not value.isprintable()
    ):
        raise ValueError(key)
    return value.strip()


def clock(data: dict[str, object], key: str) -> time:
    value = text(data, key, 5)
    if not re.fullmatch(r"[0-9]{2}:[0-9]{2}", value):
        raise ValueError(key)
    return time.fromisoformat(value)


def normalized(data: dict[str, object]) -> dict[str, object]:
    version = data.get("version")
    if type(version) is not int or version < 0:
        raise ValueError("version")
    if set(data) == {"tenant_name", "version"}:
        return {"tenant_name": text(data, "tenant_name")}
    required = {
        "version",
        "name",
        "address",
        "opens",
        "closes",
        "day_start",
        "timezone",
        "closed_dates",
    }
    if "order_policy" in data:
        required.add("order_policy")
        policy = data["order_policy"]
        if not isinstance(policy, dict):
            raise ValueError
        if policy:
            if (
                set(policy) != {"discount", "service", "tax", "tax_service", "enabled"}
                or type(policy["enabled"]) is not bool
                or type(policy["tax_service"]) is not bool
            ):
                raise ValueError
            for field in ("discount", "service", "tax"):
                if not isinstance(policy[field], str) or not re.fullmatch(
                    r"(?:100(?:[.]0{1,2})?|[0-9]{1,2}(?:[.][0-9]{1,2})?)", policy[field]
                ):
                    raise ValueError
    if set(data) not in (required, required | {"id"}):
        raise ValueError("fields")
    if ("id" in data) != (version > 0):
        raise ValueError("version")
    if "id" in data:
        UUID(text(data, "id", 36))
    zone = text(data, "timezone", 64)
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("timezone") from exc
    opens, closes = clock(data, "opens"), clock(data, "closes")
    if opens == closes:
        raise ValueError("closes")
    dates = data["closed_dates"]
    if (
        not isinstance(dates, list)
        or len(dates) > 366
        or not all(
            isinstance(d, str)
            and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d)
            and date.fromisoformat(d)
            for d in dates
        )
    ):
        raise ValueError("closed_dates")
    return dict(
        **({"order_policy": data["order_policy"]} if "order_policy" in data else {}),
        name=text(data, "name"),
        address=text(data, "address", 300),
        opens=opens,
        closes=closes,
        day_start=clock(data, "day_start"),
        timezone=zone,
        closed_dates=sorted(set(dates)),
    )
