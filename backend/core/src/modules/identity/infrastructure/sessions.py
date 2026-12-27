from django.contrib.sessions.models import Session
from django.utils import timezone


def lock_live_session(key: str | None) -> bool:
    # The caller holds the transaction through rotation and the scope update.
    return (
        Session.objects.select_for_update()
        .filter(pk=key, expire_date__gt=timezone.now())
        .exists()
    )
