from uuid import uuid4

from django.db import models


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)
    employee = models.UUIDField(null=True)
    period = models.DateField()
    kind = models.CharField(max_length=12)
    revision = models.PositiveBigIntegerField()
    command = models.UUIDField()
    digest = models.CharField(max_length=64)
    actor = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    data = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["branch", "command"], name="hr_command"),
            models.UniqueConstraint(fields=["branch", "revision"], name="hr_revision"),
            models.UniqueConstraint(
                fields=["branch", "period"],
                condition=models.Q(kind="close"),
                name="hr_close",
            ),
            models.UniqueConstraint(
                fields=["branch", "period", "employee"],
                condition=models.Q(kind="payment"),
                name="hr_payment",
            ),
        ]
        indexes = [
            models.Index(fields=["branch", "period", "kind"], name="hr_period"),
            models.Index(
                fields=["branch", "kind", "employee", "-period", "-revision"],
                name="hr_profiles",
            ),
        ]
