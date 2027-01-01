import json
from calendar import monthrange
from datetime import date, timedelta
from uuid import UUID

from django.db.models import BigIntegerField, QuerySet, Sum, UUIDField
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast
from django.utils.crypto import salted_hmac

from ..domain.book import EXPENSES, expense, policy, schedule, text
from ..models import Journal


class Conflict(Exception):
    pass


def revision(book: QuerySet[Journal]) -> int:
    return book.order_by("-revision").values_list("revision", flat=True).first() or 0


def record(
    tenant: UUID,
    branch: UUID,
    actor: int,
    first: date,
    today: date,
    members: set[str],
    key: UUID,
    data: dict[str, object],
) -> bool:
    book = Journal.objects.filter(tenant_id=tenant, branch_id=branch)
    digest = salted_hmac(
        "reporting",
        json.dumps(
            [
                str(first),
                actor,
                {k: v for k, v in data.items() if k not in ("password", "current")},
            ],
            sort_keys=True,
        ),
        algorithm="sha256",
    ).hexdigest()
    previous = book.filter(command=key).first()
    if previous:
        if previous.digest != digest:
            raise Conflict
        return False
    rev = revision(book)
    if type(data["revision"]) is not int or data["revision"] != rev:
        raise Conflict
    kind = text(data["action"])
    day = first
    payload: dict[str, object] = {}
    if kind == "plan":
        if data["target"] not in ("both", "sales", "costs"):
            raise ValueError
        payload = dict(policy(data, members), target=data["target"])
    elif kind in EXPENSES:
        day = date.fromisoformat(text(data["day"], 10))
        if day.replace(day=1) != first or day > today:
            raise ValueError
        payload = expense(data, day)
    elif kind == "void":
        target = UUID(text(data["id"]))
        original = book.get(pk=target, kind__in=EXPENSES)
        day = original.day
        if (
            day.replace(day=1) != first
            or book.filter(kind="void", day=day, data__id=str(target)).exists()
        ):
            raise Conflict
        payload = dict(id=str(target), reason=text(data["reason"]))
    elif kind not in ("partner", "password"):
        raise ValueError
    book.create(
        tenant_id=tenant,
        branch_id=branch,
        actor=actor,
        command=key,
        digest=digest,
        kind=kind,
        day=day,
        revision=rev + 1,
        data=payload,
    )
    return True


def report(
    tenant: UUID,
    branch: UUID,
    first: date,
    members: list[dict[str, str]],
    sales: dict[str, object],
    summary: bool = False,
) -> dict[str, object]:
    book = Journal.objects.filter(tenant_id=tenant, branch_id=branch)
    rev = revision(book)
    book = book.filter(revision__lte=rev)
    days = monthrange(first.year, first.month)[1]
    result: dict[str, object] = dict(
        revision=rev,
        partners=members,
        period=first.isoformat()[:7],
        days=days,
        daily=sales["daily"],
    )
    plans = book.filter(kind="plan")
    for target in ("sales", "costs"):
        choices = plans.filter(data__target__in=["both", target])
        saved = choices.filter(day__lte=first).order_by("-day", "-revision").first()
        plan = (
            saved.data
            if saved
            else dict(mode="single", slots=[dict(id=members[0]["id"], days=1)])
        )
        result[target] = dict(
            **plan,
            owners=schedule(plan, days),
            since=saved.day if saved else None,
            until=choices.filter(day__gt=first)
            .order_by("day")
            .values_list("day", flat=True)
            .first(),
        )
    if summary:
        period = book.filter(day__gte=first, day__lt=first + timedelta(days=days))
        cancelled = period.filter(kind="void").values(
            target_id=Cast(KeyTextTransform("id", "data"), UUIDField())
        )
        result["buckets"] = list(
            period.filter(kind__in=EXPENSES)
            .exclude(pk__in=cancelled)
            .values("day", "kind")
            .annotate(
                amount=Sum(
                    Cast("data__amount", BigIntegerField()),
                    output_field=BigIntegerField(),
                ),
                replacement=Sum(
                    Cast("data__replacement", BigIntegerField()),
                    output_field=BigIntegerField(),
                ),
            )
            .order_by("day", "kind")
        )
        result["rows"] = []
        return result
    records = list(
        book.filter(
            day__gte=first,
            day__lt=first + timedelta(days=days),
            kind__in=(*EXPENSES, "void"),
        )
        .order_by("-day", "-revision")
        .values("id", "day", "kind", "data", "actor")
    )
    corrections = {
        e["data"]["id"]: e["data"]["reason"] for e in records if e["kind"] == "void"
    }
    result["rows"] = [
        dict(
            id=e["id"],
            day=e["day"],
            kind=e["kind"],
            void=corrections.get(str(e["id"]), ""),
            **e["data"],
        )
        for e in records
        if e["kind"] != "void"
    ]
    return result
