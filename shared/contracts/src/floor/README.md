# Tables and visits contracts

[TypeScript shapes](plan.ts) describe the two independently built clients.

## Management

GET /api/v1/management/{grant}/floor/{branch}/ returns the authorized branch plan. POST requires a valid management session, CSRF, the current version and a UUID Idempotency-Key. Retry uncertain writes with the same key and body. A successful command returns the resulting version. Reload the plan after success. A conflicting version, name, range or retry returns 409.

- area adds a named area. batch creates 1 to 100 numbered tables in one local area. Numbers must be between 1 and 9999 and unique within the branch.
- mode switches between fixed and shared. All old codes become invalid. replace rotates one active code. revoke disables it. issue creates a missing code with a table UUID for fixed or null for shared.
- Append {codeId}/ for an authenticated PNG. The link uses the same origin and a fragment on /menu/. Do not log codes or request bodies.

## Customer entry

GET /api/v1/scan/?init=1 sets a CSRF cookie. POST the token from the removed URL fragment as JSON with CSRF. A fixed result contains one table and no alternatives. Shared entry returns a nonce and available tables. POST nonce and table to confirm a shared selection. GET /api/v1/scan/ rechecks the selection and revocation. No session returns a null mode. Invalid scope or expiry returns 403. Occupancy conflicts return 409. Refresh to get available tables again.

The 15-minute server session holds a selection only. A scan grants no order, account or payment access.
