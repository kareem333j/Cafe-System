from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import connection


def bind_branch(tenant_id: UUID, branch_id: UUID) -> None:
    if not connection.in_atomic_block:
        raise RuntimeError("Branch scope requires a transaction")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('cafe.tenant', %s, true), set_config('cafe.branch', %s, true) WHERE NOT EXISTS (SELECT 1 FROM tenancy_tenant WHERE id=%s AND suspended)",
            [str(tenant_id), str(branch_id), tenant_id],
        )
        if not cursor.fetchone():
            raise PermissionDenied
