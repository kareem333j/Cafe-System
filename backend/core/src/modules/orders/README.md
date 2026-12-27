# Cart and orders

Customers review and submit orders. Cashiers accept them and track delivery.

## Acceptance criteria

Retry after a network interruption without duplicating an order. A customer must not see another guest’s order at the same table.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

[Design index](../../../../../docs/design/screens.json) — 70 frames.
