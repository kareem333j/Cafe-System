export type TableMode = "fixed" | "shared";
export type Seat = { id: string; area: string; number: number };
export type FloorCode = {
  id: string;
  table: string | null;
  token: string | null;
};
export type FloorPlan = {
  branch: string;
  mode: TableMode;
  version: number;
  areas: { id: string; name: string }[];
  tables: (Seat & { busy: boolean })[];
  codes: FloorCode[];
};
export type FloorChange =
  | { kind: "area"; name: string }
  | { kind: "batch"; area: string; start: number; count: number }
  | { kind: "mode"; mode: TableMode }
  | { kind: "replace" | "revoke"; code: string }
  | { kind: "issue"; table: string | null };
export type FloorCommand = FloorChange & { version: number };
export type Selection = {
  mode: TableMode;
  nonce: string;
  tenant: string;
  branch: string;
  table: Seat | null;
  available: Seat[];
};
export type ScanCommand = { token: string } | { nonce: string; table: string };
