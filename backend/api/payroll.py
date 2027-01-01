from base64 import b64decode, b64encode
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from core.src.modules.payroll.application.commands import Conflict, text
from core.src.modules.payroll.infrastructure.ledger import execute
from core.src.modules.tenancy.infrastructure.scope import bind_branch
from core.src.modules.tenancy.models import Branch

from .catalog import authorize
from .floor import body
from .receipt import _process_logo


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables()
def payroll(
    request: HttpRequest, grant_id: UUID, branch: UUID, period: str
) -> JsonResponse:
    try:
        with transaction.atomic(durable=True):
            actor, grant, _ = authorize(request, grant_id, branch)
            if not grant.owner or grant.branch_id is not None:
                raise PermissionDenied
            bind_branch(grant.tenant_id, branch)
            place = Branch.objects.only("name", "timezone").get(
                pk=branch, tenant_id=grant.tenant_id
            )
            zone = ZoneInfo(place.timezone or "Africa/Cairo")
            today = timezone.localdate(timezone=zone)
            first = (
                today.replace(day=1)
                if period == "current"
                else date.fromisoformat(period + "-01")
            )
            if first > today or first.year < 2000:
                raise ValueError
            data = None
            key = None
            if request.method == "POST":
                key = UUID(request.headers.get("Idempotency-Key", ""))
                data = body(request, limit=350000)
                if data["action"] == "template" and data["logo"]:
                    raw = b64decode(text(data["logo"], 300000), validate=True)
                    data["logo"] = b64encode(_process_logo(raw)).decode()
            result = execute(
                grant.tenant_id,
                branch,
                place.name,
                actor,
                first,
                today,
                data,
                key,
                grant.tenant.name,
            )
            result["rollover"] = datetime.combine(
                today + timedelta(days=1), time.min, tzinfo=zone
            ).isoformat()
        return JsonResponse(result, json_dumps_params={"ensure_ascii": False})
    except (PermissionDenied, Branch.DoesNotExist):
        return JsonResponse({"state": "denied"}, status=403)
    except (IntegrityError, Conflict):
        return JsonResponse({"state": "conflict"}, status=409)
    except (ValueError, TypeError, RecursionError, KeyError, OverflowError):
        return JsonResponse({"state": "invalid"}, status=422)
