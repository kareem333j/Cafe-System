from uuid import uuid4

from django.db import models


class LocalRow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    branch = models.ForeignKey("tenancy.Branch", on_delete=models.PROTECT)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True


class Category(LocalRow):
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "name"], name="category_branch_name"
            ),
            models.UniqueConstraint(
                fields=["tenant", "branch", "id"], name="category_scope"
            ),
        ]


class Product(LocalRow):
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    details = models.JSONField()

    class Meta:
        indexes = [models.Index(fields=["branch", "category"], name="menu_items")]


class CatalogEvent(LocalRow):
    actor_id = models.PositiveBigIntegerField()
    request_id = models.UUIDField()
    digest = models.CharField(max_length=64)
    action = models.CharField(max_length=20)
    target = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "branch", "actor_id", "request_id"],
                name="local_menu_retry",
            )
        ]


class Photo(LocalRow):
    grant_id = models.UUIDField()
    digest = models.CharField(max_length=64)
    original = models.BinaryField()
    status = models.CharField(max_length=16, default="queued")
    lease = models.DateTimeField(null=True)
    manifest = models.JSONField(default=dict)
    bundle = models.BinaryField(default=bytes)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "branch", "digest"], name="branch_photo_digest"
            )
        ]


class MenuRelease(LocalRow):
    snapshot = models.JSONField()
    restored_from = models.PositiveIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "branch", "version"], name="branch_menu_edition"
            )
        ]
