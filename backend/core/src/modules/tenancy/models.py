import uuid

from django.db import models


class Tenant(models.Model):
    plan = models.CharField(max_length=8, default="")
    suspended = models.BooleanField(default=False)
    pro_pending = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(plan="standard")
                | models.Q(plan="pro", pro_pending=False)
                | models.Q(plan="", pro_pending=False, suspended=False),
                name="tenant_entitlements",
            )
        ]

    version = models.PositiveIntegerField(default=1)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)


class Branch(models.Model):
    order_policy = models.JSONField(default=dict)
    receipt_template = models.JSONField(default=dict)
    receipt_logo = models.BinaryField(default=bytes)
    receipt_version = models.PositiveIntegerField(default=0)
    version = models.PositiveIntegerField(default=1)
    address = models.CharField(max_length=300, default="")
    timezone = models.CharField(max_length=64, default="")
    opens = models.TimeField(null=True)
    closes = models.TimeField(null=True)
    day_start = models.TimeField(null=True)
    closed_dates = models.JSONField(default=list)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    name = models.CharField(max_length=160)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "id"], name="branch_tenant_key")
        ]


class SetupEvent(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True)
    actor_id = models.PositiveBigIntegerField()
    grant_id = models.UUIDField()
    key = models.UUIDField()
    digest = models.CharField(max_length=64)
    action = models.CharField(max_length=32)
    version = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["grant_id", "actor_id", "key"], name="setup_request"
            )
        ]


class MenuSite(models.Model):
    tenant = models.OneToOneField(Tenant, primary_key=True, on_delete=models.PROTECT)
    slug = models.CharField(max_length=48, unique=True)


class MenuLink(models.Model):
    site = models.ForeignKey(MenuSite, on_delete=models.PROTECT)
    branch = models.OneToOneField(Branch, primary_key=True, on_delete=models.PROTECT)
    slug = models.CharField(max_length=48)
    enabled = models.BooleanField(default=False)
    version = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["site", "slug"], name="menu_branch_slug")
        ]
