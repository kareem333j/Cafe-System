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


class Subscription(models.Model):
    trial = models.OneToOneField(
        ActivationTrial, primary_key=True, on_delete=models.PROTECT
    )
    owner = models.OneToOneField("auth.User", on_delete=models.PROTECT)
    invite_digest = models.CharField(max_length=64, default="")
    invite_expires = models.DateTimeField()
    version = models.PositiveIntegerField(default=1)

    class Meta:
        permissions = [("manage_subscriptions", "Manage Custom Cafe subscriptions")]


class SubscriptionEvent(models.Model):
    account = models.ForeignKey(Subscription, on_delete=models.PROTECT)
    operator = models.PositiveBigIntegerField()
    request_id = models.UUIDField(unique=True)
    action = models.CharField(max_length=12)
    digest = models.CharField(max_length=64)
    reason = models.CharField(max_length=200)
    version = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account", "version"], name="subscription_revision"
            )
        ]


class PricePublication(models.Model):
    version = models.PositiveBigIntegerField(primary_key=True)
    operator = models.PositiveBigIntegerField()
    request_id = models.UUIDField(unique=True)
    digest = models.CharField(max_length=64)
    standard = models.PositiveBigIntegerField(null=True)
    pro = models.PositiveBigIntegerField(null=True)
    currency = models.CharField(max_length=3)
    period = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)


class HybridTransfer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    trial = models.UUIDField()
    grant = models.UUIDField()
    receiver = models.BooleanField(default=False)
    phase = models.CharField(max_length=20, default="offered")
    approved_by = models.PositiveBigIntegerField(null=True)
    approved_at = models.DateTimeField(null=True)
    seen = models.DateTimeField()
    total = models.PositiveIntegerField(default=0)
    position = models.PositiveIntegerField(default=0)
    finished = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "trial", "receiver"], name="one_initial_upload"
            )
        ]


class HybridPart(models.Model):
    transfer = models.ForeignKey(HybridTransfer, on_delete=models.CASCADE)
    number = models.PositiveIntegerField()
    content = models.BinaryField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["transfer", "number"], name="initial_upload_part"
            )
        ]
