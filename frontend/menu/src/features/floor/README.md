# Customer menu — Tables and visits

Managers select a QR mode. Customers scan a table code or choose an available table. Authorized staff close visits.

[Backend module](../../../../../backend/core/src/modules/floor/README.md) · [Data contracts](../../../../../shared/contracts/src/floor/README.md)

## Design frames

- [C01 — Fixed table from QR](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=1-15) · [Frame data 1:15](../../../../../CafeSys-Handoff/screens/1-15.json)
- [C02 — Available tables](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=1-22) · [Frame data 1:22](../../../../../CafeSys-Handoff/screens/1-22.json)
- [S12 — Table taken by another order](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-4696) · [Frame data 12:4696](../../../../../CafeSys-Handoff/screens/12-4696.json)
- [S09 — Shared QR, active session](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-375) · [Frame data 12:375](../../../../../CafeSys-Handoff/screens/12-375.json)
- [S10 — Shared QR after checkout](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-376) · [Frame data 12:376](../../../../../CafeSys-Handoff/screens/12-376.json)
- [S11 — No available tables](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-4695) · [Frame data 12:4695](../../../../../CafeSys-Handoff/screens/12-4695.json)
- [S01 — Table QR, sign-in required](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-157) · [Frame data 11:157](../../../../../CafeSys-Handoff/screens/11-157.json)
- [S05 — Table QR, active session](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-161) · [Frame data 11:161](../../../../../CafeSys-Handoff/screens/11-161.json)
- [S06 — Shared QR, available tables](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=11-162) · [Frame data 11:162](../../../../../CafeSys-Handoff/screens/11-162.json)
- [C03 — Invalid QR code](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-1875) · [Frame data 4:1875](../../../../../CafeSys-Handoff/screens/4-1875.json)
- [C03b — Branch closed](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-1895) · [Frame data 4:1895](../../../../../CafeSys-Handoff/screens/4-1895.json)
- [C20 — Visit unavailable](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2383) · [Frame data 4:2383](../../../../../CafeSys-Handoff/screens/4-2383.json)

## Entry preview

The lightweight /menu/ bundle reads the URL fragment, removes it from history and exchanges it for a short-lived server selection. It stops at table confirmation. Account handling and ordering are separate upcoming steps.

[Fixed scan](../../../../../docs/design/admin/fixed.png) · [Available tables](../../../../../docs/design/admin/shared.png)
