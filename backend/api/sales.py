from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Sum, Value, When
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from core.src.modules.orders.models import Order, Payment, ShiftEvent, VisitSignal
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch

from .catalog import authorize


def business_day(place: Branch, day: str = "") -> datetime:
    zone = ZoneInfo(place.timezone or "UTC")
    now = timezone.now().astimezone(zone)
    start = datetime.combine(
        date.fromisoformat(day) if day else now.date(),
        place.day_start or time.min,
        tzinfo=zone,
    )
    return start - timedelta(days=1) if not day and start > now else start


@never_cache
@require_GET
@transaction.atomic
def sales(
    request: HttpRequest,
    grant_id: UUID,
    branch: UUID,
    day: str = "",
    monthly: bool = False,
) -> JsonResponse:
    try:
        _, grant, _ = authorize(request, grant_id, branch)
        if not grant.owner:
            raise PermissionDenied
        bind_branch(grant.tenant_id, branch)
        place = Branch.objects.only("timezone", "day_start").get(
            tenant_id=grant.tenant_id, pk=branch
        )
        start = business_day(place, day)
        end = start + timedelta(days=1)
        if not 2 <= start.year <= 9998:
            raise ValueError
    except (PermissionDenied, Branch.DoesNotExist):
        return JsonResponse(dict(state="denied"), status=403)
    except (ValueError, OverflowError):
        return JsonResponse(dict(state="invalid"), status=422)
    scope = dict(tenant_id=grant.tenant_id, branch_id=branch)
    if monthly:
        # Use local operating-day boundaries, including 23/25-hour days.
        first = start.replace(day=1)
        return JsonResponse(monthly_sales(grant.tenant_id, branch, first))
    receipts = Payment.objects.filter(
        **scope, created_at__gte=start, created_at__lt=end
    )
    rows = list(
        receipts.values("actor", "shift__shift", "shift__created_at")
        .annotate(total=Sum("amount"), count=Count("pk"))
        .order_by("-shift__created_at")
    )
    staff = User.objects.in_bulk([r["actor"] for r in rows])
    closed = dict(
        ShiftEvent.objects.filter(
            **scope, closing=True, shift__in=[r["shift__shift"] for r in rows]
        ).values_list("shift", "created_at")
    )
    return JsonResponse(
        dict(
            day=start.date(),
            ratings=list(
                VisitSignal.objects.filter(
                    **scope,
                    kind="rating",
                    created_at__gte=start,
                    created_at__lt=end,
                )
                .order_by("-created_at")
                .values("id", "stars", "note")[:50]
            ),
            total=sum(r["total"] for r in rows),
            count=sum(r["count"] for r in rows),
            pending=Order.objects.filter(**scope, payment__isnull=True).count(),
            shifts=[
                dict(
                    staff=staff[r["actor"]].username
                    if r["actor"] in staff
                    else str(r["actor"]),
                    opened=r["shift__created_at"],
                    closed=closed.get(r["shift__shift"]),
                    total=r["total"],
                    count=r["count"],
                )
                for r in rows
            ],
        )
    )


def monthly_sales(tenant: UUID, branch: UUID, first: datetime) -> dict[str, object]:
    scope = dict(tenant_id=tenant, branch_id=branch)
    stop = (first + timedelta(days=32)).replace(day=1)
    days = (stop.date() - first.date()).days
    daily = (
        Payment.objects.filter(**scope, created_at__gte=first, created_at__lt=stop)
        .annotate(
            number=Case(
                *[
                    When(created_at__lt=first + timedelta(days=i), then=Value(i))
                    for i in range(1, days)
                ],
                default=Value(days),
                output_field=IntegerField(),
            )
        )
        .values("number")
        .annotate(total=Sum("amount"), count=Count("pk"))
        .order_by("number")
    )
    return dict(first=first.date(), days=days, daily=list(daily))
