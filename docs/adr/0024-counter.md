# 24. Branch counter and credentials

Accepted for local validation on 2026-12-29. Supersedes the previous customer challenge and management second-factor requirements for interactive sign-in.

## Access and rollout

Back up the intended database. From the repository root run uv run --directory backend --locked python manage.py migrate before restarting services with the new builds. Keep existing DJANGO_SECRET_KEY, CAFE_CUSTOMER_PHONE_KEY and CAFE_CUSTOMER_INDEX_KEY stable. A new environment needs independent secrets, a Fernet phone key and an index secret of at least 32 characters. Never use development keys in production. Test reversal only on empty disposable data. Reverting schema after live use can destroy payment records and leave counter orders without visit identifiers.

Owners create employees within the branch. Existing grants default to no collection. Staff need receiving and access to each relevant station for whole-ticket preparation, handoff for delivery, and collection for cash. Configure each branch's price policy before enabling intake.

Customer enrollment requires a name, unique normalized phone within the tenant and password. There is no SMS proof. A typed number must never unlock an existing customer's account, history or recovery. Walk-in details stay separate from registered identities. Use TLS, throttle sign-in and restrict owner access. Management password-only login increases exposure to stolen passwords. The separate platform provisioning operation retains its operator challenge.

## Settlement

Branch-scoped transactions serialize order changes. Orders advance together when all affected stations are authorized. A delivered ticket can remain unpaid. Cash collection records the full ticket in minor units once, releases any table visit, and retains the receipt. Tendered cash and change are UI calculations. No card processing, partial settlement or refunds are implied. Staff close their own shift using their password. Closing a shift never erases tickets. The daily archive follows the configured timezone and business-day boundary, independently of shift totals. Search returns up to 100 matching branch orders. Reports show up to 50 recent ratings per day.

Check real printer margins and production concurrency separately. The revision optimization reduces repeated payloads but branch locking still limits parallel throughput.

## Local verification

After migration, pnpm build creates the three client bundles. The existing preview serves /manage/, /pos/ and /menu/ on the same origin. Enter the menu using a valid branch table link. Keep the photo worker isolated and disable untrusted image ingestion until the dependency audit is resolved. The staff invoice shortcut is available to employees with counter access. It initially shows today's paid orders and can find prior receipts by customer or ticket prefix. An invoice preview includes the full order identifier.

The monthly export contains operating dates, invoice counts and collected cash in EGP. It deliberately omits names, telephone numbers and notes. The weekly bars divide the selected calendar month into consecutive groups of seven days starting on day one.

## Staff accounts and independent counter permissions

Apply identity migrations 0011 and 0012 before starting the new server. Migration 0012 preserves the existing manual-order and historical-search capabilities of active receiving staff. Newly provisioned memberships start without those two flags. Review the cashier preset and individual checkboxes for each branch.

The branch owner can archive an employee. The server clears every operational flag and keeps the membership and original staff ID for receipt and shift history. A restored membership is inactive until the owner reassigns access. Complete active shifts before removing access. No account is physically removed. Credential changes require an active, dedicated employee account with no other branch membership, management grant, group, direct Django permissions or administrative role. An owner cannot target their own account through this route. Changing a password invalidates existing Django authentication sessions on their next request.

The register preserves an in-memory draft while the operator handles other tickets. Sign-out and branch changes clear it. Local estimates use shared pricing rules. The server verifies the displayed bill during creation. Visible boards poll every two seconds after a response, hidden documents back off to fifteen seconds. A changed menu release triggers a refresh. This is polling, with no guarantee of immediate delivery on a slow connection.
