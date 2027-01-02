export type Expense = "purchase" | "loss" | "ad" | "renewal";
export type Slot = { id: string; days: number };
export type Policy = {
  mode: "single" | "shared" | "rotation";
  slots: Slot[];
  owners: string[];
  since: string | null;
  until: string | null;
};
export type MovementRow = {
  id: string;
  day: string;
  kind: Expense;
  name: string;
  quantity: string;
  supplier: string;
  note: string;
  amount: number;
  replacement: number;
  expiry: string;
  void: string;
};
export type FinanceBook = {
  syncEnabled?: boolean;
  branch: string;
  revision: number;
  selfId: string;
  partners: { id: string; username: string; name: string }[];
  period: string;
  today: string;
  days: number;
  sales: Policy;
  costs: Policy;
  daily: { number: number; total: number; count: number }[];
  buckets?: Pick<MovementRow, "day" | "kind" | "amount" | "replacement">[];
  rows: MovementRow[];
};
export function breakdown(book: FinanceBook) {
  const empty = () => ({
    sales: 0,
    purchase: 0,
    loss: 0,
    ad: 0,
    renewal: 0,
    net: 0,
  });
  const totals = empty(),
    by = new Map<string, ReturnType<typeof empty>>();
  const bucket = (id: string) => {
    if (!by.has(id)) by.set(id, empty());
    return by.get(id)!;
  };
  function add(id: string, kind: "sales" | Expense, amount: number) {
    for (const t of [totals, bucket(id)]) {
      t[kind] += amount;
      t.net += kind === "sales" ? amount : -amount;
      if (!Number.isSafeInteger(t.net) || !Number.isSafeInteger(t[kind]))
        throw new RangeError("total");
    }
  }
  for (const row of book.daily)
    add(book.sales.owners[row.number - 1]!, "sales", row.total);
  for (const row of book.buckets ?? []) {
    const id =
      row.kind === "ad" || row.kind === "renewal"
        ? ""
        : book.costs.owners[Number(row.day.slice(-2)) - 1]!;
    add(id, row.kind, row.amount);
    if (row.replacement) add(id, "purchase", row.replacement);
  }
  const entries: (MovementRow & { owner: string; substitute: boolean })[] = [];
  for (const row of book.rows) {
    const owner =
      row.kind === "ad" || row.kind === "renewal"
        ? ""
        : book.costs.owners[Number(row.day.slice(-2)) - 1]!;
    entries.push({ ...row, owner, substitute: false });
    if (!row.void) add(owner, row.kind, row.amount);
    if (row.kind === "loss" && row.replacement) {
      entries.push({
        ...row,
        kind: "purchase",
        amount: row.replacement,
        owner,
        substitute: true,
      });
      if (!row.void) add(owner, "purchase", row.replacement);
    }
  }
  const ids = new Set([
    ...book.sales.owners,
    ...book.costs.owners,
    ...by.keys(),
  ]);
  const people = [...ids].map((id) => ({ id, ...bucket(id) }));
  return { totals, people, entries };
}
