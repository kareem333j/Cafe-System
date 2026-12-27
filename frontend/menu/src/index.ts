import type { ModuleId } from "@cafe/contracts";
export const features = [
  "floor",
  "catalog",
  "orders",
  "identity",
  "pricing",
  "service",
  "loyalty",
] as const satisfies readonly ModuleId[];
