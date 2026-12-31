import re
from uuid import UUID

from ..models import PricePublication


def amount(value: str) -> int | None:
    if not value:
        return None
    if not re.fullmatch(r"[0-9]{1,9}(?:[.][0-9]{1,2})?", value):
        raise ValueError
    major, _, minor = value.partition(".")
    result = int(major) * 100 + int(minor.ljust(2, "0"))
    if result <= 0:
        raise ValueError
    return result


def display(value: int | None) -> str:
    return "" if value is None else f"{value // 100}.{value % 100:02}"


def prices() -> dict[str, object]:
    row = PricePublication.objects.order_by("-version").first()
    if not row:
        return dict(version=0, currency="EGP", period="month")
    return dict(
        version=row.pk,
        standard=display(row.standard),
        pro=display(row.pro),
        currency=row.currency,
        period=row.period,
    )


def publish(actor: int, key: UUID, digest: str, data: dict[str, str]) -> None:
    if (
        set(data) != {"action", "revision", "standard", "pro", "currency", "period"}
        or data["currency"] not in ("EGP", "USD", "SAR", "AED", "EUR")
        or data["period"] not in ("month", "year", "once")
    ):
        raise ValueError
    prior = PricePublication.objects.filter(request_id=key).first()
    if prior:
        if prior.operator != actor or prior.digest != digest:
            raise FileExistsError
        return
    revision = int(data["revision"])
    if prices()["version"] != revision:
        raise FileExistsError
    # Unique version arbitrates concurrent publications, including the first.
    PricePublication.objects.create(
        version=revision + 1,
        operator=actor,
        request_id=key,
        digest=digest,
        standard=amount(data["standard"]),
        pro=amount(data["pro"]),
        currency=data["currency"],
        period=data["period"],
    )
