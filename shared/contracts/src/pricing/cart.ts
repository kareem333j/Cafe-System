import type { MenuItem, PublishedQuote } from "../catalog/menu.js";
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

// Display estimate only. The server prices a submitted cart independently.
export function estimateUnit(item: MenuItem, row: CartRow) {
  const d = item.details;
  let value = d.sizes.length
    ? d.sizes.find((s) => s.name === row.size)?.price
    : row.size
      ? undefined
      : d.price;
  if (row.id !== item.id || value === undefined || !item.orderable) return;
  for (const [name, n] of Object.entries(row.extras)) {
    const o = d.extras.find((o) => o.name === name);
    if (!o?.available || !Number.isInteger(n) || n < 1 || n > o.limit) return;
    value += o.price * n;
  }
  return value;
}
