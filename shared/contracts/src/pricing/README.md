# Customer cart preview

POST /api/v1/customer/quote/ with a [cart request](cart.ts), the current CSRF cookie and header, and the table selection nonce in X-Selection. Only a signed-in customer with a live table context can review the published branch menu.

Send the published version and 1–50 lines. Each line holds a product UUID, the exact size name (empty for a product without sizes), a map of extra names to positive counts within their published limits, and a quantity from 1 to 99. The combined quantity must not exceed 1,000. Keep notes in page memory. Do not send prices, branch IDs or notes.

A priced response includes the current version, EGP currency, line totals in request order and their sum in integer piastres. This is a read-only merchandise subtotal. It creates no visit or order, locks no price and excludes discounts, service and tax. When the owner has enabled branch intake, the response also includes a separate bill and a signed quote for [order confirmation](../orders/README.md). The server recalculates amounts at submission.

- 403 requires a valid session and selection.
- 409 changed requires a menu refresh and review of affected lines. Occupied requires a fresh table selection.
- 422 rejects malformed choices or quantities without a partial total.
- Retry a failed review using the same selection and lines. Do not cache responses.

Omit milk options to retain the original recipe. At most one available milk option may appear in the extras map with count one. Its delta applies per unit. Sugar and ordinary extras are independent.

Each group counts selected units per cup, including repeats. Both bounds are inclusive. Walk members in the published priority order, waiving up to the group's free count across selected units, including zero-price units. Charge the member price for each remaining unit. Tap order and JSON key order have no effect. Multiply the resulting unit price by cup quantity. Clients submit only the existing extras map. Unassigned extras keep their ordinary prices.

Conflicting choices invalidate the entire quote. A client may propose a repaired line after an edition change. Keep the original until confirmation. Never forward stale notes or options to a different product. Recheck prices on reconnect without automatically submitting.
