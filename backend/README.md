# Django backend

Python 3.12, Django 5.2 LTS, psycopg and PostgreSQL 17. Use uv 0.11.7 and the committed uv.lock. See the [backend decision](../docs/adr/0003-django.md).

- [API](api/README.md) owns ASGI setup, request handling and service composition.
- [Core modules](core/src/modules) contain 17 planned domains. Tenancy, identity and audit are installed Django apps. Each owns its models and migrations.
- [Platform](core/src/platform) is reserved for shared infrastructure.
- [Worker](worker/README.md) is reserved for background processing.

## Local checks

From the repository root, configure PGHOST, PGPORT, PGDATABASE, PGUSER and PostgreSQL credentials via a private environment or password file. Use an isolated development database with a dedicated non-superuser role that can create test databases and cannot bypass row security. Django creates and removes a separate test database. Never point these checks at live data.

~~~sh
uv sync --directory backend --locked
uv run --directory backend --locked playwright install chromium
pnpm build:backend
pnpm build:frontend
pnpm build:desktop
uv run --directory backend --locked python manage.py test tests
pnpm check
~~~

For a local server, set a stable private DJANGO_SECRET_KEY, use HTTPS for secure session cookies, and run migrations on your development database before starting Django. Use separate migration and runtime roles for deployment. The runtime role must have no DDL, CREATEDB or BYPASSRLS privileges. The test suite exercises [staff authentication](../shared/contracts/src/identity/README.md) using synthetic records. Run the focused tests with uv run --directory backend --locked python manage.py test tests.test_staff.

## Staff access

A pre-provisioned active Django user needs an active BranchAccess grant with can_read enabled. Django admin and superuser accounts are excluded. Management and staff sign in using a username and password. An owner can create branch employees and change their operational grants in Team. The [desktop sign-in screen](../desktop/pos/README.md) uses the session API. Reading, receiving, stations, handoff and collection have separate permissions. Enable receiving for counter access.

The current session lifetime is eight hours from sign-in. A branch switch preserves that deadline. Schedule Django clearsessions for expired sessions before deployment. Login attempts are limited to five per account bucket and thirty per direct IP bucket per minute, including successful attempts. The limiter uses bounded keyed buckets in PostgreSQL. Configure and test the trusted network boundary before deploying behind a proxy. Never trust a client-supplied forwarding header.

## Branch access

See the [branch contract](../shared/contracts/src/tenancy/README.md). The service locks the membership, binds the branch scope for one transaction and writes the access decision before returning any data. The branch table enforces row security. Do not grant direct table access to clients.

## Provision a place

Use a trusted platform console with PostgreSQL 17 and the locked Python environment. Apply migrations on the intended development database first. The operator needs an active Django account with tenancy.add_tenant, a password and, when CAFE_PLATFORM_MFA=1, a confirmed six-digit django-otp TOTP device. The owner must be a different active user with a usable password. Enrollment and billing are outside this command. Never pass passwords or TOTP secrets as command arguments.

~~~sh
uv run --directory backend --locked python manage.py create_place --help
~~~

Supply --operator with the operator username, --owner-id with the existing owner user ID, --name with the place name and --request-id with a fresh UUIDv4. Reuse the same request ID and inputs after an uncertain response. The command prompts privately for the operator password and, only when enabled, the current code. It creates one tenant and one owner grant in a single transaction. It gives the operator no branch management permissions.

Use an active ManagementGrant with owner false and a matching branch to delegate settings for that branch. POS BranchAccess grants are independent. Keep TOTP keys out of application logs, client bundles and exported fixtures. Before production, review authenticator enrollment, key storage and rotation, session lifetimes and separate administrative access. See [the decision record](../docs/adr/0007-branch-setup.md).

## Private product photos

After migrating the database, follow the [Windows station provisioning steps](../desktop/README.md). Private routes require a configured device key. The preview starts a separate worker and stops it with the server. For a standalone management server, run the worker separately against the same PostgreSQL database.

~~~sh
uv run --directory backend --locked python manage.py photo_worker
~~~

Use --once for one sweep of eligible grants and branches. Each sweep processes at most one image per grant and branch. The worker polls when idle. Interrupted work becomes eligible again after five minutes. A revoked or disabled uploader cannot complete a job. An authorized manager can resubmit the file.

Uploads are private and limited to 8 MiB. The worker accepts single-frame JPEG, PNG and WebP files between 64 and 8192 pixels per side and at most 16 million pixels. The database holds original bytes and generated previews under branch row security. No original download route exists. Restrict request size and worker resources at deployment. Define retention and migrate storage before scaling. See the [storage decision](../docs/adr/0009-private-photos.md).

