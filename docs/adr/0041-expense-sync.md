# 0041 · Hybrid expense replication v1

Accepted for the first hybrid slice on 2027-01-02. The owner chose record-level review while independent movements continue. Each database retains its own financial effect until review. Never substitute a remote total for local totals or silently select a winner.

## Boundary

One provisioned branch database and one hosted database share tenant, branch and activated hybrid trial UUIDs. Each side resolves its own active owner grant. Imported rows are attributed to that grant, with the originating event and command UUIDs retained. Do not infer the original operator from the importing account. The device credential can read and append this branch's expenses including reversals. It cannot authenticate a browser session. Use separate high-entropy keys per branch.

Journal is the durable send queue. The writer lock serializes branch revisions, including local writes made during an exchange. Only purchase, loss (including replacement), ad, renewal and void cross this boundary. Partner accounts, policies, payments, orders, payroll, media and backup restore are excluded. Both sites must use matching business calendars. Trial validation is authoritative on the receiver. Local capture during disconnection requires a separately running local backend.

## Wire and recovery

POST /api/v1/platform/expense-sync/ over verified HTTPS with a bearer credential and JSON. Cookies and browser origins are denied. Request fields are scope (version 1, tenant, branch, trial), batch UUID, after revision, anchor UUID or null, events. Each event has id, command, source revision, day, kind, data and parent (empty except the original movement fingerprint on void). Response repeats scope and batch, returns rejected UUID to reason mapping, events and more. The receiver commits before acknowledgement. Malformed pages roll back. A missing remote anchor returns 409 and requires operator reconciliation. Never auto-reset a checkpoint after restore.

Each side reads up to 24 eligible rows plus one lookahead, bounded by 256 KiB on the wire. Replayed UUID with identical business content has no second effect. Divergent identity, command reuse, missing or mismatched void parent and duplicate reversal go to SyncReview. A conflicting incoming row stays out of totals. The sender also records rejected outgoing rows. The latest 20 review entries and total count are visible on the sending installation. Manual resolution and review closure are deferred. Use compensating entries for corrections.

SyncCursor stores independent local and remote positions. A 90-second lease protects the exchange without holding locks across network I/O. Only the current lease can commit pulled rows and advance positions together. A new local write during transit prevents skipping ahead. Idle intervals are 20–30 seconds plus worker polling. Transport failures retain positions and back off with jitter up to 605 seconds. Manual requests schedule work and cannot override an active lease.

## Operator procedure

1. Apply migrations on both systems using a non-superuser without BYPASSRLS. Configure a trusted HTTPS origin with an allowed host, request time and body limits, ingress rate limits and authorization header redaction.
2. Provision a random 32-byte URL-safe secret in the worker secret store as CAFE_SYNC_KEY. On the receiver set CAFE_SYNC_PEERS to a JSON object keyed by lowercase SHA-256 hex of the encoded key string. Each value contains tenant, branch, trial and grant UUID strings. Remove the digest and reload to revoke. An empty map denies all exchanges.
3. On the local worker set CAFE_SYNC_TARGET to a JSON object with tenant, branch, trial, local grant and endpoint (HTTPS origin only). Use the field name grant for the local grant. Never expose provisioning in browser assets or client logs.
4. Run python manage.py sync_worker --once for one due page. Supervise python manage.py sync_worker for continuous exchange. One worker per local branch. Never point an existing cursor to a different database history.
5. Owner GET /api/v1/management/{grant}/partners/{branch}/sync/ reads state, last success, pending and review details. CSRF-protected POST with action sync schedules another exchange. A queued state alone does not establish worker liveness. Verify success time, positions and review count before relying on totals.

No automatic installer pairing, production rollout or license migration is implied. Before general release add source operator provenance, review resolution, provisioning and restore reconciliation, then benchmark concurrent sites under realistic WAN conditions.
