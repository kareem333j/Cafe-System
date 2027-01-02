import json
import os
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from core.src.modules.identity.infrastructure.management import live_grant
from core.src.modules.platform.models import (
    ActivationTrial,
    HybridTransfer,
    SubscriptionEvent,
)
from core.src.modules.reporting.infrastructure.replication import Event, merge, page
from core.src.modules.reporting.models import Journal
from core.src.modules.tenancy.infrastructure.branches import lock_catalog_branches
from core.src.modules.tenancy.models import Branch

from .sales import business_day

MAX_BYTES = 262144
PATH = "/api/v1/platform/expense-sync/"


@dataclass(frozen=True)
class Peer:
    tenant: UUID
    branch: UUID
    trial: UUID
    grant: UUID

    @classmethod
    def load(cls, config: Event) -> "Peer":
        return cls(
            *(UUID(str(config[k])) for k in ("tenant", "branch", "trial", "grant"))
        )

    def scope(self) -> Event:
        return dict(
            version=1,
            tenant=str(self.tenant),
            branch=str(self.branch),
            trial=str(self.trial),
        )

    def lock(self) -> tuple[int, date]:
        grant = live_grant(self.grant)
        if not grant or not grant.owner or grant.tenant_id != self.tenant:
            raise PermissionDenied
        lock_catalog_branches(self.tenant, {self.branch})
        place = Branch.objects.only("timezone", "day_start").get(
            pk=self.branch, tenant_id=self.tenant
        )
        return grant.user_id, business_day(place).date()


@transaction.atomic(durable=True)
def exchange(peer: Peer, body: Event) -> JsonResponse:
    if not isinstance(body, dict) or body["scope"] != peer.scope():
        raise PermissionDenied
    if not ActivationTrial.objects.filter(
        pk=peer.trial,
        tenant_id=peer.tenant,
        mode="hybrid",
        activated__isnull=False,
        tenant__suspended=False,
    ).exists():
        raise PermissionDenied
    if (
        SubscriptionEvent.objects.filter(
            account_id=peer.trial, action="hybrid"
        ).exists()
        and not HybridTransfer.objects.filter(
            trial=peer.trial,
            tenant_id=peer.tenant,
            receiver=True,
            finished__isnull=False,
        ).exists()
    ):
        raise PermissionDenied
    actor, today = peer.lock()
    after = body["after"]
    if type(after) is not int or not 0 <= after < 2**63:
        raise ValueError
    book = Journal.objects.filter(tenant_id=peer.tenant, branch_id=peer.branch)
    if after and not book.filter(revision=after, pk=UUID(str(body["anchor"]))).exists():
        return JsonResponse({"state": "rewound"}, status=409)
    rejected = merge(peer.tenant, peer.branch, actor, today, body["events"])
    events, more = page(book, after)
    return JsonResponse(
        dict(
            scope=peer.scope(),
            batch=str(UUID(str(body["batch"]))),
            rejected=rejected,
            events=events,
            more=more,
        ),
        json_dumps_params={"ensure_ascii": False},
    )


# Dedicated machine credential only. Session cookies never authorize replication.
@csrf_exempt
@never_cache
@require_POST
@sensitive_variables()
def expense_sync(request: HttpRequest) -> JsonResponse:
    denied = JsonResponse({"state": "denied"}, status=403)
    auth = request.headers.get("Authorization", "")
    if (
        not request.is_secure()
        or request.COOKIES
        or request.headers.get("Origin")
        or request.content_type != "application/json"
        or not auth.startswith("Bearer ")
        or not 50 <= len(auth) <= 180
    ):
        return denied
    try:
        digest = sha256(auth[7:].encode()).hexdigest()
        config = json.loads(os.getenv("CAFE_SYNC_PEERS", "{}")).get(digest)
        if not config:
            return denied
        peer = Peer.load(config)
        raw = request.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return denied
        return exchange(peer, json.loads(raw))
    except (
        PermissionDenied,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        IntegrityError,
        AttributeError,
    ):
        return denied
