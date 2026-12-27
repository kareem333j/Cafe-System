export const moduleIds = [
  "tenancy",
  "identity",
  "audit",
  "catalog",
  "media",
  "floor",
  "pricing",
  "orders",
  "preparation",
  "service",
  "notifications",
  "printing",
  "billing",
  "shifts",
  "reporting",
  "loyalty",
  "platform",
] as const;
export type ModuleId = (typeof moduleIds)[number];
export type { BranchDetail, BranchReadError } from "./tenancy/branch.js";
