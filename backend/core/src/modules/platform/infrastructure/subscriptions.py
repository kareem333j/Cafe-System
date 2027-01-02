import secrets
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.utils import timezone

from ..models import ActivationTrial, HybridTransfer, Subscription, SubscriptionEvent
from .activation import fingerprint


def operator(
    uid: int, device: int | None, signature: str, issuing: bool = False
) -> User:
    from django.apps import apps

    user = User.objects.select_for_update().filter(pk=uid, is_active=True).first()
    if (
        not user
        or not user.has_perm("platform.manage_subscriptions")
        or not secrets.compare_digest(signature, user.get_session_auth_hash())
    ):
        raise PermissionDenied
    if issuing and not user.has_perm("platform.add_activationtrial"):
        raise PermissionDenied
    if not settings.PLATFORM_MFA:
        return user
    if device is None:
        raise PermissionDenied
    otp = apps.get_model("otp_totp", "TOTPDevice")
    if not otp.objects.filter(pk=device, user_id=uid, confirmed=True).exists():
        raise PermissionDenied
    return user


def replay(actor: int, key: UUID, digest: str) -> bool:
    prior = SubscriptionEvent.objects.filter(request_id=key).first()
    if not prior:
        return False
    if (
        prior.operator != actor
        or digest != prior.digest
        or prior.action in ("issue", "invite")
    ):
        raise FileExistsError
    return True


def record(
    account: Subscription, actor: int, key: UUID, action: str, digest: str, reason: str
) -> None:
    SubscriptionEvent.objects.create(
        account=account,
        operator=actor,
        request_id=key,
        action=action,
        digest=digest,
        reason=reason,
        version=account.version,
    )


def enroll(key: UUID, owner: int) -> Subscription:
    trial = ActivationTrial.objects.get(request_id=key)
    return Subscription(trial=trial, owner_id=owner, version=1)


def invitation(account: Subscription) -> str:
    if account.pk and account.owner.has_usable_password():
        raise ValueError
    code = secrets.token_urlsafe(32)
    account.invite_digest = fingerprint(code)
    account.invite_expires = timezone.now() + timedelta(hours=24)
    account.save()
    return code


def redeem(username: str, code: str) -> int:
    if len(code) != 43 or not code.isascii():
        raise ValueError
    account = (
        Subscription.objects.select_for_update(of=("self",))
        .filter(
            owner__username=username,
            invite_digest=fingerprint(code),
            invite_expires__gt=timezone.now(),
            trial__tenant__suspended=False,
        )
        .first()
    )
    if not account:
        raise ValueError
    account.invite_digest = ""
    account.save(update_fields=["invite_digest"])
    return account.owner_id


def revise(tenant: UUID, version: int) -> Subscription:
    account = (
        Subscription.objects.select_for_update(of=("self",))
        .filter(trial__tenant_id=tenant)
        .first()
    )
    if not account or account.version != version:
        raise FileExistsError
    account.version += 1
    return account


def dashboard(query: str, page: int) -> dict[str, object]:
    rows = Subscription.objects.select_related("trial__tenant", "owner")
    stats = rows.aggregate(
        total=Count("pk"),
        active=Count(
            "pk",
            filter=Q(trial__activated__isnull=False, trial__tenant__suspended=False),
        ),
        paused=Count("pk", filter=Q(trial__tenant__suspended=True)),
        pro=Count("pk", filter=Q(trial__tenant__plan="pro")),
    )
    if query:
        rows = rows.filter(
            Q(owner__username__icontains=query)
            | Q(trial__tenant__name__icontains=query)
        )
    start = (page - 1) * 20
    uploads = HybridTransfer.objects.filter(
        trial=OuterRef("pk"), tenant_id=OuterRef("trial__tenant_id"), receiver=True
    )
    rows = rows.annotate(
        upgraded=Exists(
            SubscriptionEvent.objects.filter(account_id=OuterRef("pk"), action="hybrid")
        ),
        uploaded=Subquery(uploads.values("position")[:1]),
        parts=Subquery(uploads.values("total")[:1]),
        completed=Subquery(uploads.values("finished")[:1]),
    )
    result = list(rows.order_by("-trial__created_at", "pk")[start : start + 21])
    return dict(
        accounts=result[:20],
        stats=stats,
        query=query,
        page=page,
        next=page + 1 if len(result) > 20 else None,
        prev=page - 1,
        now=timezone.now(),
        events=SubscriptionEvent.objects.select_related(
            "account__trial__tenant"
        ).order_by("-id")[:6],
    )


def upgrade_hybrid(account: Subscription) -> None:
    if not ActivationTrial.objects.filter(pk=account.trial_id, mode="offline").update(
        mode="hybrid"
    ):
        raise FileExistsError
