"""Bounded immutable ledger pages. Call only inside the branch writer lock."""

import json
from datetime import date
from hashlib import sha256
from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet

from ..domain.book import EXPENSES, expense, text
from ..models import Journal, SyncReview
from .book import revision

PAGE = 24
KINDS = (*EXPENSES, "void")
Event = dict[str, Any]


def fingerprint(row: Journal) -> str:
    raw = [str(row.id), str(row.command), str(row.day), row.kind, row.data]
    return sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()


def page(book: QuerySet[Journal], after: int) -> tuple[list[Event], bool]:
    rows = list(
        book.filter(kind__in=KINDS, revision__gt=after).order_by("revision")[: PAGE + 1]
    )
    targets = [r.data["id"] for r in rows if r.kind == "void"]
    parents = {str(r.pk): fingerprint(r) for r in book.filter(pk__in=targets)}
    return [
        dict(
            id=str(r.pk),
            command=str(r.command),
            day=str(r.day),
            kind=r.kind,
            data=r.data,
            revision=r.revision,
            parent=parents[r.data["id"]] if r.kind == "void" else "",
        )
        for r in rows[:PAGE]
    ], len(rows) > PAGE


def parse(event: Event, today: date, previous: int) -> Journal:
    if not isinstance(event, dict) or set(event) != {
        "id",
        "command",
        "day",
        "kind",
        "data",
        "revision",
        "parent",
    }:
        raise ValueError
    n = event["revision"]
    if type(n) is not int or not previous < n < 2**63:
        raise ValueError
    day = date.fromisoformat(text(event["day"], 10))
    kind = event["kind"]
    payload = event["data"]
    if (
        not isinstance(payload, dict)
        or day.year < 2000
        or day > today
        or str(day) != event["day"]
    ):
        raise ValueError
    if kind in EXPENSES and event["parent"] == "":
        clean = expense({**payload, "action": kind}, day)
    elif kind == "void" and len(text(event["parent"], 64)) == 64:
        clean = dict(id=str(UUID(text(payload["id"]))), reason=text(payload["reason"]))
    else:
        raise ValueError
    row = Journal(
        pk=UUID(text(event["id"])),
        command=UUID(text(event["command"])),
        kind=kind,
        day=day,
        data=clean,
    )
    if (
        clean != payload
        or str(row.pk) != event["id"]
        or str(row.command) != event["command"]
    ):
        raise ValueError
    return row


def merge(
    tenant: UUID,
    branch: UUID,
    actor: int,
    today: date,
    events: list[Event],
    after: int = 0,
) -> dict[str, str]:
    if not isinstance(events, list) or len(events) > PAGE:
        raise ValueError
    if not events:
        return {}
    batch = []
    ids: set[UUID] = set()
    targets: set[str] = set()
    for event in events:
        row = parse(event, today, after)
        if row.pk in ids:
            raise ValueError
        ids.add(row.pk)
        if row.kind == "void":
            targets.add(row.data["id"])
        batch.append(row)
        after = event["revision"]
    book = Journal.objects.filter(tenant_id=tenant, branch_id=branch)
    existing = list(
        book.filter(
            Q(pk__in=ids | {UUID(t) for t in targets})
            | Q(command__in=[r.command for r in batch])
            | Q(
                kind="void",
                day__in={r.day for r in batch if r.kind == "void"},
                data__id__in=list(targets),
            )
        )
    )
    known = {str(r.pk): r for r in existing}
    commands = {r.command for r in existing}
    cancelled = {r.data["id"] for r in existing if r.kind == "void"}
    seq = revision(book)
    inserts = []
    rejected = {}
    for row, event in zip(batch, events, strict=True):
        key = str(row.pk)
        parent = row.data.get("id", "")
        original = known.get(parent)
        if key in known:
            if fingerprint(row) != fingerprint(known[key]):
                rejected[key] = "identity"
            continue
        if row.command in commands:
            rejected[key] = "command"
        elif parent and (
            not original
            or original.kind not in EXPENSES
            or original.day != row.day
            or fingerprint(original) != event["parent"]
        ):
            rejected[key] = "parent"
        elif parent and parent in cancelled:
            rejected[key] = "void"
        else:
            seq += 1
            row.tenant_id = tenant
            row.branch_id = branch
            row.actor = actor
            row.revision = seq
            row.digest = fingerprint(row)
            inserts.append(row)
            known[key] = row
            commands.add(row.command)
            if parent:
                cancelled.add(parent)
    Journal.objects.bulk_create(inserts)
    review(tenant, branch, events, rejected)
    return rejected


def review(
    tenant: UUID, branch: UUID, events: list[Event], rejected: dict[str, str]
) -> None:
    SyncReview.objects.bulk_create(
        [
            SyncReview(
                tenant_id=tenant,
                branch_id=branch,
                event=UUID(e["id"]),
                reason=rejected[e["id"]],
                incoming=e,
            )
            for e in events
            if e["id"] in rejected
        ],
        ignore_conflicts=True,
    )
