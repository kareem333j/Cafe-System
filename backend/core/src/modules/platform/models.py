from uuid import uuid4

from django.db import models


class ActivationTrial(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    issuer = models.PositiveBigIntegerField()
    request_id = models.UUIDField(unique=True)
    fingerprint = models.CharField(max_length=64, unique=True)
    plan = models.CharField(max_length=8)
    mode = models.CharField(max_length=8)
    created_at = models.DateTimeField(auto_now_add=True)
    device = models.CharField(max_length=130, default="")
    attempt = models.UUIDField(null=True)
    challenge = models.CharField(max_length=64, default="")
    expires = models.DateTimeField(null=True)
    activated = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    plan__in=["standard", "pro"],
                    mode__in=["online", "offline", "hybrid"],
                ),
                name="trial_package",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        attempt__isnull=True,
                        expires__isnull=True,
                        activated__isnull=True,
                        device="",
                        challenge="",
                    )
                    | (
                        models.Q(attempt__isnull=False, expires__isnull=False)
                        & ~models.Q(device="")
                        & ~models.Q(challenge="")
                        & (
                            models.Q(activated__isnull=True)
                            | models.Q(activated__lt=models.F("expires"))
                        )
                    )
                ),
                name="trial_state",
            ),
        ]


class TrialEvent(models.Model):
    trial = models.ForeignKey(ActivationTrial, on_delete=models.PROTECT)
    action = models.CharField(max_length=12)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["trial", "action"], name="trial_transition"
            ),
            models.CheckConstraint(
                condition=models.Q(action__in=["issued", "reserved", "activated"]),
                name="trial_action",
            ),
        ]
