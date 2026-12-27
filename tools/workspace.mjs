import { readdir, readFile, access, mkdir, writeFile } from "node:fs/promises";
import { strict as assert } from "node:assert";
import { allowed, violation } from "./boundaries.mjs";
const json = async (file) => JSON.parse(await readFile(file, "utf8"));
const modules = await json("docs/modules.json");
const screens = await json("docs/design/screens.json");
const exported = await json("CafeSys-Handoff/index.json");
const paths = {
  menu: "frontend/menu",
  admin: "frontend/admin",
  pos: "desktop/pos",
  "ui-tokens": "shared/ui-tokens",
};
const ids = new Set(modules.map((m) => m.id));
assert.equal(ids.size, modules.length, "Duplicate domain");
const screenIds = new Map(screens.map((s) => [s.id, s]));
assert.equal(screenIds.size, screens.length, "Duplicate mapping");
assert.equal(screens.length, exported.screens.length);
for (const m of modules) {
  const base = "backend/core/src/modules/" + m.id;
  for (const layer of [
    "domain",
    "application",
    "transport",
    "infrastructure",
    "tests",
  ])
    await access(base + "/" + layer);
  await access("shared/contracts/src/" + m.id + "/README.md");
}
for (const s of exported.screens) {
  const row = screenIds.get(s.id);
  assert.ok(row, "Unmapped " + s.id);
  assert.equal(row.name, s.name);
  assert.equal(row.source, "CafeSys-Handoff/" + s.path);
  assert.equal(row.url, s.figma);
  assert.ok(ids.has(row.module) || row.module === "brand");
  assert.ok(Object.hasOwn(paths, row.app));
  assert.equal(
    row.path,
    row.app === "ui-tokens"
      ? "shared/ui-tokens/src"
      : paths[row.app] + "/src/features/" + row.module,
  );
  await access(
    row.path + (row.app === "ui-tokens" ? "/index.ts" : "/README.md"),
  );
  assert.equal((await json(row.source)).id, row.id);
  for (const to of s.targets)
    assert.ok(screenIds.has(to), "Unknown destination " + to);
}
const units = Object.keys(allowed).filter(
  (unit) => !unit.startsWith("backend/"),
);
for (const file of [
  "backend/api/asgi.py",
  "backend/worker/__init__.py",
  "backend/core/src/modules",
  "backend/pyproject.toml",
  "backend/uv.lock",
])
  await access(file);
const actual = [];
for (const root of ["frontend", "desktop", "shared"]) {
  for (const entry of await readdir(root, { withFileTypes: true })) {
    if (entry.isDirectory() && !["node_modules", "dist"].includes(entry.name))
      actual.push(root + "/" + entry.name);
  }
}
assert.deepEqual(actual.sort(), [...units].sort(), "Unregistered workspace");
for (const unit of units) {
  const manifest = await json(unit + "/package.json");
  assert.equal(manifest.name, "@cafe/" + unit.split("/")[1]);
  const deps = Object.keys({
    ...manifest.dependencies,
    ...manifest.devDependencies,
    ...manifest.optionalDependencies,
    ...manifest.peerDependencies,
  });
  if (unit !== "shared/config") {
    const ts = await json(unit + "/tsconfig.json");
    const names = ts.references.map(
      (ref) => "@cafe/" + ref.path.split("/").at(-1),
    );
    assert.deepEqual(
      names.sort(),
      deps.filter((d) => d.startsWith("@cafe/")).sort(),
      unit + " reference mismatch",
    );
  }
  for (const dep of deps)
    assert.equal(
      violation(unit + "/src/index.ts", dep),
      undefined,
      unit + " -> " + dep,
    );
}
const summary = {
  workspaces: units.length,
  modules: modules.length,
  frames: screens.length,
  byModule: Object.fromEntries(
    [...ids].map((id) => [
      id,
      screens.filter((s) => s.module === id).map((s) => s.id),
    ]),
  ),
};
if (process.argv[2] === "build") {
  await mkdir("dist", { recursive: true });
  await writeFile(
    "dist/workspace.json",
    JSON.stringify(summary, null, 2) + "\n",
  );
}
console.log(
  "Validated",
  summary.workspaces,
  "workspaces,",
  summary.modules,
  "modules,",
  summary.frames,
  "design frames",
);
