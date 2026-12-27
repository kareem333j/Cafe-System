from django.db import models


class AccessDecision(models.Model):
    # A denied target need not exist. Store no request payload or credentials.
    tenant_id = models.UUIDField()
    user_id = models.PositiveBigIntegerField()
    branch_id = models.UUIDField()
    allowed = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)
