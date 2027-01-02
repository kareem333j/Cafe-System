import json
from hashlib import sha256
from uuid import UUID, uuid4

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest
from django.views.decorators.debug import sensitive_variables

from core.src.modules.identity.infrastructure.management import (
    activate_owner,
    grant_owner,
    new_owner,
)
from core.src.modules.identity.infrastructure.sessions import lock_live_session
from core.src.modules.platform.infrastructure.activation import issue
from core.src.modules.platform.infrastructure.prices import prices, publish
from core.src.modules.platform.infrastructure.subscriptions import (
    dashboard,
    enroll,
    invitation,
    operator,
    record,
    redeem,
    replay,
    revise,
    upgrade_hybrid,
)
from core.src.modules.tenancy.infrastructure.setup import (
    Conflict,
    provision,
    start_subscription,
    subscription_change,
)


@transaction.atomic(durable=True)
@sensitive_variables()
def setup_password(username: str, code: str, password: str, confirm: str) -> None:
    if password != confirm:
        raise ValueError
    activate_owner(redeem(username, code), password)


@transaction.atomic(durable=True)
@sensitive_variables()
def process(request: HttpRequest) -> dict[str, object]:
    if not lock_live_session(request.session.session_key):
        raise PermissionDenied
    session = request.session
    data = request.POST.dict()
    data.pop("csrfmiddlewaretoken", None)
    action = data.get("action", "")
    actor = operator(
        session["seller"],
        session["seller_device"],
        session["seller_hash"],
        action == "issue",
    )
    if request.method == "GET":
        return dict(
            pricing=prices(),
            price_key=str(uuid4()),
            **dashboard(
                request.GET.get("q", "").strip()[:80],
                max(1, min(10000, int(request.GET.get("page", "1")))),
            ),
        )
    key = UUID(data.pop("key"))
    if key.version != 4:
        raise ValueError
    digest = sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    if replay(actor.pk, key, digest):
        return {}
    if action == "prices":
        publish(actor.pk, key, digest, data)
        return {}
    if action == "issue":
        if set(data) != {"action", "name", "username", "plan", "mode"}:
            raise ValueError
        tenant = uuid4()
        owner = new_owner(data["username"].strip().lower())
        if not provision(actor.pk, owner, tenant, data["name"]):
            raise Conflict
        start_subscription(tenant, data["plan"])
        grant_owner(tenant, owner)
        token = issue(actor.pk, tenant, key, data["plan"], data["mode"])
        account = enroll(key, owner)
        code = invitation(account)
        record(account, actor.pk, key, action, digest, "")
        return dict(
            token=token, code=code, name=data["name"], username=account.owner.username
        )
    if set(data) != {"action", "tenant", "version", "confirm", "reason"}:
        raise ValueError
    reason = data["reason"].strip()
    if not reason or len(reason) > 200 or not reason.isprintable():
        raise ValueError
    tenant = UUID(data["tenant"])
    account = revise(tenant, int(data["version"]))
    subscription_change(tenant, action, data["confirm"])
    if action == "hybrid":
        upgrade_hybrid(account)
    result: dict[str, object] = {}
    if action == "invite":
        result = dict(
            code=invitation(account),
            name=data["confirm"],
            username=account.owner.username,
        )
    else:
        account.save(update_fields=["version"])
    record(account, actor.pk, key, action, digest, reason)
    return result
