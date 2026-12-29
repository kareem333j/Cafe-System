# Staff sessions

The [Windows station](../../../../desktop/README.md) sends X-Cafe-Device from the native host. This is checked before private routes. POST /api/v1/management/login/ accepts StaffCredentials and returns DesktopLogin. Management takes priority when both grants exist. GET /api/v1/management/session/ reports operations access alongside active grants. StaffSession reports management access for dual sessions. A lone branch is selected at operator entry. The older staff login endpoint remains for API compatibility.

Use the same HTTPS origin and include cookies. Never persist passwords or session IDs in application storage. The server uses an HttpOnly session cookie. Read the current csrftoken cookie before every POST and send it as X-CSRFToken. Login rotates the CSRF token. Never cache responses.

| Method | Path | Input | Success |
| --- | --- | --- | --- |
| GET | /api/v1/staff/session/ | None | 200 StaffSession and a CSRF cookie |
| POST | /api/v1/staff/login/ | StaffCredentials | 200 authenticated StaffSession with selected set to null |
| POST | /api/v1/staff/branch/ | StaffBranchSelection | 200 StaffBranchResult and a rotated session ID |
| POST | /api/v1/staff/logout/ | Empty body | 204 and invalidated server session |

Use [these types](staff.ts) with JSON request bodies. Login accepts a Django username and password. Show only returned branches. Display the tenant and branch names and use branch_id as the stable identifier. Select a branch before [reading it](../tenancy/README.md). The server infers the tenant from active membership. A rejected selection leaves the prior scope unchanged. Recheck session state after connectivity failures.

Errors include 400 for invalid fields, 401 for rejected credentials or missing authentication, 404 for inaccessible branch selection and 429 for throttling. Respect Retry-After. CSRF failures return 403 and may have an HTML body. Refresh session state before retrying. Do not log request bodies, cookies or CSRF headers.

## Customer entry

After a successful scan and table selection, send the selection nonce in X-Selection to GET /api/v1/customer/. A valid customer session opens the current branch menu or returns empty. Otherwise show welcome or an outstanding verification challenge. A new scan invalidates earlier selection headers.

POST to the same URL with a [customer command](customer.ts), a UUID Idempotency-Key and the current CSRF header. Reuse a key only for an identical retry. After login, verification or logout, read the session again and use the rotated CSRF cookie. A 403 rescan response requires a new selection. An occupied table returns 409 and throttling returns 429. Register with name, phone and password. Login uses phone and password. The ordinary registration flow sends no SMS and does not establish phone ownership. Legacy challenges use the synthetic preview recipient.

GET /api/v1/customer/{edition}/{item}/{width}.{format}/ serves a published image derivative for a live customer and table. Supported widths are 96, 160, 320, 480 and 720. Use webp or jpeg. Never cache account responses or original uploads.
