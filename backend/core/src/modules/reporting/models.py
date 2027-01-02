from uuid import uuid4

from django.db import models


class Journal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)
    actor = models.PositiveBigIntegerField()
    command = models.UUIDField()
    digest = models.CharField(max_length=64)
    revision = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=16)
    day = models.DateField()
    data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "command"], name="partner_command"
            ),
            models.UniqueConstraint(
                fields=["branch", "revision"], name="partner_revision"
            ),
        ]
        indexes = [
            models.Index(fields=["branch", "day", "kind"], name="partner_period"),
            models.Index(
                fields=["branch", "kind", "-day", "-revision"], name="partner_policy"
            ),
        ]


class SyncCursor(models.Model):
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.OneToOneField(
        "tenancy.Branch", primary_key=True, on_delete=models.PROTECT
    )
    trial = models.UUIDField()
    sent = models.PositiveBigIntegerField(default=0)
    received = models.PositiveBigIntegerField(default=0)
    anchor = models.UUIDField(null=True)
    lease = models.UUIDField(null=True)
    due = models.DateTimeField()
    success = models.DateTimeField(null=True)
    failures = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=16, default="queued")


class SyncReview(models.Model):
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)
    event = models.UUIDField()
    reason = models.CharField(max_length=24)
    incoming = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "event"], name="sync_review_event"
            )
        ]
