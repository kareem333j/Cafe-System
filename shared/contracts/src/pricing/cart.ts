import type { PublishedQuote } from "../catalog/menu.js";
export type CartRow = Omit<PublishedQuote, "version"> & { quantity: number };
export type CartRequest = { version: number; lines: CartRow[] };
export type CartResult =
  | {
      state: "priced";
      bill?: import("../orders/entry.js").Bill;
      quote?: string;
      version: number;
      currency: "EGP";
      lines: number[];
      total: number;
    }
  | { state: "changed" | "invalid" | "rescan" | "occupied" };
