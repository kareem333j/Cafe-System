# Tables and visits

Managers select a QR mode. Customers scan a table code or choose an available table. Authorized staff close visits.

## Acceptance criteria

A table-specific code fixes the table. A shared code lists available tables only. Concurrent first orders must open at most one visit. Release the table only after successful checkout.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

[Design index](../../../../../docs/design/screens.json) — 20 frames.
