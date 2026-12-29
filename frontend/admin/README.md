# Desktop administration interface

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

Launch the [Windows station](../../desktop/README.md) with an active management grant. The application routes the signed-in user according to server permissions. The browser test uses isolated synthetic records.

The React and Vite build is in frontend/admin/dist/site. Serve it under /manage/ on the same HTTPS origin as Django. Owner and branch roles use [management contracts](../../shared/contracts/src/tenancy/README.md). Changes stay in memory until explicit save. A failed response can be retried with the same request key. A conflicting version requires a reload. Changes do not activate ordering, open a shift or change historical sales.

[Review the Edge capture](../../docs/design/admin/setup.png) · [Figma M01](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2631)
