export type Station = "bar" | "kitchen" | "handoff";
export type Stage = "waiting" | "preparing" | "ready" | "served";
export type WorkLine = {
  index: number;
  version: number;
  state: Stage;
  station: Exclude<Station, "handoff">;
  name: string;
  size: string;
  quantity: number;
  milk?: string;
  extras: Record<string, number>;
  note: string;
  allergens: string;
  image: string;
};
export type WorkTicket = {
  id: string;
  table: number;
  created: string;
  lines: WorkLine[];
};
export type WorkCommand = {
  id: string;
  index: number;
  version: number;
  action: "start" | "finish" | "serve";
};
