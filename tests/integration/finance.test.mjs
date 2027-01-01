import test from "node:test";
import assert from "node:assert/strict";
import { breakdown } from "../../shared/contracts/dist/index.js";
const expense = (kind, amount, replacement = 0) => ({
  day: "2024-02-02",
  kind,
  amount,
  replacement,
});
const book = {
  daily: [
    { number: 1, total: 6000 },
    { number: 2, total: 5000 },
  ],
  sales: { owners: ["A", "B"] },
  costs: { owners: ["A", "B"] },
  rows: [
    expense("loss", 100, 600),
    expense("purchase", 700),
    expense("ad", 500),
    expense("renewal", 200),
    { ...expense("loss", 99, 999), void: "error" },
  ],
};
test("Daily allocations reconcile to the branch, including exactly one replacement", () => {
  const result = breakdown(book);
  assert.deepEqual(result.totals, {
    sales: 11000,
    purchase: 1300,
    loss: 100,
    ad: 500,
    renewal: 200,
    net: 8900,
  });
  assert.deepEqual(
    result.people.map((p) => [p.id, p.net]),
    [
      ["A", 6000],
      ["B", 3600],
      ["", -700],
    ],
  );
  const summary = breakdown({
    ...book,
    rows: [],
    buckets: book.rows.slice(0, 4),
  });
  assert.deepEqual(summary.totals, result.totals);
  assert.deepEqual(summary.people, result.people);
});
test("Changing allocation never rewrites receipts or multiplies common costs", () => {
  const shared = { owners: ["", ""] };
  const single = { owners: ["B", "B"] };
  for (const sales of [shared, single, book.sales])
    for (const costs of [shared, single, book.costs]) {
      const result = breakdown({ ...book, sales, costs });
      assert.equal(result.totals.net, 8900);
      assert.equal(
        result.people.reduce((sum, p) => sum + p.net, 0),
        8900,
      );
      assert.equal(result.people.find((p) => p.id === "").ad, 500);
    }
});
