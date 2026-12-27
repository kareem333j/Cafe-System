# Branch POS — Printing and devices

Staff preview tickets and receipts and request authorized reprints.

[Backend module](../../../../../backend/core/src/modules/printing/README.md) · [Data contracts](../../../../../shared/contracts/src/printing/README.md)

## Design frames

- [Print — 80 mm receipt](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=3-28) · [Frame data 3:28](../../../../../CafeSys-Handoff/screens/3-28.json)
- [O12 — Device troubleshooting](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-4093) · [Frame data 4:4093](../../../../../CafeSys-Handoff/screens/4-4093.json)
- [T01 — 58 mm receipt](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2441) · [Frame data 4:2441](../../../../../CafeSys-Handoff/screens/4-2441.json)
- [T02 — Bar ticket](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2457) · [Frame data 4:2457](../../../../../CafeSys-Handoff/screens/4-2457.json)
- [T03 — Bill request](https://www.figma.com/design/J9NpK7ZPsF7WjUEtsXrxKL?node-id=4-2473) · [Frame data 4:2473](../../../../../CafeSys-Handoff/screens/4-2473.json)

## Pre-shift verification

After staff sign-in and branch confirmation, use the [device panel](../../../../../docs/design/pos/confirmed.png). This diagnostic uses fixed sample data and creates no order, payment or production print job.

1. Play the alert. Check the visual prompt and confirm only after hearing the tone. If silent, check the selected output, volume and browser sound permission.
2. Open the preview. Select the installed roll width and match it in the system dialog. Use 100% scale and turn off browser headers and footers. Inspect right-to-left text, prices, margins and the sample watermark. Compare with [58 mm](../../../../../docs/design/pos/sample-58.pdf) and [80 mm](../../../../../docs/design/pos/sample-80.pdf).
3. Check the physical paper before confirming or retrying. Cancelling the dialog leaves the outcome unknown. Record the printer model, driver, connection and actual printable width in the deployment checklist.
4. Disconnect the network. The panel closes and clears the local confirmations. On reconnection the POS reads the session and selected branch again. No action is replayed. Test logout separately, as an interrupted logout requires an explicit retry.

The test suite simulates acknowledgments and print dialog outcomes. Hardware acceptance is pending.
