# Payments and refunds

Cashiers record payments and refunds against a check.

## Acceptance criteria

Retry a payment without charging twice. Record corrections as reversing entries and preserve the original transaction.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

[Design index](../../../../../docs/design/screens.json) — 2 frames.
