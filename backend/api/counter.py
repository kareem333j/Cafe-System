from uuid import UUID, uuid4

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Func, IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import JSONObject
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.catalog.domain.edition import fingerprint
from core.src.modules.catalog.domain.menu import Conflict, Missing
from core.src.modules.catalog.infrastructure.menu import Menu
from core.src.modules.catalog.infrastructure.photos import checked, rendition
from core.src.modules.catalog.infrastructure.releases import (
    active,
    menu_image,
    published_snapshot,
)
from core.src.modules.catalog.models import MenuRelease
from core.src.modules.floor.domain.plan import Conflict as Occupied
from core.src.modules.floor.domain.plan import identifier
from core.src.modules.floor.infrastructure.layout import Floor
from core.src.modules.identity.domain.customer import normalize
from core.src.modules.identity.infrastructure.customers import (
    Unconfigured,
    lookup,
    secret,
)
from core.src.modules.identity.infrastructure.grants import permitted_stations
from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.identity.models import BranchAccess
from core.src.modules.orders.infrastructure.records import Records, Stale
from core.src.modules.orders.models import (
    CounterSale,
    Order,
    OrderEvent,
    Payment,
    ShiftEvent,
    VisitSignal,
)
from core.src.modules.tenancy.domain.receipt import merge_receipt
from core.src.modules.tenancy.infrastructure.branches import (
    enabled_policy,
    lock_catalog_branches,
    serving,
)
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch

from .floor import body
from .order_service import price_lines
from .sales import business_day


def cash(shift: ShiftEvent | None) -> int:
    if not shift:
        return 0
    return int(
        Payment.objects.filter(
            tenant_id=shift.tenant_id,
            branch_id=shift.branch_id,
            shift=shift,
            actor=shift.actor,
        ).aggregate(value=Sum("amount"))["value"]
        or 0
    )


def queue(book: Records, place: Branch, query: str | None) -> list[dict[str, object]]:
    scope = book.scope
    orders = Order.objects.filter(**scope)
    start = business_day(place)
    if query:
        if len(query) > 100 or len(query) < 2:
            raise ValueError
        if query.startswith("#"):
            prefix = query[1:].lower()
            if len(prefix) != 8 or any(c not in "0123456789abcdef" for c in prefix):
                raise ValueError
            orders = orders.filter(
                pk__range=(UUID(hex=prefix + "0" * 24), UUID(hex=prefix + "f" * 24))
            )
        elif query.replace(" ", "").lstrip("+").isdecimal():
            index = lookup(book.tenant, normalize(query))
            orders = orders.filter(
                Q(customer__lookup=index, customer__tenant_id=book.tenant)
                | Q(countersale__lookup=index)
            )
        else:
            orders = orders.filter(
                Q(customer__name__icontains=query, customer__tenant_id=book.tenant)
                | Q(countersale__name__icontains=query)
            )
    else:
        orders = orders.filter(
            Q(payment__isnull=True) | Q(payment__created_at__gte=start)
        )
    latest = OrderEvent.objects.filter(**scope, order_id=OuterRef("pk")).order_by(
        "-version"
    )
    rows = (
        orders.select_related("payment", "customer", "countersale")
        .defer("customer__password", "customer__encrypted_phone", "countersale__phone")
        .annotate(
            latest_event=Subquery(
                latest.annotate(
                    payload=JSONObject(
                        version="version", progress="progress", action="action"
                    )
                ).values("payload")[:1]
            ),
        )
        .order_by("-created_at", "-pk")
    )
    result = []
    pending: dict[UUID, list[dict[str, object]]] = {}
    for signal in VisitSignal.objects.filter(
        **scope,
        kind__in=["water", "help", "bill"],
        visitsignal__isnull=True,
        order__payment__isnull=True,
        **({"order_id__in": rows.values("pk")[:100]} if query else {}),
    ).only("order_id", "kind", "id"):
        pending.setdefault(signal.order_id, []).append(
            dict(id=signal.pk, kind=signal.kind)
        )
    for row in rows[:100] if query else rows:
        event = row.latest_event
        paid = getattr(row, "payment", None)
        guest = getattr(row, "countersale", None)
        name = (
            guest.name
            if guest
            else (
                row.customer.name
                if row.customer and row.customer.tenant_id == book.tenant
                else ""
            )
        )
        result.append(
            dict(
                id=row.pk,
                requests=pending.get(row.pk, []),
                created=row.created_at,
                table=row.table_number,
                name=name,
                paid=paid.created_at if paid else None,
                version=event["version"],
                state=event["progress"].get("state", event["action"]),
                stages=event["progress"].get("stages", ["waiting"] * len(row.lines)),
                bill=row.breakdown["bill"],
                total=row.total,
                lines=[
                    dict(
                        index=index,
                        quantity=line["quantity"],
                        name=line["details"]["name"],
                        station=line["details"]["station"],
                        allergens=line["details"]["allergens"],
                        unit=line["unit"],
                        size=line["size"],
                        extras=line["extras"],
                        note=line["note"],
                        image=(
                            "private"
                            if ":" in line["details"].get("image", "")
                            else line["details"].get("image", "")
                        ),
                    )
                    for index, line in enumerate(row.lines)
                ],
            )
        )
    return result


