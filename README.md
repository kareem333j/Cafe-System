# Cafe System

Cafe System is a Django and TypeScript project for QR ordering, branch administration, and point-of-sale operations. It contains 7 TypeScript workspaces, a Python backend, 17 business modules, and a [design handoff](CafeSys-Handoff/README.md) covering 210 Figma frames.

**Project status:** The Django API supports [staff sign-in, session checks, branch selection and sign-out](shared/contracts/src/identity/README.md) with scoped branch reads. The [branch POS](desktop/pos/README.md) supports employee sign-in and branch confirmation. The [management console](frontend/admin/README.md) supports two-factor sign-in, tenant names, branch creation, daily hours and exceptional closures. Opening a shift, the ordering flow and the desktop installer are pending.

## Getting started

Use Node.js 24.21.0, pnpm 10.15.0, Python 3.12 and uv 0.11.7. Configure a [disposable PostgreSQL database](backend/README.md) first. From the repository root, run

```sh
pnpm install --frozen-lockfile --ignore-scripts
uv sync --directory backend --locked
uv run --directory backend --locked playwright install chromium
pnpm check
```

The checks cover linting, type checking, builds, workspace boundaries, design flows, and formatting. See the [test guide](tests/README.md) for coverage and limitations.

## Workspace map

| Area | Entry points | Build command |
| --- | --- | --- |
| [Frontend](frontend/README.md) | [Customer menu](frontend/menu/README.md) and [web administration](frontend/admin/README.md) | `pnpm build:frontend` |
| [Backend](backend/README.md) | [API](backend/api/README.md), [worker](backend/worker/README.md), and [business modules](backend/core/src/modules) | `pnpm build:backend` |
| [Desktop](desktop/README.md) | [Branch POS](desktop/pos/README.md) and [device adapters](desktop/devices/README.md) | `pnpm build:desktop` |
| [Shared](shared/README.md) | Data contracts, design tokens, and compiler settings | `pnpm build:shared` |

## Example workflow: table visits

1. A manager selects a QR mode in [web administration](frontend/admin/src/features/floor/README.md).
2. The customer scans a code in the [menu](frontend/menu/src/features/floor/README.md). A table-specific code fixes the table automatically. A shared code lists available tables.
3. The [backend](backend/core/src/modules/floor/README.md) validates scope and availability using [shared contracts](shared/contracts/src/floor/README.md). The first saved order marks the table as occupied.
4. Authorized staff close the visit from the [desktop POS](desktop/pos/src/features/floor/README.md). The table becomes available again after checkout succeeds.

## Finding a feature

Look up the Figma node ID in the [screen map](docs/design/screens.json). The `path` field identifies the feature folder, `source` points to the frame data, and `module` identifies the business owner. Reuse the same feature for prototype variants with different table numbers.

Open the [handoff index](CafeSys-Handoff/index.html) locally to browse frames. Keep the exported JSON files under version control for design checks. The large PDF, FIG, and ZIP files are distributed separately.

## Contributing

Read the [project instructions](AGENTS.md), [current status](STATUS.md), [plan](PLAN.md), [design brief](DESIGN.md), and [engineering guide](ENGINEERING.md). Choose a module from the [roadmap](docs/roadmap.md) and review its acceptance criteria, [layer boundaries](docs/architecture.md), and [feature checklist](docs/feature-template.md).

Write all README files in English. Preserve the original language of product copy and design data. Review the [workspace decision](docs/adr/0002-runtime-boundaries.md) before adding an application.

[Infrastructure](infra/README.md) · [Workspace tools](tools)
