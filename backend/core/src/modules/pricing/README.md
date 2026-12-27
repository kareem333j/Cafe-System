# Pricing

The server computes each item price from its branch, variant and selected options.

## Acceptance criteria

Use integer minor units. Detect a price change and request confirmation before completing the sale.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

[Design index](../../../../../docs/design/screens.json) — 2 frames.