def manual(book: Records, uid: int, key: UUID, data: dict[str, object]) -> JsonResponse:
    digest = secret("counter", fingerprint(data))
    prior = (
        CounterSale.objects.filter(**book.scope, actor=uid, request_id=key)
        .select_related("order")
        .first()
    )
    if prior:
        if prior.order.digest != digest:
            raise Stale
        return JsonResponse(dict(id=prior.order_id))
    policy = enabled_policy(book.tenant, book.branch)
    if not policy or not serving(book.tenant, book.branch, timezone.now()):
        return JsonResponse(dict(state="closed"), status=409)
    edition, menu = published_snapshot(Menu(book.tenant, book.branch))
    cart, notes = data["cart"], data["notes"]
    if not isinstance(cart, dict) or not isinstance(notes, list):
        raise ValueError
    lines, bill, total = price_lines(menu, edition.version, cart, notes, policy)
    if data["action"] == "quote":
        return JsonResponse(dict(bill=bill))
    if data["bill"] != bill:
        raise Stale
    name = data["name"]
    if (
        not isinstance(name, str)
        or not name.isprintable()
        or not 1 <= len(name.strip()) <= 100
    ):
        raise ValueError
    phone = normalize(data["phone"])
    index = lookup(book.tenant, phone)
    try:
        cipher = Fernet(settings.CUSTOMER_PHONE_KEY)
    except ValueError as exc:
        raise Unconfigured from exc
    row = book.submit(
        None,
        key,
        uuid4(),
        digest,
        None,
        0,
        edition.pk,
        edition.version,
        lines,
        total,
        dict(bill=bill, policy=policy),
    )
    CounterSale.objects.create(
        **book.scope,
        actor=uid,
        request_id=key,
        order=row,
        name=name.strip(),
        phone=cipher.encrypt(phone.encode()),
        lookup=index,
    )
    book.accept(uid, key, row.pk, 1)
    return JsonResponse(dict(id=row.pk))


