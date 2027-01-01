from calendar import monthrange
from datetime import date
from typing import Any

Record = dict[str, Any]
RULES = {"basis": 0, "hours": 8, "premium": 150, "cap": True}
CREDITS = ("bonus", "allowance", "overtime", "commission")
DEBITS = ("discount", "advance", "absence", "late", "insurance")


def last(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def rounded(value: int, divisor: int) -> int:
    return (value * 2 + divisor) // (2 * divisor)


def eligible(person: Record, first: date, until: date) -> int:
    start = max(first, date.fromisoformat(person["start"]))
    end = min(until, date.fromisoformat(person["end"]) if person["end"] else until)
    days = max(0, (end - start).days + 1)
    for pause in person.get("breaks", []):
        lo = max(start, date.fromisoformat(pause["from"]))
        hi = min(
            end.toordinal() + 1,
            date.fromisoformat(pause["until"]).toordinal()
            if pause["until"]
            else end.toordinal() + 1,
        )
        days -= max(0, hi - lo.toordinal())
    return days


def salary(
    person: Record, rules: Record, first: date, until: date, moves: list[Record]
) -> Record:
    end = last(first)
    days = eligible(person, first, until)
    count = rules["basis"] or end.day
    pay = person["salary"]
    base = rounded(pay * days, count)
    if rules["cap"]:
        base = pay if days == end.day else min(pay, base)
    items: list[Record] = []
    adds = deductions = 0
    for move in moves:
        kind = move["type"]
        n = move["units"]
        if kind == "absence":
            amount = rounded(pay * n, count)
        elif kind == "overtime":
            amount = rounded(pay * n * rules["premium"], count * rules["hours"] * 100)
        elif kind == "late":
            amount = rounded(pay * n, count * rules["hours"] * 60)
        else:
            amount = n
        credit = kind in CREDITS
        applied = not move.get("void") and move["date"] <= until.isoformat()
        if applied:
            if credit:
                adds += amount
            else:
                deductions += amount
        items.append(dict(move, amount=amount, credit=credit, applied=applied))
    projected_days = eligible(person, first, end)
    projected = rounded(pay * projected_days, count)
    if rules["cap"]:
        projected = pay if projected_days == end.day else min(pay, projected)
    projected += sum(
        (item["amount"] if item["credit"] else -item["amount"])
        for item in items
        if not item.get("void")
    )
    return dict(
        person,
        projected=projected,
        days=days,
        daily=rounded(pay, count),
        base=base,
        adds=adds,
        deductions=deductions,
        net=base + adds - deductions,
        items=items,
    )
