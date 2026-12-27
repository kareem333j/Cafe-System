# Test coverage

Run `pnpm check` from the repository root. Run `pnpm build` before invoking `pnpm test:integration` on its own.

| Directory | Coverage |
| --- | --- |
| `unit` | Dependency direction and prohibited imports across workspaces |
| `integration` | Compiled packages, feature ownership, and shared brand colors |
| `e2e` | Exported QR and checkout prototype transitions |
| `isolation` and `concurrency` | Branch isolation and concurrent revocation run in backend/tests/test_branch.py |
| `contracts`, `accessibility`, and `performance` | Reserved for contract, accessibility, and load checks |
| `fixtures` | Synthetic data for separate tenants, branches, staff, and customers |

The current design checks read exported frames. The POS test in backend/tests/test_pos.py uses a real Django live server and an isolated browser. See the [browser setup](../desktop/pos/README.md). CI runs Django tests against PostgreSQL using a non-superuser role. Add new module tests to the root scripts as features are implemented.