@transaction.atomic
def execute(
    request: HttpRequest, branch: UUID, data: dict[str, object]
) -> JsonResponse:
    if (
        not request.user.is_authenticated
        or str(branch) != request.session.get("branch_id")
        or not lock_live_session(request.session.session_key)
    ):
        raise PermissionDenied
    tenant = identifier(request.session["tenant_id"])
    uid = request.user.pk
    # Reads need branch isolation but must not serialize independent cashiers.
    if request.method == "GET" or data.get("action") == "search":
        bind_branch(tenant, branch)
    else:
        lock_catalog_branches(tenant, {branch})
    access = (
        BranchAccess.objects.select_for_update(of=("self",))
        .filter(
            tenant_id=tenant,
            branch_id=branch,
            user_id=uid,
            user__is_active=True,
            user__is_staff=False,
            user__is_superuser=False,
            active=True,
            archived=False,
            can_read=True,
            can_receive_orders=True,
        )
        .first()
    )
    if not access:
        raise PermissionDenied
    stations = permitted_stations(access)
    collect = access.can_collect
    book = Records(tenant, branch)
    scope = book.scope
    shifts = ShiftEvent.objects.filter(**scope, actor=uid)
    shift = shifts.order_by("-created_at").first()
    if shift and shift.closing:
        shift = None
    action = data.get("action")
    if (
        action in ("create", "quote") or request.GET.get("menu") == "1"
    ) and not access.can_create_orders:
        raise PermissionDenied
    if action == "search" and data.get("query") and not access.can_search_history:
        raise PermissionDenied
    if request.method == "GET" or action == "search":
        if request.GET.get("menu") == "1":
            return JsonResponse(active(Menu(tenant, branch), None))
        query = data.get("query", "")
        if not isinstance(query, str):
            raise ValueError
        place = (
            Branch.objects.only(
                "name",
                "address",
                "timezone",
                "day_start",
                "receipt_version",
                "receipt_template",
            )
            .annotate(
                last_event=Subquery(
                    OrderEvent.objects.filter(**scope)
                    .order_by("-created_at", "-id")
                    .values_list("id", flat=True)[:1]
                ),
                last_signal=Subquery(
                    VisitSignal.objects.filter(**scope)
                    .order_by("-created_at", "-id")
                    .values_list("id", flat=True)[:1]
                ),
                menu_number=Subquery(
                    MenuRelease.objects.filter(**scope)
                    .order_by("-version")
                    .values("version")[:1]
                )
                if access.can_create_orders
                else Value(None, output_field=IntegerField()),
                logo_bytes=Func(
                    F("receipt_logo"),
                    function="octet_length",
                    output_field=IntegerField(),
                ),
            )
            .filter(tenant_id=tenant, pk=branch)
            .first()
        )
        if place is None:
            raise PermissionDenied
        menu_version = place.menu_number
        revision = fingerprint(
            [
                str(place.pk),
                place.receipt_version,
                place.address,
                menu_version,
                place.name,
                request.user.username,
                access.can_create_orders,
                access.can_search_history,
                str(place.last_signal),
                str(business_day(place)),
                stations,
                collect,
                str(shift.pk if shift else None),
                str(place.last_event),
            ]
        )
        if (
            request.method == "GET"
            and request.headers.get("X-Board-Revision") == revision
        ):
            return JsonResponse(dict(unchanged=True))
        return JsonResponse(
            dict(
                revision=revision,
                menuVersion=menu_version,
                orders=queue(book, place, query.strip()),
                branch=place.name,
                staff=request.user.username,
                receipt=merge_receipt(place.receipt_template, place.address),
                receiptVersion=place.receipt_version,
                hasLogo=bool(place.logo_bytes),
                stations=stations,
                collect=collect,
                manual=access.can_create_orders,
                history=access.can_search_history,
                shift=shift.shift if shift else None,
                total=cash(shift),
            )
        )
    key = identifier(request.headers.get("Idempotency-Key"))
    if action == "resolve":
        signal = VisitSignal.objects.filter(
            **scope, pk=identifier(data["signal"]), kind__in=["water", "help", "bill"]
        ).first()
        if not signal:
            raise Stale
        if (
            VisitSignal.objects.filter(**scope, order=signal.order, request_id=key)
            .exclude(resolved=signal)
            .exists()
        ):
            raise Stale
        resolution, created = VisitSignal.objects.get_or_create(
            **scope,
            order=signal.order,
            resolved=signal,
            defaults={"staff_id": uid, "request_id": key, "kind": "resolved"},
        )
        if not created and (resolution.staff_id != uid or resolution.request_id != key):
            raise Stale
        return JsonResponse(dict(saved=True))
    if action in ("quote", "create"):
        return manual(book, uid, key, data)
    if action in ("open", "close", "pay") and not collect:
        raise PermissionDenied
    if action == "pay" and type(data.get("amount")) is not int:
        raise ValueError
    if action == "close" and type(data.get("total")) is not int:
        raise ValueError
    if action in ("open", "close"):
        closing = action == "close"
        previous = shifts.filter(request_id=key).first()
        if previous:
            if previous.closing != closing or (
                closing
                and (
                    str(previous.shift) != data["shift"]
                    or previous.total != data["total"]
                )
            ):
                raise Stale
            return JsonResponse(dict(total=previous.total))
        if closing != bool(shift) or (shift and str(shift.shift) != data["shift"]):
            raise Stale
        total = cash(shift)
        if closing and data["total"] != total:
            raise Stale
        ShiftEvent.objects.create(
            **scope,
            actor=uid,
            shift=shift.shift if shift else uuid4(),
            closing=closing,
            total=total,
            request_id=key,
        )
        return JsonResponse(dict(total=total))
    if set(data) != (
        {"action", "id", "version", "shift", "amount"}
        if action == "pay"
        else {"action", "id", "version"}
    ):
        raise ValueError
    target = identifier(data["id"])
    if action == "accept":
        return JsonResponse(book.accept(uid, key, target, data["version"]))
    if (
        action not in ("start", "finish", "serve", "pay")
        or type(data["version"]) is not int
    ):
        raise ValueError
    if book.repeated(uid, key, data):
        return JsonResponse(dict(saved=True))
    row = Order.objects.filter(**scope, pk=target).first()
    if not row:
        raise Stale
    event = OrderEvent.objects.filter(**scope, order=row).latest("version")
    if (
        data["version"] != event.version
        or event.version < 2
        or Payment.objects.filter(**scope, order=row).exists()
    ):
        raise Stale
    stages = event.progress.get("stages", ["waiting"] * len(row.lines))
    if action == "pay":
        if (
            not shift
            or str(shift.shift) != data["shift"]
            or data["amount"] != row.total
            or not all(s in ("ready", "served") for s in stages)
        ):
            raise Stale
        if "ready" in stages and "handoff" not in stations:
            raise PermissionDenied
        Payment.objects.create(
            **scope, actor=uid, request_id=key, order=row, shift=shift, amount=row.total
        )
        if row.visit_id:
            Floor(tenant, branch).settle_visit(row.visit_id)
        state = "served"
        stages = [state] * len(stages)
    else:
        before, state = {
            "start": ("waiting", "preparing"),
            "finish": ("preparing", "ready"),
            "serve": ("ready", "served"),
        }[str(action)]
        if (
            before not in stages
            or (action != "start" and "waiting" in stages)
            or (action == "serve" and "preparing" in stages)
        ):
            raise Stale
        for i, s in enumerate(stages):
            if s != before:
                continue
            needed = (
                "handoff" if action == "serve" else row.lines[i]["details"]["station"]
            )
            if needed not in stations:
                raise PermissionDenied
            stages[i] = state
    book.advance(row, event.version, uid, key, data, state, state, stages)
    return JsonResponse(dict(saved=True))


