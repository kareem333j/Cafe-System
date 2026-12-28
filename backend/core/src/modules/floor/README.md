# Tables and visits

Managers select a QR mode. Customers scan a table code or choose an available table. Authorized staff close visits.

## Acceptance criteria

A table-specific code fixes the table. A shared code lists available tables only. Concurrent first orders must open at most one visit. Release the table only after successful checkout.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

[Design index](../../../../../docs/design/screens.json) — 20 frames.

## Implementation status

The floor module manages areas, numbered batches, QR issuance, revocation and temporary selection. A branch has one mode, initially fixed. An active Visit removes its table from availability. Tests create and close fixture visits directly. Saving the first order opens a visit in the same transaction. Authorized checkout remains pending. Neither scanning nor selecting opens a visit.

Always configure a persistent private DJANGO_SECRET_KEY and a trusted HTTPS host before printing real labels. The loopback preview uses an ephemeral signing key by default. A key change invalidates existing codes. Replace invalid labels before use. See the [decision record](../../../../../docs/adr/0011-floor.md).
