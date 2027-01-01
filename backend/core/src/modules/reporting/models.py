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
