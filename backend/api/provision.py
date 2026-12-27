from uuid import UUID

from django.db import transaction

from core.src.modules.identity.infrastructure.management import (
    grant_owner,
    verify_provisioning,
)
from core.src.modules.tenancy.infrastructure.setup import provision


@transaction.atomic(durable=True)
def create_place(actor: int, owner: int, key: UUID, name: str) -> UUID:
    verify_provisioning(actor, owner)
    if provision(actor, owner, key, name):
        grant_owner(key, owner)
    return key
