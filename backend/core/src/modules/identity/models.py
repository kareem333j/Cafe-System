import uuid

from django.conf import settings
from django.db import models


class BranchAccess(models.Model):
    """One staff membership per branch. The database enforces the tenant pair."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)
    active = models.BooleanField(default=True)
    can_read = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "tenant", "branch"], name="staff_branch_membership"
            )
        ]


class LoginWindow(models.Model):
    bucket = models.PositiveIntegerField(primary_key=True)
    started = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)


class ManagementGrant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", null=True, on_delete=models.PROTECT)
    owner = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(owner=True, branch__isnull=True)
                | models.Q(owner=False, branch__isnull=False),
                name="explicit_management_scope",
            ),
            models.UniqueConstraint(
                fields=["user", "tenant", "branch"],
                nulls_distinct=False,
                name="management_grant_scope",
            ),
        ]
