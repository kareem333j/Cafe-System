import type { BranchMenu, ItemDetails, MenuCommand } from "@cafe/contracts";
import { native, stationDraft } from "./stationDraft.js";
import type { EditorDraft } from "./Editor.js";
import { amount, states } from "./fields.js";
import { bulkText as b } from "./ar.js";

export type Row = Omit<ItemDetails, "price"> & {
  key: string;
  category: string;
  price: string;
};
export type Draft = {
  rows: Row[];
  category: string;
  expanded: string;
  pending?: string;
  editor?: EditorDraft;
};
export const limit = 50;
export const storageKey = (path: string) => "cafe.menu.bulk.v1:" + path;
export async function restoreStation(path: string) {
  if (!native) return true;
  try {
    const key = storageKey(path);
    const old = localStorage.getItem(key);
    const disk = await stationDraft(path, "read");
    if (old !== localStorage.getItem(key)) return false;
    if (old && disk !== old) return false;
    if (disk) localStorage.setItem(key, disk);
    return true;
  } catch {
    return false;
  }
}
export function hasDraft(path: string) {
  try {
    return !!localStorage.getItem(storageKey(path));
  } catch {
    return false;
  }
}
export function row(category: string): Row {
  return {
    key: crypto.randomUUID(),
    category,
    name: "",
    price: "",
    state: "available",
    station: "bar",
    image: "",
    notes: true,
    description: "",
    sizes: [],
    extras: [],
  };
}
export function load(key: string, category: string) {
  const empty: Draft = { category, rows: [row(category)], expanded: "" };
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return { draft: empty, raw, error: "" };
    let draft: Draft;
    try {
      draft = JSON.parse(raw);
    } catch {
      return { draft: empty, raw, error: b.damaged };
    }
    if (
      !draft ||
      !Array.isArray(draft.rows) ||
      draft.rows.some((r) => !r) ||
      !draft.rows.length ||
      draft.rows.length > limit ||
      typeof draft.category !== "string" ||
      typeof draft.expanded !== "string" ||
      (draft.pending !== undefined && typeof draft.pending !== "string") ||
      new Set(draft.rows.map((r) => r.key)).size !== draft.rows.length ||
      draft.rows.some(
        (r) =>
          !states.includes(r.state) ||
          !["bar", "kitchen"].includes(r.station) ||
          typeof r.notes !== "boolean" ||
          [r.name, r.key, r.price, r.category, r.description, r.image].some(
            (v) => typeof v !== "string",
          ),
      )
    )
      return { draft: empty, raw, error: b.damaged };
    const editor = draft.editor;
    if (
      editor !== undefined &&
      (!editor?.details ||
        !draft.rows.some((r) => r.key === draft.expanded) ||
        typeof editor.section !== "string" ||
        typeof editor.price !== "string" ||
        !Array.isArray(editor.sizes) ||
        editor.sizes.some((s) => !s) ||
        !Array.isArray(editor.extras) ||
        editor.extras.some((o) => !Number.isInteger(o?.slot)) ||
        !Array.isArray(editor.groups) ||
        editor.groups.some((g) => !Array.isArray(g?.members)) ||
        !Array.isArray(editor.pairs) ||
        editor.pairs.some((pair) => !Array.isArray(pair)))
    )
      return { draft: empty, raw, error: b.damaged };
    for (const r of draft.rows) {
      r.sizes ??= [];
      r.extras ??= [];
      if (!Array.isArray(r.sizes) || !Array.isArray(r.extras))
        return { draft: empty, raw, error: b.damaged };
    }
    return { draft, raw, error: "" };
  } catch {
    return { draft: empty, raw: null, error: b.lost };
  }
}
const key = (category: string, name: string) =>
  category + "|" + name.trim().toLowerCase();
export function indexMenu(menu: BranchMenu) {
  return {
    existing: new Set(
      menu.items.map((item) => key(item.category, item.details.name)),
    ),
    ids: new Set(menu.categories.map((c) => c.id)),
  };
}
export function issues(
  rows: Row[],
  { existing, ids }: ReturnType<typeof indexMenu>,
) {
  const names = new Map<string, number>();
  for (const r of rows) {
    const k = key(r.category, r.name);
    names.set(k, (names.get(k) ?? 0) + 1);
  }
  return rows.map((r) => {
    if (!r.name.trim() || r.name.length > 100) return b.badName;
    if (!ids.has(r.category)) return b.badCategory;
    if (
      existing.has(key(r.category, r.name)) ||
      (names.get(key(r.category, r.name)) ?? 0) > 1
    )
      return b.duplicate;
    try {
      amount(r.price);
    } catch {
      return b.badPrice;
    }
    return "";
  });
}
export function rowDetails(r: Row): ItemDetails {
  const {
    name,
    station,
    state,
    image,
    description,
    notes,
    sizes,
    extras,
    groups,
    conflicts,
  } = r;
  return {
    name,
    station,
    state,
    image,
    description,
    notes,
    sizes,
    extras,
    price: 0,
    ...(groups ? { groups } : {}),
    ...(conflicts ? { conflicts } : {}),
  };
}
export function command(rows: Row[], retry = false): MenuCommand {
  return {
    kind: "bulk",
    items: rows.map((r) => ({
      category: r.category,
      details: {
        ...rowDetails(r),
        // Replay the exact pre-upgrade payload for an unresolved idempotency key.
        ...(retry && "allergens" in r && typeof r.allergens === "string"
          ? { allergens: r.allergens }
          : {}),
        name: r.name.trim(),
        price: amount(r.price),
      },
    })),
  };
}
export function pasted(text: string, menu: BranchMenu, category: string) {
  const result: Row[] = [];
  for (const line of text.replaceAll("\r", "").split("\n")) {
    if (!line.trim()) continue;
    const fields = line.split("\t").map((v) => v.trim());
    if (
      fields.length < 2 ||
      fields.length > 3 ||
      !fields[0] ||
      fields[0].length > 100 ||
      !fields[1] ||
      fields[1].length > 16
    )
      return;
    const id = fields[2]
      ? menu.categories.find(
          (c) => c.name.toLowerCase() === fields[2]?.toLowerCase(),
        )?.id
      : category;
    if (!id) return;
    result.push({ ...row(id), name: fields[0], price: fields[1] });
    if (result.length > limit) break;
  }
  return result;
}
