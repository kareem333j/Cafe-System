# Branch detail

GET /api/v1/branches/{branch_id}/ accepts a UUID and a server-backed staff session. The server sets tenant_id and branch_id after [staff branch selection](../identity/README.md). Only the selected branch can be read. Query parameters, QR codes and headers cannot select a tenant.

| Status | Response |
| --- | --- |
| 200 | BranchDetail with id and name only |
| 401 | authentication_required |
| 403 | scope_required for missing or malformed session scope |
| 404 | not_found for valid but unknown or unauthorized branch IDs |

Errors use a JSON object with a code field for these outcomes. Malformed UUIDs fail URL routing. Clients must not cache the result. Successful scope resolution requires an active account and a live branch membership with read permission.
