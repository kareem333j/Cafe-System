from uuid import uuid4

from django.db import models


class Scoped(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)

    class Meta:
        abstract = True


class Layout(Scoped):
    mode = models.CharField(max_length=8, default="fixed")
    version = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["branch"], name="one_layout_per_branch"),
            models.CheckConstraint(
                condition=models.Q(mode__in=["fixed", "shared"]), name="floor_modes"
            ),
        ]


class Area(Scoped):
    name = models.CharField(max_length=60)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["branch", "name"], name="floor_area_name"),
            models.UniqueConstraint(
                fields=["tenant", "branch", "id"], name="area_scope"
            ),
        ]


class DiningTable(Scoped):
    area = models.ForeignKey(Area, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "number"], name="floor_table_number"
            ),
            models.UniqueConstraint(
                fields=["tenant", "branch", "id"], name="table_scope"
            ),
        ]


class TableCode(Scoped):
    table = models.ForeignKey(DiningTable, on_delete=models.PROTECT, null=True)
    fingerprint = models.CharField(max_length=64, unique=True)
    revoked = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "table"],
                condition=models.Q(revoked=False),
                nulls_distinct=False,
                name="one_active_code",
            )
        ]


class Visit(Scoped):
    table = models.ForeignKey(DiningTable, on_delete=models.PROTECT)
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["table"],
                condition=models.Q(closed_at__isnull=True),
                name="one_active_visit",
            )
        ]


class FloorEvent(Scoped):
    actor_id = models.PositiveBigIntegerField()
    request_id = models.UUIDField()
    action = models.CharField(max_length=16)
    digest = models.CharField(max_length=64)
    version = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "actor_id", "request_id"], name="floor_once"
            )
        ]
