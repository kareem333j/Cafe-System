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

1. On Windows x64 with Node 24 and the Windows .NET Framework compiler, run `pnpm build:windows`. The build downloads hash-pinned WebView2 SDK and WiX archives from NuGet and verifies both before extraction. The per-user installer is `desktop/pos/windows/dist/CustomCafeSetup.exe`. The unsigned development build needs publisher signing before distribution.
2. On the configured local workstation, run `pnpm dev:local` from the repository root. Keep the server running. This builds both employee interfaces and the public menu and starts the local API and photo worker. The database and accounts live on the server. No default account is installed.
3. Run CustomCafeSetup.exe. Enter the cafe name, select a PNG or JPEG logo or keep the cup, and review the preview before installing. Close the running station first. Open the named shortcut from Start or the desktop. Choose the private `.cafe-local/Station.cafedesk` profile on first launch and verify the displayed origin. Do not send this file to other users. The station stores its copy under the current Windows user's DPAPI protection and opens an InPrivate session.
4. Sign in with the assigned employee username and password. Version 1.0.8 shows the cafe identity once in the native title bar and retains a fixed, centered 540-pixel square sign-in window. Successful authentication closes it and opens the maximized workspace. Signing out returns to a new sign-in window. A manager with both grants can switch workspaces. Operators with multiple branches select one. A single branch is selected automatically on operator login.

## Local branding

Distribute only CustomCafeSetup.exe. The setup wizard embeds an original illustration of the mobile menu and point of sale. No network request is needed for its artwork. Drop a single image onto the identity screen or use the file picker. The preview updates locally. The progress bar indicates activity until Windows Installer returns a result. StationTemplate.msi is a build input. The setup accepts a Windows shortcut name of up to 40 characters representable in code page 1256 and a PNG or JPEG of up to 5 MiB and 4096 pixels per side. Run setup again to change the branding. A local name does not rename a server tenant. Use one Windows user profile per cafe. See [the branding decision](../docs/adr/0031-station-brand.md).

## Station window and backups

Use Continue to review the cafe name and logo, then install. Back returns to the editable preview. In the workspace the header shows the current section and branch when available. It offers section history, reload with confirmation, zoom controls and window controls. Sign-in stays fixed at 540 pixels. Deploy the matching admin and POS assets with this build.

Use the save icon for a portable .cafebrand file containing only the display name and logo. Choose a new filename. Restore it from the setup menu and review the preview before committing. Owners can also export saved branch settings from the management window menu to a JSON download. Keep this file private. It includes addresses, opening schedules and order policy. It does not include sales, orders, users, catalog, pairing keys or license secrets. The JSON is a reference export without automatic import. See [the window decision](../docs/adr/0032-native-window.md).

The owner can also open Backups in the overview or the Windows menu to download an encrypted .cafebackup file and compare it with the current cafe. Keep the recovery keys separately. An operator restores into an isolated database. See [recovery and retention](../docs/adr/0033-cafe-backup.md).

## Device provisioning

For a separate test server, supply the same settings as the [Django backend](../backend/README.md) and run `pnpm dev:desktop`. Configure CAFE_DESKTOP_KEYS with comma-separated independent 32-byte random keys encoded as lowercase hexadecimal. Issue one private profile per workstation. Line one contains the trusted HTTPS origin without a path, line two its 64-character key. Only the local development origin http://localhost:8000 is accepted over HTTP. Do not put profiles, credentials or cookies in the MSI, repository or logs.

Protect both staff assets and APIs at the same origin. The development preview serves the built interfaces through Django. A deployment must enforce the same device gate for static files and avoid shared caching. Remove compromised keys from server configuration and restart the server. Invalidate affected sessions. Reopen the station and choose a new profile when authorization fails. Uninstalling the application leaves its Windows user profile, so revoke the workstation separately.

Device possession cannot prove an uncompromised client. Keep business logic, permission checks, payment decisions and private data on the server. The Windows shell and rendered interface are inspectable. No offline sales or embedded PostgreSQL service are included.

## Windows activation trial (1.0.2)

Open **Custom Cafe Trial** from Start after installation, or select the trial button on the pairing screen. Confirm the exact HTTPS origin with the platform operator through a trusted channel. The test service requires a valid trusted certificate. The HTTP loopback preview cannot activate keys. Only use synthetic trial credentials. Never paste a key into a command, URL, log, or station profile.

On a lost response, enter the same origin and trial key from the same Windows account. A DPAPI-protected record and a non-exportable software CNG signing key preserve the request identity across restarts. If the record or key is damaged or the reservation expired, contact the operator. Reinstallation does not reset the server reservation. The trial receipt grants no staff permissions. Keep the existing station pairing for sign-in.

The [trial decision](../docs/adr/0028-windows-trial.md) covers storage and rollback. The Windows CI job builds the MSI and checks recovery using a separate console probe with synthetic replies. The probe is excluded from the installer.
