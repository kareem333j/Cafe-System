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
    archived = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    can_create_orders = models.BooleanField(default=False)
    can_search_history = models.BooleanField(default=False)
    can_collect = models.BooleanField(default=False)
    can_receive_orders = models.BooleanField(default=False)
    can_prepare_bar = models.BooleanField(default=False)
    can_prepare_kitchen = models.BooleanField(default=False)
    can_handoff = models.BooleanField(default=False)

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


class Customer(models.Model):
    name = models.CharField(max_length=100, default="")
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    lookup = models.CharField(max_length=64)
    encrypted_phone = models.BinaryField()
    password = models.CharField(max_length=255)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "lookup"], name="customer_per_place"
            )
        ]


class Challenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    device = models.CharField(max_length=64)
    lookup = models.CharField(max_length=64)
    encrypted_phone = models.BinaryField()
    password = models.CharField(max_length=255)
    proof = models.CharField(max_length=64)
    expires = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "device"], name="one_customer_challenge"
            )
        ]


class CustomerAction(models.Model):
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    request_id = models.UUIDField()
    device = models.CharField(max_length=64)
    action = models.CharField(max_length=10)
    result = models.CharField(max_length=24)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "request_id"], name="customer_request_once"
            )
        ]


class TeamAction(models.Model):
    access = models.ForeignKey(BranchAccess, on_delete=models.PROTECT)
    actor_id = models.PositiveBigIntegerField()
    key = models.UUIDField()
    digest = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["actor_id", "key"], name="team_action_once")
        ]
