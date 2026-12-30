# Branch menu API

[TypeScript definitions](menu.ts) cover the management endpoint at `/api/v1/management/{grant}/catalog/{branch}/`. The server requires an active management session for that scope. GET returns a branch snapshot. GET with `?view=customer` omits hidden items and empty categories. Only available items are orderable. Sold-out and unavailable items keep their distinct labels.

POST accepts one JSON command with CSRF and a UUID Idempotency-Key header. Repeat uncertain writes with the same payload and key. Successful writes return the target id and version.

- category and product create records or update by id and version.
- state changes visibility and availability by product id and version.
- copy targets the receiving branch and requires source branch, source product id, source version and changes. Use an empty object for an exact copy. Arrays replace entire option lists.
- quote returns price and currency for one item. Prices are integer EGP piastres. A selected size replaces the base price. Use an empty size string only for products without sizes. Extras map option names to positive counts within local limits. A quote creates no order.
- Optional `groups` contain a unique name, integer `minimum` (0 to maximum), `maximum` (1 to 99), `free` (0 to maximum), and an ordered nonempty `members` list of ordinary extra names. A name may belong to one group only. Milk and sugar choices are excluded. Available member limits must cover the minimum. Empty groups array clears these rules when copying. No cross-item or branch references.
- Optional conflicts lists unordered pairs of distinct extra names on the same item. Reject unknown and repeated pairs, including reversed duplicates. At least one recipe must satisfy required groups and sugar. Validation rejects unresolved searches after 4096 states. Clear the rules with an empty list.
- A milk substitution uses `group: "milk"`, limit one, and a nonnegative per-unit surcharge in piastres. The product and every substitution require their own complete `allergens` statement (1 to 250 printable characters). Include unchanged allergens. Existing ungrouped extras are never inferred to be substitutions.
- A product may opt into a required sugar choice by setting `group: "sugar"` on its sugar extras. Each must have zero price and limit one. At least one must be available. Submit exactly one available name at count one in the extras map. Ungrouped extras remain optional. Names must be unique across the entire item. Existing products without the group are unchanged.

Errors use 400 for invalid data, 403 for denied access, 404 for a missing resource and 409 for conflicting versions, retries or availability.

## Private media

Append photos/ to the authenticated branch endpoint. POST a multipart photo with CSRF and an Idempotency-Key UUID. Retry a lost response with the original key. A new key allows retry after processing failure. GET photos/{id}/ returns PhotoReview with queued, working, failed or ready status. Ready responses contain pixel dimensions and a map of generated file names to sizes in bytes, dimensions and budget flags. GET photos/{id}/{file}/ serves only listed variants under the same grant. These responses are private and not cacheable.

Store a ready reference in the product image field as a canonical UUID followed by a colon and full or cut. The cut choice exists only for eligible images. Copying an item replaces the reference with a destination-local UUID. Original uploads are excluded from the copy.

## Branch editions

Append the following paths to the management endpoint. All operations require a live management grant and session. There is no public menu route here.

- GET releases/ returns ReleaseReview with the current menu, draft candidate, history, current version and a server-generated revision. A version of zero means nothing has been activated.
- GET releases/{id}/ compares a previous edition from this branch with the current edition.
- POST releases/ accepts ReleaseCommand with the reviewed revision, expected current version, kind and source. Use publish with a null source for the draft or restore with an earlier edition UUID. Send CSRF and a fresh UUID Idempotency-Key. Reuse the exact key and body after a lost response. The result is a ReleaseReceipt. A stale review or identical candidate returns 409. Review again before another attempt.
- GET published/ returns PublishedMenu or 404 before first publication. POST published/ accepts PublishedQuote and returns PublishedPrice. The version here identifies the active menu, not the product. Prices use integer EGP piastres. No order is placed.

Draft previews and draft quotes stay separate. Live product availability overrides edition history. Hidden products and empty categories are omitted from published reads. Unavailable and sold-out products cannot be priced for ordering.

## Saved choices

GET /api/v1/customer/favorites/ requires an active customer, an available selected table and X-Selection. It returns menuVersion and items scoped to that customer and branch. Each item includes id, version, current state, notify and selection (size and extras). A null selection records removal and retains the revision for the next save. Hidden products are omitted.

POST to the same endpoint requires CSRF and a UUID Idempotency-Key. Send id and the last favorite version (0 for a new product) with exactly one of these changes.

- Supply menuVersion, size and extras for a recipe validated against the current published menu.
- Supply remove set to true to remove the saved recipe.
- Supply notify as a boolean for an in-app availability reminder. It can only be enabled while the product is unavailable.

The result contains the committed version. Retry an uncertain request with the same payload and key. A stale revision, changed key payload or unavailable recipe returns 409. The server accepts no notes, prices or quantities in this resource. Adding an item to a basket and placing an order remain separate actions.
