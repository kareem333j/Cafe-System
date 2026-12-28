# Web administration — Tables and visits

Managers select a QR mode. Customers scan a table code or choose an available table. Authorized staff close visits.

[Backend module](../../../../../backend/core/src/modules/floor/README.md) · [Data contracts](../../../../../shared/contracts/src/floor/README.md)

## Design frames

- [M04 — Table QR codes](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2967) · [Frame data 4:2967](../../../../../CafeSys-Handoff/screens/4-2967.json)
- [M04b — Shared branch QR code](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=12-4270) · [Frame data 12:4270](../../../../../CafeSys-Handoff/screens/12-4270.json)

## Operating the preview

Start pnpm dev:admin after migrating the database. Open a saved branch and select tables. Add an area and a batch. Use the branch mode buttons to switch between one code per table and one shared code. Switching revokes all previous labels. Reprinting uses the existing code. Filter by area and choose print, then use the browser PDF destination to save the labels.

The loopback links are local previews. Check the HTTPS host and stable signing key before real printing. [Example with synthetic labels](../../../../../docs/design/admin/floor.png).
