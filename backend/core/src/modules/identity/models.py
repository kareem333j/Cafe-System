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
