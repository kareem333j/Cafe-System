# Branch detail

GET /api/v1/branches/{branch_id}/ accepts a UUID and a server-backed staff session. The server sets tenant_id and branch_id after [staff branch selection](../identity/README.md). Only the selected branch can be read. Query parameters, QR codes and headers cannot select a tenant.

| Status | Response |
| --- | --- |
| 200 | BranchDetail with id and name only |
| 401 | authentication_required |
| 403 | scope_required for missing or malformed session scope |
| 404 | not_found for valid but unknown or unauthorized branch IDs |

Errors use a JSON object with a code field for these outcomes. Malformed UUIDs fail URL routing. Clients must not cache the result. Successful scope resolution requires an active account and a live branch membership with read permission.

## Management API

Send same-origin cookies and the current CSRF token on POST. Session scope comes from active grants checked on every request. The API never accepts a tenant ID in the request body.

| Method | Path | Input and result |
| --- | --- | --- |
| GET | /api/v1/management/session/ | Sets the CSRF cookie and lists current grants |
| POST | /api/v1/management/login/ | Employee username and password. Returns DesktopLogin with workspace manage or pos. Refresh CSRF after login |
| GET | /api/v1/management/{grant_id}/ | PlaceSetup for one verified owner or manager scope |
| POST | /api/v1/management/{grant_id}/ | SetupChange and UUID Idempotency-Key header. Returns SetupResult |
| POST | /api/v1/management/logout/ | Invalidates the current session |

See [the typed payloads](setup.ts). For branch creation omit id and use version 0. For edits send the returned id and version. Use local HH:mm times, an IANA timezone and YYYY-MM-DD closure dates. A closing time earlier than opening crosses midnight. Equal endpoints are rejected. For an owner rename send tenant_name and the tenant version. Errors use 400 for invalid settings, 401 for failed authentication, 403 for unavailable scope, 409 for conflicting changes or request key reuse and 429 for login limits.
