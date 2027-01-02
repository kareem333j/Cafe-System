import json
import secrets
import ssl
from collections.abc import Callable
from datetime import timedelta
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from api.sync import MAX_BYTES, PATH, Peer
from core.src.modules.reporting.infrastructure.replication import (
    KINDS,
    Event,
    merge,
    page,
    review,
)
from core.src.modules.reporting.models import Journal, SyncCursor
from core.src.modules.tenancy.infrastructure.scope import bind_branch


class RemoteError(Exception):
    pass


def deliver(
    endpoint: str,
    key: str,
    body: Event,
    context: ssl.SSLContext | None = None,
    *,
    path: str = PATH,
) -> Event:
    url = urlsplit(endpoint)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.path not in ("", "/")
        or url.username is not None
        or url.query
        or url.fragment
        or not 43 <= len(key) <= 173
    ):
        raise ValueError
    client = HTTPSConnection(
        url.hostname,
        url.port,
        timeout=10 if path == PATH else 120,
        context=context or ssl.create_default_context(),
    )
    try:
        client.request(
            "POST",
            path,
            json.dumps(body, ensure_ascii=False).encode(),
            {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status != 200:
            raise RemoteError(
                {403: "denied", 409: "rewound"}.get(response.status, "retry")
            )
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError
        return result
    finally:
        client.close()


def cycle(peer: Peer, send: Callable[[Event], Event]) -> str:
    t, b = peer.tenant, peer.branch
    token = uuid4()
    with transaction.atomic(durable=True):
        bind_branch(t, b)
        now = timezone.now()
        if SyncCursor.objects.filter(
            tenant_id=t, branch_id=b, trial=peer.trial, due__gt=now
        ).exists():
            return "waiting"
        peer.lock()
        state, _ = SyncCursor.objects.select_for_update().get_or_create(
            tenant_id=t, branch_id=b, defaults=dict(trial=peer.trial, due=now)
        )
        if state.trial != peer.trial:
            raise PermissionDenied
        if state.due > now:
            return "waiting"
        state.lease = token
        state.due = now + timedelta(seconds=90)
        state.status = "sending"
        state.save()
        book = Journal.objects.filter(tenant_id=t, branch_id=b)
        outgoing, more = page(book, state.sent)
        body = dict(
            scope=peer.scope(),
            after=state.received,
            anchor=str(state.anchor) if state.anchor else None,
            batch=str(token),
            events=outgoing,
        )
    try:
        reply = send(body)
        rejected = reply["rejected"]
        if (
            reply["scope"] != peer.scope()
            or reply["batch"] != str(token)
            or type(reply["more"]) is not bool
            or not isinstance(rejected, dict)
            or not set(rejected) <= {e["id"] for e in outgoing}
            or any(
                v not in ("command", "identity", "void", "parent")
                for v in rejected.values()
            )
            or (reply["more"] and not reply["events"])
        ):
            raise ValueError
        with transaction.atomic(durable=True):
            actor, today = peer.lock()
            active = (
                SyncCursor.objects.select_for_update()
                .filter(tenant_id=t, branch_id=b, lease=token)
                .first()
            )
            if not active:
                return "expired"
            if outgoing:
                active.sent = outgoing[-1]["revision"]
            pending = (
                more or book.filter(kind__in=KINDS, revision__gt=active.sent).exists()
            )
            incoming = reply["events"]
            merge(t, b, actor, today, incoming, active.received)
            review(t, b, outgoing, rejected)
            if incoming:
                active.received = incoming[-1]["revision"]
                active.anchor = UUID(incoming[-1]["id"])
                if not pending:
                    active.sent = (
                        book.filter(kind__in=KINDS)
                        .order_by("-revision")
                        .values_list("revision", flat=True)
                        .first()
                        or 0
                    )
            active.lease = None
            active.success = timezone.now()
            active.failures = 0
            queued = pending or reply["more"]
            active.status = "queued" if queued else "idle"
            active.due = active.success + timedelta(
                seconds=0 if queued else 20 + secrets.randbelow(11)
            )
            active.save()
            return active.status
    except (
        OSError,
        HTTPException,
        ValueError,
        KeyError,
        TypeError,
        RemoteError,
        RecursionError,
        PermissionDenied,
    ) as exc:
        status = str(exc) if isinstance(exc, RemoteError) else "retry"
        with transaction.atomic(durable=True):
            bind_branch(t, b)
            delay = min(600, 5 * 2 ** min(state.failures, 7)) + secrets.randbelow(6)
            SyncCursor.objects.filter(tenant_id=t, branch_id=b, lease=token).update(
                lease=None,
                status=status,
                due=timezone.now() + timedelta(seconds=delay),
                failures=state.failures + 1,
            )
        return status
