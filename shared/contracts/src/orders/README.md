# Order entry and cashier queue

The [contracts](entry.ts) cover the first order at a table, cashier acceptance and [preparation through delivery](../preparation/README.md). Use cookie sessions, CSRF on POST, and no-store responses. Never log request bodies, notes or signing tokens.

## Customer

Review the [cart](../pricing/README.md) first. When the branch has an enabled policy the server also returns a bill and a signed quote valid for five minutes. A quote is tied to the authenticated customer, table selection, branch revision, menu version and line choices. A review never opens a visit.

POST /api/v1/customer/orders/ with X-Selection, a new UUID Idempotency-Key, and a Submission. Pass the reviewed cart, quote and one note per line, using an empty string for no note. Each note may contain up to 250 printable Unicode code points when the item allows notes. Only an empty string is accepted otherwise. Never send computed amounts. The server rechecks the session, active code, table, hours, policy, prices and availability. A successful response contains a saved Ticket. Use the same key and body after an uncertain response. GET on the same path with the same key retrieves the current state in the same account and selection context, including after the table becomes occupied.

A changed quote, closed branch, disabled policy, occupied table or conflicting retry returns 409. Invalid input returns 422. Refresh the review when terms change. A 403 requires valid authorization. A 404 on lookup means the attempt was not found in the current scope.

## Cashier

GET /api/v1/staff/{branch}/orders/ returns up to 50 pending tickets, oldest first. Select the branch first. The operator must have active read and receive permissions for the selected tenant and branch. POST the ticket id and version 1 with a UUID Idempotency-Key to accept it. Retrying the same acceptance is safe. Conflicting transitions return 409. Polling reads committed events. Acceptance leaves the visit open and does not collect payment.

The server records the selected substitution name in optional line field `milk` and freezes the effective full statement in `details.allergens`. Clients submit only the extra name and count for this choice.

## Branch history

GET /api/v1/customer/history/ requires the live customer cookie, an available selected table and its X-Selection nonce. The server derives the account, tenant and branch. Each page returns OrderHistory with up to ten summaries, newest first. Pass the returned before UUID as the only query parameter to continue. Null ends pagination. A cursor outside the filtered account and branch is invalid. Summaries exclude notes, contact details, request keys and full menu snapshots.

Repeat one reviewed unit or review a completed order at its original quantities against the current menu. Never copy notes or submit automatically. If any line is no longer valid, reject the whole batch and offer individual review. The server still prices and validates the resulting basket.

GET /api/v1/customer/orders/{target}/menu/ returns the current published menu for browsing during an open visit. Append {edition}/{item}/{width}.{fmt}/ for a menu rendition or lines/{index}/ for the ordered line's 160px WebP. All require the live session, customer, branch, selection, active code and open order. Missing renditions return 404 and invalid scope returns 403. This grants no ordering capability.


## Counter, service and reporting

Use same-origin session cookies, the current CSRF token on POST and a UUID Idempotency-Key for mutations. Keep the key stable across identical retries. Never cache personal data.

- GET /api/v1/staff/{branch}/counter/ returns active tickets, paid tickets for the branch business day and the signed-in operator's shift. A matching X-Board-Revision allows an unchanged response. Use ?menu=1 for the published catalog.
- POST to the counter for search, quote, create, accept, start, finish, serve, resolve, open, close and pay. Order transitions include the displayed version. Payments include the exact integer total and shift ID. Reload on conflict.
- GET or POST /api/v1/customer/service/ with X-Order-Key from submission. Submit water, help or bill during an unpaid visit. Rating accepts stars 1–5 and a single-line note of up to 250 characters after service. Paid receipts expose paid=true.
- Owner routes under /api/v1/management/{grant}/ include team/{branch}/ for access and sales/{branch}/ for the current operating day. Append YYYY-MM-DD/ to sales for another day. The unpaid count is current, even for past reports.
- Append YYYY-MM-DD/month/ to a branch sales path to fetch aggregated daily amounts for that month. The day number is the local operating day. Days without payments are omitted and shown as zero in the UI.
- A counter search accepts a name, a full phone, or # followed by eight hexadecimal order digits. A prefix may match multiple receipts. Confirm the full ID, date and total before reprinting.
- The counter response includes manual, history and menuVersion. Quote, create and menu reads require can_create_orders. Nonempty history searches require can_search_history. Both capabilities require receipt of orders. Today's paid tickets remain accessible to receiving employees.
- Owner team updates include id, version and the full flags set. For editable employees, supply username and optionally a new password. To remove or restore branch membership send only id, version and archived. Restoration retains no operational grants. Retry mutations with the original Idempotency-Key and identical payload.
