import { readFile, writeFile, mkdir, copyFile } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { brand } from "../shared/ui-tokens/dist/index.js";
import { ar } from "../desktop/pos/dist/shell/ar.js";

const base = "desktop/pos/";
const output = base + "dist/site/";
const font = base + "node_modules/@fontsource-variable/alexandria/";
const files = ["index.html", "pos.css"];
const modules = ["shell/main.js", "shell/ar.js", "connectivity/staff.js"];
for (const path of modules) {
  await mkdir(output + path.split("/")[0], { recursive: true });
  await copyFile(base + "dist/" + path, output + path);
  files.push(path);
}
for (const subset of ["arabic", "latin"]) {
  await copyFile(
    font + "files/alexandria-" + subset + "-wght-normal.woff2",
    output + subset + ".woff2",
  );
  files.push(subset + ".woff2");
}
await copyFile(font + "LICENSE", output + "Alexandria-LICENSE.txt");
const html = await readFile(base + "src/shell/index.html", "utf8");
await writeFile(
  output + "index.html",
  html.replace(/{{(\w+)}}/g, (_, key) => {
    if (!Object.hasOwn(ar, key)) throw new Error("Missing translation " + key);
    return ar[key]
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll('"', "&quot;");
  }),
);
const vars = Object.entries(brand)
  .map(([key, value]) => "--" + key + ":" + value)
  .join(";");
await writeFile(
  output + "pos.css",
  ":root{" +
    vars +
    "}\n" +
    (await readFile(base + "src/shell/pos.css", "utf8")),
);
let raw = 0,
  compressed = 0;
for (const file of files) {
  const data = await readFile(output + file);
  raw += data.length;
  compressed += file.endsWith(".woff2") ? data.length : gzipSync(data).length;
}
console.log("POS assets including fonts (bytes)", { raw, compressed });
