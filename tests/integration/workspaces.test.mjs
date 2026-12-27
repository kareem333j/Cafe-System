import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { moduleIds } from "../../shared/contracts/dist/index.js";
import { features as menu } from "../../frontend/menu/dist/index.js";
import { features as admin } from "../../frontend/admin/dist/index.js";
import { features as pos } from "../../desktop/pos/dist/index.js";
import { brand } from "../../shared/ui-tokens/dist/index.js";
const json = async (p) => JSON.parse(await readFile(p, "utf8"));
test("compiled runtime packages and feature maps agree", async () => {
  const modules = await json("docs/modules.json");
  const screens = await json("docs/design/screens.json");
  assert.deepEqual(
    moduleIds,
    modules.map((m) => m.id),
  );
  for (const { id } of modules)
    assert.ok(
      await readFile("backend/core/src/modules/" + id + "/README.md", "utf8"),
    );
  for (const [app, features] of Object.entries({ menu, admin, pos })) {
    assert.deepEqual(
      new Set(features),
      new Set(screens.filter((s) => s.app === app).map((s) => s.module)),
    );
  }
});
test("shared palette matches Figma export", async () => {
  for (const token of (await json("CafeSys-Handoff/tokens.json")).brand)
    assert.equal(brand[token.name.split("/")[0].toLowerCase()], token.value);
});

test("customer, web admin and desktop own separate parts of the same visit", async () => {
  const screens = await json("docs/design/screens.json");
  for (const [id, owner] of [
    ["11:162", "frontend/menu"],
    ["4:2967", "frontend/admin"],
    ["4:3759", "desktop/pos"],
    ["12:4492", "desktop/pos"],
    ["3:27", "desktop/pos"],
    ["4:2488", "frontend/admin"],
    ["3:25", "desktop/pos"],
  ]) {
    const row = screens.find((s) => s.id === id);
    assert.ok(
      row.path.startsWith(owner + "/src/features/"),
      id + " -> " + owner,
    );
  }
});
