from uuid import UUID

from ..models import Branch
from .scope import bind_branch


def lookup(tenant_id: UUID, branch_id: UUID) -> str | None:
    bind_branch(tenant_id, branch_id)
    branch = Branch.objects.filter(tenant_id=tenant_id, pk=branch_id).first()
    return branch.name if branch else None


def describe(tenant_id: UUID, branch_id: UUID) -> dict[str, str]:
    bind_branch(tenant_id, branch_id)
    branch = Branch.objects.select_related("tenant").get(
        tenant_id=tenant_id, pk=branch_id
    )
    return {
        "branch_id": str(branch.pk),
        "name": branch.name,
        "tenant": branch.tenant.name,
    }


def lock_catalog_branches(tenant: UUID, ids: set[UUID]) -> None:
    from django.core.exceptions import PermissionDenied

    for branch in sorted(ids):
        bind_branch(tenant, branch)
        if (
            not Branch.objects.select_for_update()
            .filter(tenant_id=tenant, pk=branch)
            .exists()
        ):
            raise PermissionDenied
