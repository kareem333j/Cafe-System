# Web administration

Manage branches, staff permissions, QR settings, menus, and reports. Check role and branch access before loading any restricted data.

[Architecture](../../docs/architecture.md) · [Implementation roadmap](../../docs/roadmap.md)

## Features

- [Audit log](src/features/audit/README.md)
- [Menu and customization](src/features/catalog/README.md)
- [Tables and visits](src/features/floor/README.md)
- [Accounts and permissions](src/features/identity/README.md)
- [Loyalty](src/features/loyalty/README.md)
- [Product images](src/features/media/README.md)
- [Platform administration](src/features/platform/README.md)
- [Printing and devices](src/features/printing/README.md)
- [Reports](src/features/reporting/README.md)
- [Table service](src/features/service/README.md)
- [Tenants and branches](src/features/tenancy/README.md)

## Branch setup

Run pnpm dev:admin after following the [backend setup](../../backend/README.md). Open [the loopback preview](http://localhost:8000/manage/) using localhost. Use a provisioned management username and password. Branch owners can manage the team and view daily collections. The browser test provisions synthetic accounts in a disposable database.

The React and Vite build is in frontend/admin/dist/site. Serve it under /manage/ on the same HTTPS origin as Django. Owner and branch roles use [management contracts](../../shared/contracts/src/tenancy/README.md). Changes stay in memory until explicit save. A failed response can be retried with the same request key. A conflicting version requires a reload. Changes do not activate ordering, open a shift or change historical sales.

[Review the Edge capture](../../docs/design/admin/setup.png) · [Figma M01](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2631)
