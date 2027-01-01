import json
from collections import defaultdict
from datetime import date
from hashlib import sha256
from uuid import UUID

from django.db.models import QuerySet

from ..application.commands import Conflict, validate
from ..domain.salary import RULES, Record, last, salary
from ..models import Entry


def statement(
    entries: QuerySet[Entry], first: date, today: date, branch: str
) -> Record:
    revision = (
        entries.order_by("-revision").values_list("revision", flat=True).first() or 0
    )
    entries = entries.filter(revision__lte=revision)
    period = entries.filter(period=first)
    close = period.filter(kind="close").first()
    template = (
        entries.filter(kind="template")
        .order_by("-revision")
        .values_list("data", flat=True)
        .first()
    )
    book: Record = dict(
        period=first.isoformat()[:7],
        today=today.isoformat(),
        revision=revision,
        branch=branch,
        closed="",
        paid={},
        template=template,
        configured=True,
    )
    if close:
        book.update(close.data)
        book.update(
            closed=close.created_at.isoformat(),
            paid={str(p.employee): p.data for p in period.filter(kind="payment")},
        )
        return book
    effective = entries.filter(period__lte=first)
    rules = (
        effective.filter(kind="rules")
        .order_by("-period", "-revision")
        .values_list("data", flat=True)
        .first()
    )
    profiles = (
        effective.filter(kind="profile")
        .order_by("employee", "-period", "-revision")
        .distinct("employee")
        .values_list("employee", "data")
    )
    moves: dict[UUID, list[Record]] = defaultdict(list)
    reverse: dict[str, str] = {}
    for event in period.filter(kind__in=["move", "reverse"]).order_by("-revision"):
        if event.kind == "reverse":
            reverse[event.data["target"]] = event.data["reason"]
        elif event.employee:
            moves[event.employee].append(
                dict(event.data, id=str(event.id), void=reverse.get(str(event.id), ""))
            )
    until = min(today, last(first))
    rows = []
    for key, person in profiles:
        if person["end"] and person["end"] < first.isoformat():
            continue
        rows.append(
            salary(
                dict(person, id=str(key)),
                rules or RULES,
                first,
                until,
                moves[key] if key else [],
            )
        )
    book.update(
        configured=bool(rules),
        rules=rules or RULES,
        asOf=until.isoformat(),
        rows=sorted(rows, key=lambda p: p["name"]),
    )
    return book


def execute(
    tenant: UUID,
    branch: UUID,
    name: str,
    actor: int,
    first: date,
    today: date,
    data: Record | None,
    key: UUID | None,
    company: str,
) -> Record:
    entries = Entry.objects.filter(tenant_id=tenant, branch_id=branch)
    book = statement(entries, first, today, name)
    book.setdefault("company", company)
    if data is None or key is None:
        return book
    digest = sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()
    prior = entries.filter(command=key).first()
    if prior:
        if prior.actor != actor or prior.digest != digest or prior.period != first:
            raise Conflict
        return {"company": company, **statement(entries, first, today, name)}
    if book["revision"] != data["revision"]:
        raise Conflict
    kind, employee, payload = validate(data, book, first, today)
    if kind == "profile" and payload["end"]:
        if entries.filter(
            kind="move",
            period__gt=first,
            employee=employee,
            data__date__gt=payload["end"],
        ).exists():
            raise Conflict
    Entry.objects.create(
        tenant_id=tenant,
        branch_id=branch,
        actor=actor,
        employee=employee,
        kind=kind,
        data=payload,
        period=first,
        revision=book["revision"] + 1,
        command=key,
        digest=digest,
    )
    return {"company": company, **statement(entries, first, today, name)}
