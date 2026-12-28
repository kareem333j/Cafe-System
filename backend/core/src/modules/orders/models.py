from uuid import uuid4

from django.db import models


class Scoped(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Order(Scoped):
    visit = models.OneToOneField("floor.Visit", on_delete=models.PROTECT)
    customer = models.ForeignKey("identity.Customer", on_delete=models.PROTECT)
    request_id = models.UUIDField()
    selection = models.UUIDField()
    digest = models.CharField(max_length=64)
    table_number = models.PositiveIntegerField()
    edition = models.UUIDField()
    menu_version = models.PositiveIntegerField()
    lines = models.JSONField()
    breakdown = models.JSONField(default=dict)
    total = models.PositiveBigIntegerField()
    currency = models.CharField(max_length=3, default="EGP")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "customer", "request_id"], name="order_attempt"
            ),
            models.UniqueConstraint(
                fields=["tenant", "branch", "id"], name="order_scope"
            ),
        ]


class OrderEvent(Scoped):
    progress = models.JSONField(default=dict)
    order = models.ForeignKey(Order, on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    action = models.CharField(max_length=24)
    staff_id = models.PositiveBigIntegerField(null=True)
    request_id = models.UUIDField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "version"], name="order_transition"
            ),
            models.UniqueConstraint(
                fields=["branch", "staff_id", "request_id"], name="staff_order_once"
            ),
        ]
