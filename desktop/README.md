# Desktop application

The [branch POS](pos/README.md) covers checkout, shifts, live orders, and preparation stations. The [device layer](devices/README.md) isolates printing and audio integrations from the UI.

| Directory | Responsibility |
| --- | --- |
| `pos/src/shell` | Application lifecycle and device capabilities |
| `pos/src/features` | Branch screens organized by business domain |
| `pos/src/connectivity` | Connection status and server resynchronization |
| `devices/src` | Capability definitions and device adapters |

Run `pnpm build:desktop` from the repository root to compile TypeScript. The desktop runtime and packaging strategy are still open. This build does not produce an installer. Keep the desktop independent of web application code and backend database tables.
