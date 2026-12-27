from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ReadBranch:
    authorize: Callable[[int, UUID, UUID], bool]
    lookup: Callable[[UUID, UUID], str | None]
    audit: Callable[[int, UUID, UUID, bool], None]

    def __call__(
        self, user_id: int, tenant_id: UUID, branch_id: UUID
    ) -> dict[str, str] | None:
        name = None
        if self.authorize(user_id, tenant_id, branch_id):
            name = self.lookup(tenant_id, branch_id)
        self.audit(user_id, tenant_id, branch_id, name is not None)
        if name is None:
            return None
        return {"id": str(branch_id), "name": name}
