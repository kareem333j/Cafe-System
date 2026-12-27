from uuid import UUID

from django.db import connection


def bind_branch(tenant_id: UUID, branch_id: UUID) -> None:
    if not connection.in_atomic_block:
        raise RuntimeError("Branch scope requires a transaction")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('cafe.tenant', %s, true), set_config('cafe.branch', %s, true)",
            [str(tenant_id), str(branch_id)],
        )
