import test from "node:test";
import assert from "node:assert/strict";
import { violation } from "../../tools/boundaries.mjs";
import { ESLint } from "eslint";
const check = (layer, src) =>
  violation("backend/core/src/modules/orders/" + layer + "/rule.ts", src);
test("domain rules do not import adapters, packages or sibling modules", () => {
  assert.ok(check("domain", "../infrastructure/db.js"));
  assert.ok(check("domain", "@cafe/contracts"));
  assert.ok(check("application", "../../billing/domain/check.js"));
  assert.ok(check("transport", "../domain/price.js"));
  assert.ok(check("application", "../infrastructure/sql.js"));
  assert.equal(check("application", "../domain/item.js"), undefined);
  assert.equal(check("infrastructure", "../application/port.js"), undefined);
});
test("ESLint enforces separation in a real TypeScript source", async () => {
  const lint = new ESLint();
  const [result] = await lint.lintText(
    'export * from "@cafe/core"; export * from "../../admin/src/index.js"; export * from "@cafe/contracts";',
    { filePath: "frontend/menu/src/sample.ts" },
  );
  assert.equal(
    result.messages.filter((m) => m.ruleId === "cafe/boundaries").length,
    2,
  );
});

test("web, desktop, devices and server are separate build targets", () => {
  for (const [app, dep] of [
    ["frontend/admin", "@cafe/pos"],
    ["frontend/menu", "@cafe/devices"],
    ["frontend/admin", "@cafe/core"],
    ["desktop/pos", "@cafe/admin"],
    ["desktop/pos", "@cafe/core"],
    ["desktop/devices", "@cafe/pos"],
    ["backend/api", "@cafe/pos"],
    ["shared/contracts", "@cafe/devices"],
    ["desktop/pos", "../../../backend/core/src/index.js"],
  ])
    assert.ok(violation(app + "/src/index.ts", dep), app + " -> " + dep);
  assert.equal(
    violation("desktop/pos/src/index.ts", "@cafe/devices"),
    undefined,
  );
  assert.equal(
    violation("frontend/admin/src/index.ts", "@cafe/contracts"),
    undefined,
  );
});
