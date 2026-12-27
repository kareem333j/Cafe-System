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

A pre-provisioned active Django user needs an active BranchAccess grant with can_read enabled. Django admin and superuser accounts are excluded. Credential and authenticator enrollment require trusted provisioning. The management console requires a password and a confirmed TOTP device. The [desktop sign-in screen](../desktop/pos/README.md) uses the session API. The staff API grants branch read access only.

The current session lifetime is eight hours from sign-in. A branch switch preserves that deadline. Schedule Django clearsessions for expired sessions before deployment. Login attempts are limited to five per account bucket and thirty per direct IP bucket per minute, including successful attempts. The limiter uses bounded keyed buckets in PostgreSQL. Configure and test the trusted network boundary before deploying behind a proxy. Never trust a client-supplied forwarding header.

## Branch access

See the [branch contract](../shared/contracts/src/tenancy/README.md). The service locks the membership, binds the branch scope for one transaction and writes the access decision before returning any data. The branch table enforces row security. Do not grant direct table access to clients.

## Provision a place

Use a trusted platform console with PostgreSQL 17 and the locked Python environment. Apply migrations on the intended development database first. The operator needs an active Django account with tenancy.add_tenant, a password and a confirmed six-digit django-otp TOTP device. The owner must be a different active user with a confirmed authenticator. Enrollment and billing are outside this command. Never pass passwords or TOTP secrets as command arguments.

~~~sh
uv run --directory backend --locked python manage.py create_place --help
~~~

Supply --operator with the operator username, --owner-id with the existing owner user ID, --name with the place name and --request-id with a fresh UUIDv4. Reuse the same request ID and inputs after an uncertain response. The command prompts privately for the operator password and current code. It creates one tenant and one owner grant in a single transaction. It gives the operator no branch management permissions.

Use an active ManagementGrant with owner false and a matching branch to delegate settings for that branch. POS BranchAccess grants are independent. Keep TOTP keys out of application logs, client bundles and exported fixtures. Before production, review authenticator enrollment, key storage and rotation, session lifetimes and separate administrative access. See [the decision record](../docs/adr/0007-branch-setup.md).
