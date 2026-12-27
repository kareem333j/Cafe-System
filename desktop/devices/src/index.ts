/** The platform adapter must expose capabilities explicitly to the POS shell. */
export interface DeviceCapabilities {
  readonly printing: "unavailable" | "system-dialog" | "managed";
  readonly audio: "unavailable" | "requires-interaction" | "ready";
}
export { playAlert, requestPrint } from "./browser.js";
