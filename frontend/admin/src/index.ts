import type { ModuleId } from "@cafe/contracts";
export const features = [
  "audit",
  "catalog",
  "floor",
  "identity",
  "loyalty",
  "media",
  "platform",
  "printing",
  "reporting",
  "service",
  "tenancy",
] as const satisfies readonly ModuleId[];
