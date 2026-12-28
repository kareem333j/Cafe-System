import type { ExtraGroup, MenuItem, PublishedQuote } from "../catalog/menu.js";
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
  const milk = selectedMilk(d, row.extras);
  if (
    milk.length > 1 ||
    (milk.length && (!d.allergens?.trim() || !milk[0]?.allergens?.trim()))
  )
    return;
  for (const [name, n] of Object.entries(row.extras)) {
    const o = d.extras.find((o) => o.name === name);
    if (!o?.available || !Number.isInteger(n) || n < 1 || n > o.limit) return;
    if (o.group === "sugar" && (o.price !== 0 || o.limit !== 1)) return;
    if (o.group === "milk" && o.limit !== 1) return;
    value += o.price * n;
  }
  for (const group of d.groups ?? []) {
    const summary = groupUsage(group, d.extras, row.extras);
    if (summary.count < group.minimum || summary.count > group.maximum) return;
    value -= summary.discount;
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

function selectedMilk(d: MenuItem["details"], extras: CartRow["extras"]) {
  return d.extras.filter(
    (o) => o.group === "milk" && Object.hasOwn(extras, o.name),
  );
}
export function choiceAllergens(
  d: MenuItem["details"],
  extras: CartRow["extras"],
) {
  return selectedMilk(d, extras)[0]?.allergens ?? d.allergens;
}
export function selectMilk(
  extras: CartRow["extras"],
  options: MenuItem["details"]["extras"],
  name: string,
) {
  const next = { ...extras };
  for (const o of options) if (o.group === "milk") delete next[o.name];
  return name ? { ...next, [name]: 1 } : next;
}

export function groupUsage(
  group: ExtraGroup,
  choices: MenuItem["details"]["extras"],
  extras: CartRow["extras"],
) {
  let remaining = group.free,
    count = 0,
    discount = 0;
  const rows = group.members.map((name) => {
    const choice = choices.find((o) => o.name === name);
    if (!choice) throw new Error("Unknown group member");
    const quantity = Object.hasOwn(extras, name) ? (extras[name] ?? 0) : 0;
    const free = Math.min(quantity, remaining);
    remaining -= free;
    count += quantity;
    discount += choice.price * free;
    return { choice, quantity, free, charge: (quantity - free) * choice.price };
  });
  return { count, remaining, discount, rows };
}
