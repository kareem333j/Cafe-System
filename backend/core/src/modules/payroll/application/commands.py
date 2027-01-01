import re
from datetime import date
from uuid import UUID, uuid4

from ..domain.salary import CREDITS, DEBITS, Record, last


class Conflict(Exception):
    pass


def number(n: object, low: int = 1, high: int = 999999999) -> int:
    if type(n) is not int or not low <= n <= high:
        raise ValueError
    return n


def text(s: object, limit: int = 90, required: bool = True) -> str:
    if (
        not isinstance(s, str)
        or len(s) > limit
        or (required and not s.strip())
        or chr(0) in s
    ):
        raise ValueError
    return s.strip()


def day(s: object) -> date:
    value = date.fromisoformat(text(s, 10))
    if value.isoformat() != s:
        raise ValueError
    return value


def validate(
    data: Record, book: Record, first: date, today: date
) -> tuple[str, UUID | None, Record]:
    kind = text(data["action"])
    end = last(first)
    if kind == "template":
        if book["closed"]:
            raise Conflict
        if (
            data["format"] not in ("A4", "A5", "Letter", "Legal")
            or data["orientation"] not in ("portrait", "landscape")
            or data["bg"] not in ("#ffffff", "#fff9eb", "#f0f7ff")
            or type(data["mono"]) is not bool
        ):
            raise ValueError
        hidden = data.get("hidden", [])
        if (
            not isinstance(hidden, list)
            or len(hidden) > 7
            or any(
                k
                not in (
                    "salary",
                    "base",
                    "adds",
                    "deductions",
                    "department",
                    "status",
                    "days",
                )
                for k in hidden
            )
        ):
            raise ValueError
        if not re.fullmatch("#[a-fA-F0-9]{6}", text(data["color"])) or data[
            "layout"
        ] not in ("classic", "band", "minimal"):
            raise ValueError
        return (
            kind,
            None,
            dict(
                company=text(data["company"], 160),
                hidden=hidden,
                format=data["format"],
                orientation=data["orientation"],
                bg=data["bg"],
                mono=data["mono"],
                title=text(data["title"]),
                report=text(data["report"]),
                footer=text(data["footer"], 240, False),
                signature=text(data["signature"], 80, False),
                logo=text(data["logo"], 300000, False),
                color=data["color"],
                layout=data["layout"],
                size=number(data["size"], 10, 18),
            ),
        )
    if kind == "payment":
        if not book["closed"]:
            raise Conflict
        person = next((p for p in book["rows"] if p["id"] == data["employee"]), None)
        if not person or person["net"] <= 0 or data["employee"] in book["paid"]:
            raise Conflict
        if data["method"] not in ("cash", "bank", "wallet"):
            raise ValueError
        return (
            kind,
            UUID(person["id"]),
            dict(
                amount=person["net"],
                method=data["method"],
                date=today.isoformat(),
                note=text(data["note"], 120, False),
            ),
        )
    if book["closed"]:
        raise Conflict
    if kind == "department":
        name = text(data["department"], 60)
        if any(n.casefold() == name.casefold() for n in book["departments"]):
            raise Conflict
        return kind, None, {"department": name}
    if kind == "rules":
        basis = number(data["basis"], 0, 31)
        if (basis and basis < 20) or type(data["cap"]) is not bool:
            raise ValueError
        return (
            kind,
            None,
            dict(
                basis=basis,
                hours=number(data["hours"], 1, 24),
                premium=number(data["premium"], 100, 500),
                cap=data["cap"],
            ),
        )
    if kind == "close":
        if today < end or not book["rows"] or not book["configured"]:
            raise Conflict
        return (
            kind,
            None,
            {
                k: book[k]
                for k in ("rows", "rules", "template", "branch", "asOf", "company")
            },
        )
    employee = text(data["employee"], 36, False)
    row = next(
        (p for p in [*book["rows"], *book["paused"]] if p["id"] == employee), None
    )
    if employee and not row:
        raise ValueError
    if row and row["status"] == "archive" and kind != "reverse":
        raise Conflict
    if kind in ("pause", "resume", "archive") and row:
        effective = day(data["date"])
        if not first <= effective <= min(today, end) or (
            row["since"] and data["date"] < row["since"]
        ):
            raise ValueError
        if (
            kind == "resume"
            and row["status"] != "pause"
            or kind == "pause"
            and row["status"] != "active"
        ):
            raise Conflict
        return kind, UUID(employee), dict(date=effective.isoformat())
    if kind == "profile":
        start = day(data["start"])
        stop = day(data["end"]) if data["end"] else None
        if start > end or (stop and (stop < start or stop < first)):
            raise ValueError
        if row and any(
            day(i["date"]) < start or (stop and day(i["date"]) > stop)
            for i in row["items"]
            if not i.get("void")
        ):
            raise Conflict
        code = row["code"] if row else book["nextCode"]
        department = text(data["department"], 60)
        if department not in book["departments"]:
            raise ValueError
        return (
            kind,
            UUID(employee) if employee else uuid4(),
            dict(
                name=text(data["name"]),
                job=text(data["job"], 64),
                department=department,
                phone=text(data["phone"], 28, False),
                code=code,
                salary=number(data["salary"]),
                start=data["start"],
                end=data["end"] or "",
            ),
        )
    if not row:
        raise ValueError
    if kind == "reverse":
        if not any(
            i["id"] == data["target"] and not i.get("void") for i in row["items"]
        ):
            raise Conflict
        return (
            kind,
            UUID(employee),
            dict(target=data["target"], reason=text(data["reason"], 150)),
        )
    if kind != "move" or data["type"] not in CREDITS + DEBITS:
        raise ValueError
    when = day(data["date"])
    if any(
        p["from"] <= data["date"] and (not p["until"] or data["date"] < p["until"])
        for p in row["breaks"]
    ):
        raise Conflict
    if (
        not max(first, day(row["start"]))
        <= when
        <= min(end, day(row["end"]) if row["end"] else end)
    ):
        raise ValueError
    unit = text(data["type"])
    maximum = {"absence": end.day, "late": 44640, "overtime": 744}.get(unit, 999999999)
    return (
        kind,
        UUID(employee),
        dict(
            type=unit,
            units=number(data["units"], 1, maximum),
            date=when.isoformat(),
            note=text(data["note"], 150, False),
        ),
    )
