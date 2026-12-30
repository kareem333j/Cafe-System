# Desktop application

The [branch POS](pos/README.md) covers checkout, shifts, live orders, and preparation stations. The [device layer](devices/README.md) isolates printing and audio integrations from the UI.

| Directory | Responsibility |
| --- | --- |
| `pos/src/shell` | Application lifecycle and device capabilities |
| `pos/src/features` | Branch screens organized by business domain |
| `pos/src/connectivity` | Connection status and server resynchronization |
| `devices/src` | Capability definitions and device adapters |

## Windows x64 station

The Windows Forms host uses the installed Evergreen WebView2 Runtime and .NET Framework 4.8. The React administration and TypeScript POS interfaces share an origin and one employee sign-in. The customer menu runs separately in a browser. See [the architecture decision](../docs/adr/0025-station.md).

1. On Windows x64 with Node 24 and the Windows .NET Framework compiler, run `pnpm build:windows`. The build downloads hash-pinned WebView2 SDK and WiX archives from NuGet and verifies both before extraction. The per-user installer is `desktop/pos/windows/dist/CafeStation-x64.msi`. The unsigned development build needs publisher signing before distribution.
2. On the configured local workstation, run `pnpm dev:local` from the repository root. Keep the server running. This builds both employee interfaces and the public menu and starts the local API and photo worker. The database and accounts live on the server. No default account is installed.
3. Install the MSI and open Cafe Station from Start or the desktop. Choose the private `.cafe-local/Station.cafedesk` profile on first launch and verify the displayed origin. Do not send this file to other users. The station stores its copy under the current Windows user's DPAPI protection and opens an InPrivate session.
4. Sign in with the assigned employee username and password. Version 1.0.1 opens a fixed, centered 540-pixel square sign-in window. Successful authentication closes it and opens the maximized workspace. Signing out returns to a new sign-in window. A manager with both grants can switch workspaces. Operators with multiple branches select one. A single branch is selected automatically on operator login.

## Device provisioning

For a separate test server, supply the same settings as the [Django backend](../backend/README.md) and run `pnpm dev:desktop`. Configure CAFE_DESKTOP_KEYS with comma-separated independent 32-byte random keys encoded as lowercase hexadecimal. Issue one private profile per workstation. Line one contains the trusted HTTPS origin without a path, line two its 64-character key. Only the local development origin http://localhost:8000 is accepted over HTTP. Do not put profiles, credentials or cookies in the MSI, repository or logs.

Protect both staff assets and APIs at the same origin. The development preview serves the built interfaces through Django. A deployment must enforce the same device gate for static files and avoid shared caching. Remove compromised keys from server configuration and restart the server. Invalidate affected sessions. Reopen the station and choose a new profile when authorization fails. Uninstalling the application leaves its Windows user profile, so revoke the workstation separately.

Device possession cannot prove an uncompromised client. Keep business logic, permission checks, payment decisions and private data on the server. The Windows shell and rendered interface are inspectable. No offline sales or embedded PostgreSQL service are included.
