# Menu and customization

Each branch owns its categories, products, options and prices. An authorized manager can copy one product within a tenant. The destination reuses a category with the same name or creates its own. Later changes stay local. There is no stock lookup or fulfillment fallback.

The management API requires an authenticated MFA session. Django rechecks active grants on each request and locks both branches in UUID order for a copy. PostgreSQL enforces branch scope and category membership. Each write records a version and a retry receipt in the same transaction. The customer preview and price check are management tools. Public ordering is pending.

## Acceptance criteria

Use two branches with different availability. Check that the entire product stays visible on a slow connection.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

[Design index](../../../../../docs/design/screens.json) — 46 frames.
