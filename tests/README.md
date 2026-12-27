# Test coverage

Run `pnpm check` from the repository root. Run `pnpm build` before invoking `pnpm test:integration` on its own.

| Directory | Coverage |
| --- | --- |
| `unit` | Dependency direction and prohibited imports across workspaces |
| `integration` | Compiled packages, feature ownership, and shared brand colors |
| `e2e` | Exported QR and checkout prototype transitions |
| `isolation` and `concurrency` | Planned tests against a disposable database |
| `contracts`, `accessibility`, and `performance` | Reserved for contract, accessibility, and load checks |
| `fixtures` | Synthetic data for separate tenants, branches, staff, and customers |

The current design checks read exported frames. Live browser tests are pending. The PostgreSQL step in CI checks a temporary transaction only. Add new module tests to the root scripts as features are implemented.