The dependency audit flags CVE-2026-137940 in Pillow 13.0.0. The worker does not use ImageMath and rejects TIFF. Review the [upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) which names 13.1.0 as the patched version. On December 28, 2026, PyPI still offered 13.0.0 as the latest release. Recheck availability before deployment.

## Local customer preview

Use an isolated development database and synthetic data. Set CAFE_CUSTOMER_INDEX_KEY to an independent random secret of at least 32 characters and CAFE_CUSTOMER_PHONE_KEY to a separately generated Fernet key. Keep both stable and separate from DJANGO_SECRET_KEY. Set CAFE_PREVIEW_PHONE to a synthetic international mobile number and CAFE_PREVIEW_CODE to six test digits only for the loopback preview. Do not commit any values. Run pnpm dev:admin after migrations, publish a branch menu and open its table link. The preview does not contact a messaging provider. Normal registration uses a name, phone and password. The synthetic recipient and code are only for testing the legacy challenge flow. A phone number is not verified proof of ownership.

## Order intake

Migrate the tenancy, identity and orders apps before enabling intake. With an owner grant, open the branch settings and configure its three percentage fields, whether service is taxable and the intake checkbox. Zero is explicit. Existing branches start disabled. Provision a dedicated non-admin cashier with an active BranchAccess grant and both can_read and can_receive_orders for the relevant branch. Read access alone cannot receive orders. Open the POS and select that branch. Use synthetic data for local trials. For a full cashier, also grant the preparation stations, handoff and collection. Open a shift before collection. Payment closes the visit. See [counter setup](../docs/adr/0024-counter.md).

## Preparation and handoff

Apply the identity and orders migrations. Provision active, branch-specific BranchAccess memberships with can_read and only the necessary additional flags. Use can_prepare_bar for drinks, can_prepare_kitchen for food and can_handoff for assembly and delivery. All three are off by default and independent of cashier acceptance. After signing in and selecting the branch in the POS, the operator sees the granted stations. See [station transitions](../shared/contracts/src/preparation/README.md). The preparation board reads accepted orders every five seconds. Delivery does not close the table or record a payment.

## Optional Windows development profile

On the provisioned workstation, run `pnpm db:local` to start the private PostgreSQL 17 cluster if needed and apply pending migrations. Use `pnpm dev:local` to build the clients, migrate and serve the preview with its photo worker at http://localhost:8000. The local profile uses cafe_dev on 127.0.0.1 port 57421. It does not import business data, create accounts or enable ordering. Keep the ignored .cafe-local directory private and outside source control. Its connection.json contains database credentials and application keys required to read stored data. The default commands and test environment remain independent. Use a separate disposable database and test role for the integration suite.

## Seller portal trial

From the repository root, use a private interactive terminal to run `pnpm db:local seller`. Choose a new platform username and a unique password of at least 8 characters. Passwords for sellers, cafe owners, employees and customers accept 8 to 128 printable characters without composition rules. Whitespace alone is invalid. Run `pnpm dev:local` if the preview is stopped. Sign in at [Seller control](http://localhost:8000/control/) using the username and password. This account does not grant access to cafe operations.

Use `pnpm db:local reset-seller` from the private server console to replace a forgotten seller password. Existing seller sessions fail on their next request. This command cannot reset an ordinary cafe account. Restrict server console access to trusted operators.

Platform MFA is disabled by default. To restore it, prepare confirmed TOTP devices before switching the server and operator commands to `CAFE_PLATFORM_MFA=1`. New sellers created with this setting must enroll and confirm a device. Existing sellers without one cannot sign in under this setting. Existing devices are retained. Keep the enrollment secret private. Use the next code after enrollment.

The activation HTTPS test runs Django on loopback with a temporary certificate trusted only by its test client. It does not install a trust root, configure a public domain or exercise the Windows trust store.

Issue a trial for a new cafe. Deliver the activation key privately to the installer and the owner invitation privately to the named owner. Each secret is shown once. The owner sets a password at [Owner setup](http://localhost:8000/control/invite/) within 24 hours. Reissuing an invitation invalidates the previous code. Windows activation still requires trusted HTTPS and separate station pairing. The local preview does not provide a public endpoint.

Standard permits one branch. An owner must accept an offered Pro upgrade in management before creating more branches. Suspension blocks subsequent scoped server requests. It cannot erase downloaded data or remotely close disconnected clients. Connection modes record intended entitlements only. See [ADR 0029](../docs/adr/0029-seller.md).
