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
pnpm build:backend
uv run --directory backend --locked python manage.py test tests
pnpm check
~~~

For a local server, set a stable private DJANGO_SECRET_KEY, use HTTPS for secure session cookies, and run migrations on your development database before starting Django. Use separate migration and runtime roles for deployment. The runtime role must have no DDL, CREATEDB or BYPASSRLS privileges. The test suite supplies authenticated sessions with synthetic staff records. A public login flow is pending.

## Branch access

See the [branch contract](../shared/contracts/src/tenancy/README.md). The service locks the membership, binds the branch scope for one transaction and writes the access decision before returning any data. The branch table enforces row security. Do not grant direct table access to clients.