@never_cache
@require_http_methods(["GET"])
def counter_image(
    request: HttpRequest,
    branch: UUID,
    target: UUID,
    index: int = 0,
    menu_item: bool = False,
) -> HttpResponse:
    try:
        with transaction.atomic():
            if (
                not request.user.is_authenticated
                or str(branch) != request.session.get("branch_id")
                or not lock_live_session(request.session.session_key)
            ):
                raise PermissionDenied
            tenant = identifier(request.session["tenant_id"])
            bind_branch(tenant, branch)
            access = BranchAccess.objects.filter(
                tenant_id=tenant,
                branch_id=branch,
                user_id=request.user.pk,
                user__is_active=True,
                user__is_staff=False,
                user__is_superuser=False,
                active=True,
                archived=False,
                can_read=True,
                can_receive_orders=True,
            ).first()
            if not access or (menu_item and not access.can_create_orders):
                raise PermissionDenied
            ref = ""
            size = "160"
            if menu_item:
                ref = menu_image(Menu(tenant, branch), target)
                size = "320"
            else:
                row = (
                    Order.objects.only("lines")
                    .filter(tenant_id=tenant, branch_id=branch, pk=target)
                    .first()
                )
                if not row or not 0 <= index < len(row.lines):
                    raise Missing
                ref = str(row.lines[index]["details"].get("image", ""))
            photo = checked(tenant, branch, ref, True)
            if not photo:
                raise Missing
            return HttpResponse(
                rendition(photo, ref.split(":")[1] + f"-{size}.webp"),
                content_type="image/webp",
            )
    except PermissionDenied:
        return JsonResponse(dict(state="denied"), status=403)
    except (Missing, ValueError):
        return JsonResponse(dict(state="missing"), status=404)


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables()
def counter(request: HttpRequest, branch: UUID) -> JsonResponse:
    try:
        data = body(request, limit=600000) if request.method == "POST" else {}
        if data.get("action") == "close":
            password = data.pop("password")
            if (
                not request.user.is_authenticated
                or not isinstance(password, str)
                or len(password) > 1024
            ):
                raise PermissionDenied
            if not allow_attempt(
                request.user.username, request.META.get("REMOTE_ADDR", "")
            ):
                return JsonResponse(dict(state="limited"), status=429)
            if not request.user.check_password(password):
                return JsonResponse(dict(state="password"), status=403)
        return execute(request, branch, data)
    except PermissionDenied:
        return JsonResponse(dict(state="denied"), status=403)
    except (Stale, Occupied, Missing, Conflict):
        return JsonResponse(dict(state="changed"), status=409)
    except Unconfigured:
        return JsonResponse(dict(state="unconfigured"), status=503)
    except (ValueError, KeyError, RecursionError):
        return JsonResponse(dict(state="invalid"), status=422)
