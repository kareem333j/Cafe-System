# Staff sessions

Use the same HTTPS origin and include cookies. Never persist passwords or session IDs in application storage. The server uses an HttpOnly session cookie. Read the current csrftoken cookie before every POST and send it as X-CSRFToken. Login rotates the CSRF token. Never cache responses.

| Method | Path | Input | Success |
| --- | --- | --- | --- |
| GET | /api/v1/staff/session/ | None | 200 StaffSession and a CSRF cookie |
| POST | /api/v1/staff/login/ | StaffCredentials | 200 authenticated StaffSession with selected set to null |
| POST | /api/v1/staff/branch/ | StaffBranchSelection | 200 StaffBranchResult and a rotated session ID |
| POST | /api/v1/staff/logout/ | Empty body | 204 and invalidated server session |

Use [these types](staff.ts) with JSON request bodies. Login accepts a Django username and password. Show only returned branches. Display the tenant and branch names and use branch_id as the stable identifier. Select a branch before [reading it](../tenancy/README.md). The server infers the tenant from active membership. A rejected selection leaves the prior scope unchanged. Recheck session state after connectivity failures.

Errors include 400 for invalid fields, 401 for rejected credentials or missing authentication, 404 for inaccessible branch selection and 429 for throttling. Respect Retry-After. CSRF failures return 403 and may have an HTML body. Refresh session state before retrying. Do not log request bodies, cookies or CSRF headers.
