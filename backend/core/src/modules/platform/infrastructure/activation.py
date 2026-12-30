from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from hashlib import sha256
from secrets import token_hex, token_urlsafe
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from ..domain.activation import parse
from ..models import ActivationTrial, TrialEvent


def fingerprint(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


@sensitive_variables()
@transaction.atomic
def issue(actor: int, tenant: UUID, request_id: UUID, plan: str, mode: str) -> str:
    user = User.objects.select_for_update().filter(pk=actor, is_active=True).first()
    if not user or not user.has_perm("platform.add_activationtrial"):
        raise PermissionDenied
    if (
        plan not in ("standard", "pro")
        or mode not in ("online", "offline", "hybrid")
        or request_id.version != 4
    ):
        raise ValueError
    token = "CCT1-" + token_urlsafe(32)
    try:
        trial = ActivationTrial.objects.create(
            tenant_id=tenant,
            issuer=actor,
            request_id=request_id,
            fingerprint=fingerprint(token),
            plan=plan,
            mode=mode,
        )
    except IntegrityError as exc:
        if getattr(exc.__cause__, "sqlstate", None) != "23505":
            raise
        raise ValueError from exc
    TrialEvent.objects.create(trial=trial, action="issued")
    return token


@sensitive_variables()
def claim(
    data: Mapping[str, object], clock: Callable[[], datetime] = timezone.now
) -> dict[str, str]:
    try:
        proof = parse(data)
        key = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), bytes.fromhex(proof.public)
        )
        key.verify(proof.signature, proof.message, ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError) as exc:
        raise PermissionDenied from exc
    with transaction.atomic(durable=True):
        trial = (
            ActivationTrial.objects.select_related("tenant")
            .select_for_update(of=("self",))
            .filter(fingerprint=fingerprint(proof.token), tenant__suspended=False)
            .first()
        )
        now = clock()
        if not trial or not proof.permitted(
            trial.device,
            trial.attempt,
            trial.challenge,
            trial.expires,
            trial.activated is not None,
            now,
        ):
            raise PermissionDenied
        if trial.attempt is None:
            trial.attempt = proof.attempt
            trial.device = proof.public
            trial.challenge = token_hex(32)
            trial.expires = now + timedelta(minutes=10)
            trial.save(update_fields=["attempt", "device", "challenge", "expires"])
            TrialEvent.objects.create(trial=trial, action="reserved")
        if proof.challenge and trial.activated is None:
            trial.activated = now
            trial.save(update_fields=["activated"])
            TrialEvent.objects.create(trial=trial, action="activated")
        if trial.activated is not None:
            return dict(
                state="active",
                receipt=str(trial.pk),
                plan=trial.tenant.plan or trial.plan,
                mode=trial.mode,
            )
        return dict(state="reserved", challenge=trial.challenge)
