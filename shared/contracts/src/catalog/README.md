# Branch menu API

[TypeScript definitions](menu.ts) cover the management endpoint at `/api/v1/management/{grant}/catalog/{branch}/`. The server requires an active MFA session for that scope. GET returns a branch snapshot. GET with `?view=customer` omits hidden items and empty categories. Only available items are orderable. Sold-out and unavailable items keep their distinct labels.

POST accepts one JSON command with CSRF and a UUID Idempotency-Key header. Repeat uncertain writes with the same payload and key. Successful writes return the target id and version.

- category and product create records or update by id and version.
- state changes visibility and availability by product id and version.
- copy targets the receiving branch and requires source branch, source product id, source version and changes. Use an empty object for an exact copy. Arrays replace entire option lists.
- quote returns price and currency for one item. Prices are integer EGP piastres. A selected size replaces the base price. Use an empty size string only for products without sizes. Extras map option names to positive counts within local limits. A quote creates no order.

Errors use 400 for invalid data, 403 for denied access, 404 for a missing resource and 409 for conflicting versions, retries or availability.
