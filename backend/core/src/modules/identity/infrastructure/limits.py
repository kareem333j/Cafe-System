from collections.abc import Callable
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from ..models import LoginWindow

WINDOW = timedelta(minutes=1)
SLOTS = 65536


def _slot(kind: str, value: str) -> int:
    digest = salted_hmac("staff." + kind, value, algorithm="sha256").digest()
    return int.from_bytes(digest[:2], "big")


def _consume(bucket: int, limit: int, clock: Callable[[], datetime]) -> bool:
    row, _ = LoginWindow.objects.select_for_update().get_or_create(
        bucket=bucket, defaults={"started": clock()}
    )
    now = clock()
    if row.started + WINDOW <= now:
        row.started = now
        row.attempts = 0
    if row.attempts >= limit:
        return False
    row.attempts += 1
    row.save(update_fields=["attempts", "started"])
    return True


@transaction.atomic
def allow_attempt(
    username: str, address: str, clock: Callable[[], datetime] = timezone.now
) -> bool:
    # Always acquire the address lock first, in a separate range of keys.
    return _consume(_slot("ip", address), 30, clock) and _consume(
        SLOTS + _slot("account", username.casefold()), 5, clock
    )


def customer_attempt(
    tenant: str,
    device: str,
    address: str,
    account: str,
    clock: Callable[[], datetime] = timezone.now,
) -> bool:
    limits = [(tenant, 120), (address, 40), (device, 20), (account, 10)]
    return all(
        _consume(i * SLOTS + _slot("customer", value), limit, clock)
        for i, (value, limit) in enumerate(limits, 2)
    )


@transaction.atomic
def activation_attempt(
    address: str, clock: Callable[[], datetime] = timezone.now
) -> bool:
    return _consume(6 * SLOTS + _slot("activation", address), 30, clock)
