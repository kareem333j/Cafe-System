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
  const sugar = d.extras.filter((o) => o.group === "sugar");
  if (
    sugar.length &&
    sugar.filter((o) => Object.hasOwn(row.extras, o.name)).length !== 1
  )
    return;
  for (const [name, n] of Object.entries(row.extras)) {
    const o = d.extras.find((o) => o.name === name);
    if (!o?.available || !Number.isInteger(n) || n < 1 || n > o.limit) return;
    if (o.group === "sugar" && (o.price !== 0 || o.limit !== 1)) return;
    value += o.price * n;
  }
  return value;
}

export function selectSugar(
  extras: CartRow["extras"],
  options: MenuItem["details"]["extras"],
  name: string,
) {
  const next = { ...extras };
  for (const option of options)
    if (option.group === "sugar") delete next[option.name];
  return { ...next, [name]: 1 };
}
