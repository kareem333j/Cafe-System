import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
const load = async (p) => JSON.parse(await readFile(p, "utf8"));
const index = await load("CafeSys-Handoff/index.json");
const get = async (id) =>
  load("CafeSys-Handoff/" + index.screens.find((s) => s.id === id).path);
test("design journey: private QR has no switch and public QR offers only available tables", async () => {
  assert.deepEqual(
    (await get("11:157")).links.map((l) => l.to),
    ["11:158"],
  );
  assert.deepEqual(
    (await get("11:161")).links.map((l) => l.to),
    ["5:4636"],
  );
  const choices = async (id) => (await get(id)).links.map((l) => l.label);
  const available = ["Table ١", "Table ٦", "Table ٨", "Table ١٠"];
  assert.deepEqual(await choices("11:162"), available);
  assert.deepEqual(await choices("12:375"), available);
  assert.deepEqual(await choices("12:376"), [...available, "Table ١٢"]);
});
test("design journey: cashier checkout, confirmation and guest preview", async () => {
  for (const [a, b] of [
    ["4:3759", "12:4492"],
    ["12:4492", "4:3759"],
    ["12:4492", "12:4382"],
    ["12:4382", "12:4665"],
  ]) {
    assert.ok(
      (await get(a)).links.some((l) => l.to === b),
      a + " -> " + b,
    );
  }
});
