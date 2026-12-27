import type { ModuleId } from "@cafe/contracts";
export type { DeviceCapabilities } from "@cafe/devices";
export const features = [
  "billing",
  "floor",
  "orders",
  "preparation",
  "printing",
  "shifts",
] as const satisfies readonly ModuleId[];
