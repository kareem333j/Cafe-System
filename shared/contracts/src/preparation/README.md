# Preparation and handoff

Use [station contracts](work.ts) with a selected staff session. The branch in each URL must match the server session. Responses are private and must not be cached.

GET /api/v1/staff/{branch}/preparation/ returns authorized stations. GET the same path with bar/, kitchen/ or handoff/ appended for the oldest 50 matching tickets. The order snapshot determines routing. Bar and kitchen receive only their pending lines, with options, preparation notes and allergens. Handoff sees progress across stations. No prices, account information or phone numbers are included.

POST to the station URL with a WorkCommand, CSRF header and UUID Idempotency-Key. The zero-based index identifies a line in the immutable order snapshot, not its position on screen. Supply the current line version. Reuse a key only with an identical command. A saved transition returns a saved flag. Reload after an uncertain response or 409. A 403 requires fresh authorization.

| Station | Action | Before | After |
| --- | --- | --- | --- |
| Assigned bar or kitchen | start | waiting (0) | preparing (1) |
| Assigned bar or kitchen | finish | preparing (1) | ready (2) |
| Handoff | serve | ready (2) | served (3) |

The handoff action delivers all units of one line. Serving a ready line while other lines are unfinished yields partially_served. Once every line is ready or served the order is ready, then served when all lines are delivered. Neither transition charges a customer or closes a visit.

For private images, append {order}/{index}/image/ to the authorized station URL. Only the 160-pixel WebP derivative is available.

When `milk` is present, the matching extra replaces the original milk. Display the frozen `allergens` statement on the line even if the live menu changes.
