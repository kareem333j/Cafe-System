from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.menu import Missing
from core.src.modules.catalog.infrastructure.photos import checked, rendition
from core.src.modules.floor.domain.plan import identifier
from core.src.modules.identity.infrastructure.grants import workstations
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.orders.infrastructure.records import Records, Stale
from core.src.modules.preparation.domain.work import STEPS, InvalidStep, Work
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches

from .floor import body


def board(book: Records, station: str) -> JsonResponse:
    tickets = []
    for row, sequence, stages in book.work(station):
        lines = []
        for index, line in enumerate(row.lines):
            details = line["details"]
            if station != "handoff" and (
                station != details["station"] or stages[index] in ("ready", "served")
            ):
                continue
            ref = details["image"]
            lines.append(
                dict(
                    index=index,
                    state=stages[index],
                    version=STEPS.index(stages[index]),
                    station=details["station"],
                    name=details["name"],
                    allergens=details["allergens"],
                    size=line["size"],
                    quantity=line["quantity"],
                    extras=line["extras"],
                    **({"milk": line["milk"]} if "milk" in line else {}),
                    note=line["note"],
                    image="private" if ":" in ref else ref,
                )
            )
        if lines:
            tickets.append(
                dict(
                    id=row.pk,
                    version=sequence,
                    table=row.table_number,
                    created=row.created_at,
                    lines=lines,
                )
            )
        if len(tickets) == 50:
            break
    return JsonResponse({"tickets": tickets})


@transaction.atomic(durable=True)
def handle(
    request: HttpRequest, branch: UUID, station: str, target: UUID | None, index: int
) -> HttpResponse:
    if (
        not request.user.is_authenticated
        or str(branch) != request.session.get("branch_id")
        or not lock_live_session(request.session.session_key)
    ):
        raise PermissionDenied
    tenant = identifier(request.session["tenant_id"])
    actor = request.user.pk
    lock_catalog_branches(tenant, {branch})
    allowed = workstations(actor, tenant, branch)
    if not station and request.method == "GET":
        return JsonResponse({"stations": allowed})
    if station not in allowed:
        raise PermissionDenied
    book = Records(tenant, branch)
    if target is not None:
        if request.method != "GET":
            raise PermissionDenied
        work = next(book.work(station, target), None)
        if not work or index >= len(work[0].lines):
            raise Missing
        details = work[0].lines[index]["details"]
        if station != "handoff" and details["station"] != station:
            raise Missing
        ref = details["image"]
        photo = checked(tenant, branch, ref, True)
        if not photo:
            raise Missing
        return HttpResponse(
            rendition(photo, ref.split(":")[1] + "-160.webp"), content_type="image/webp"
        )
    if request.method == "GET":
        return board(book, station)
    data = body(request)
    bulk = data.get("all") is True
    if set(data) != {"id", "all" if bulk else "index", "version", "action"}:
        raise ValueError
    key = identifier(request.headers.get("Idempotency-Key"))
    order = identifier(data["id"])
    line, version, action = data.get("index", 0), data["version"], data["action"]
    if type(line) is not int or type(version) is not int or not isinstance(action, str):
        raise ValueError
    command = dict(data, station=station)
    if not book.repeated(actor, key, command):
        current = next(book.work(station, order), None)
        if not current:
            raise Stale
        row, sequence, stages = current
        task = Work([r["details"]["station"] for r in row.lines], stages)
        if bulk:
            if version != sequence:
                raise Stale
            event, state, updated = task.batch(station, action)
        else:
            event, state, updated = task.advance(station, line, version, action)
        book.advance(row, sequence, actor, key, command, event, state, updated)
    return JsonResponse({"saved": True})


@never_cache
@require_http_methods(["GET", "POST"])
def preparation(
    request: HttpRequest,
    branch: UUID,
    station: str = "",
    target: UUID | None = None,
    index: int = 0,
) -> HttpResponse:
    try:
        return handle(request, branch, station, target, index)
    except PermissionDenied:
        return JsonResponse({"state": "denied"}, status=403)
    except Missing:
        return JsonResponse({"state": "missing"}, status=404)
    except (InvalidStep, Stale):
        return JsonResponse({"state": "stale"}, status=409)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse({"state": "invalid"}, status=422)
