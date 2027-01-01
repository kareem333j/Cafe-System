# Partner reports

The management path is `/api/v1/management/{grant}/partners/{branch}/{period}/`. Supply a calendar month in YYYY-MM format or `current` for the branch operating month. Only active owners can read or mutate a report. GET returns [FinanceBook](../finance.ts). Append `summary/` for day and category buckets without movement details.

POST accepts an Idempotency-Key UUID, the branch revision and one action. The plan action accepts a target of sales, costs or both, a mode of single, shared or rotation, and an ordered array of slots containing owner grant IDs and positive integer days. The expense actions purchase, loss, ad and renewal record an operating date, name, positive integer amount in piastres and optional metadata. Replacement amounts belong to loss entries. Use void with the original ID and a reason to reverse an entry. The partner and password actions require the current user's password. Credentials are never returned in the statement.

A stale revision or inconsistent retry returns 409. Invalid input returns 422. Unauthorized scope returns 403. Account operations can return 429. Recheck a report before printing. See the [allocation decision](../../../../docs/adr/0040-partners.md).
