# 0021 — Account history at the selected branch

Expose a read-only page of the signed-in customer's own order summaries at the selected branch. Require a live customer session, active table selection, matching nonce and existing tenant and branch binding on every page. An occupied visit continues to use the existing attempt-specific tracking route. A fresh authorized selection may read earlier summaries for that account and branch, never another customer's table history.

A cursor references an order only inside the filtered query. Return at most ten recent summaries per page. Exclude notes, request keys, selections, customer identifiers, internal commands and full menu details. Reordering is a review of one unit against current availability, prices and rules. Never store summaries in the browser or resubmit from history.

A table-wide query would leak other visits. Device storage would outlive logout. The cost is a scoped database read per page and a latest-event lookup per record. Roll back by disabling the route and its navigation. No schema or sales changes.
