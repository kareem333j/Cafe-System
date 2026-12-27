# Branch device integration

`DeviceCapabilities` describes printing and audio support. Verify readiness on the target hardware. Put printer adapters in `printing` and audio adapters in `audio` once the platform is selected. Reject raw printer commands from the UI and keep visit data out of device settings.

## Browser diagnostics

The adapter plays one short local test tone after a staff gesture. The POS asks the operator to confirm audibility. Rejection, timeout and unavailable audio leave a visible recovery message. A system print request returns an unconfirmed state. No printer job is retried automatically.

Verify the actual speaker and receipt printer at the branch. A browser test or a PDF cannot certify hardware. See the [POS checklist](../pos/src/features/printing/README.md).
