from datetime import date
from uuid import UUID

from django.contrib.auth import update_session_auth_hash
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.identity.infrastructure.limits import allow_attempt
from core.src.modules.identity.infrastructure.partners import credentials, owners
from core.src.modules.reporting.infrastructure.book import Conflict, record, report
from core.src.modules.reporting.infrastructure.replication import KINDS
from core.src.modules.reporting.models import Journal, SyncCursor, SyncReview
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch

from .catalog import authorize
from .floor import body
from .sales import business_day, monthly_sales


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables()
def partners(
    request: HttpRequest,
    grant_id: UUID,
    branch: UUID,
    period: str,
    summary: bool = False,
) -> JsonResponse:
    try:
        if summary and request.method != "GET":
            raise ValueError
        data = body(request, limit=32768) if request.method == "POST" else None
        if data is not None and data["action"] in ("password", "partner"):
            if not request.user.is_authenticated or not allow_attempt(
                request.user.username, request.META.get("REMOTE_ADDR", "")
            ):
                return JsonResponse({"state": "limited"}, status=429)
        with transaction.atomic(durable=True):
            actor, grant, _ = authorize(request, grant_id, branch)
            if not grant.owner or grant.branch_id is not None:
                raise PermissionDenied
            tenant = grant.tenant_id
            if data is not None:
                lock_catalog_branches(tenant, {branch})
            else:
                bind_branch(tenant, branch)
            place = Branch.objects.only("name", "timezone", "day_start").get(
                pk=branch, tenant_id=tenant
            )
            if period == "sync":
                cursor = SyncCursor.objects.filter(tenant_id=tenant, branch_id=branch)
                if data is not None:
                    if data != {"action": "sync"}:
                        raise ValueError
                    cursor.filter(lease__isnull=True).update(
                        due=timezone.now(), status="queued"
                    )
                state = cursor.first()
                if not state:
                    return JsonResponse({"enabled": False})
                issues = SyncReview.objects.filter(tenant_id=tenant, branch_id=branch)
                pending = Journal.objects.filter(
                    tenant_id=tenant,
                    branch_id=branch,
                    kind__in=KINDS,
                    revision__gt=state.sent,
                )
                return JsonResponse(
                    dict(
                        enabled=True,
                        status=state.status,
                        success=state.success,
                        pending=pending.count(),
                        count=issues.count(),
                        issues=[
                            dict(
                                id=r.event,
                                reason=r.reason,
                                day=r.incoming["day"],
                                kind=r.incoming["kind"],
                                name=r.incoming["data"].get(
                                    "name", r.incoming["data"].get("reason", "")
                                ),
                                amount=r.incoming["data"].get("amount", 0),
                            )
                            for r in issues.order_by("-pk")[:20]
                        ],
                    )
                )
            today = business_day(place).date()
            first = (
                today.replace(day=1)
                if period == "current"
                else date.fromisoformat(period + "-01")
            )
            if first.year < 2000 or first.year > today.year + 5 or first.day != 1:
                raise ValueError
            members = owners(tenant)
            if data is not None:
                key = UUID(request.headers.get("Idempotency-Key", ""))
                if record(
                    tenant,
                    branch,
                    actor,
                    first,
                    today,
                    {m["id"] for m in members},
                    key,
                    data,
                ):
                    if data["action"] in ("partner", "password"):
                        user = credentials(tenant, actor, data)
                        if data["action"] == "password":
                            request.user = user
                            update_session_auth_hash(request, user)
                        members = owners(tenant)
            totals = monthly_sales(
                tenant, branch, business_day(place, first.isoformat())
            )
            result = report(tenant, branch, first, members, totals, summary)
            if (
                not summary
                and SyncCursor.objects.filter(
                    tenant_id=tenant, branch_id=branch
                ).exists()
            ):
                result["syncEnabled"] = True
            result.update(branch=place.name, today=today, selfId=grant_id)
        return JsonResponse(result, json_dumps_params={"ensure_ascii": False})
    except (PermissionDenied, Branch.DoesNotExist, Journal.DoesNotExist):
        return JsonResponse({"state": "denied"}, status=403)
    except (IntegrityError, Conflict):
        return JsonResponse({"state": "conflict"}, status=409)
    except (
        ValueError,
        TypeError,
        ValidationError,
        RecursionError,
        KeyError,
        OverflowError,
    ):
        return JsonResponse({"state": "invalid"}, status=422)
