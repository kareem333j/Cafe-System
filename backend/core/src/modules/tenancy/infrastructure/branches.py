from uuid import UUID

from ..models import Branch
from .scope import bind_branch


def lookup(tenant_id: UUID, branch_id: UUID) -> str | None:
    bind_branch(tenant_id, branch_id)
    branch = Branch.objects.filter(tenant_id=tenant_id, pk=branch_id).first()
    return branch.name if branch else None
