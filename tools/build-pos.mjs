import { readFile, writeFile, mkdir, copyFile } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { brand } from "../shared/ui-tokens/dist/index.js";
import { ar } from "../desktop/pos/dist/shell/ar.js";

const base = "desktop/pos/";
const output = base + "dist/site/";
const font = base + "node_modules/@fontsource-variable/alexandria/";
const files = ["index.html", "pos.css"];
const modules = [
  "shell/demo.js",
  "shell/position.js",
  "shell/showroom.js",
  "shell/devices.js",
  "shell/main.js",
  "shell/orders.js",
  "shell/controls.js",
  "shell/register.js",
  "shell/preparation.js",
  "shell/ar.js",
  "connectivity/staff.js",
];
for (const path of modules) {
  await mkdir(output + path.split("/")[0], { recursive: true });
  const source = await readFile(base + "dist/" + path, "utf8");
  await writeFile(
    output + path,
    source
      .replaceAll('"@cafe/contracts"', '"./pricing.js"')
      .replaceAll('"@cafe/devices"', '"../devices/index.js"'),
  );
  files.push(path);
}
// The unbundled POS maps runtime contract imports to this local module.
await writeFile(
  output + "shell/pricing.js",
  (
    await Promise.all(
      ["pricing/cart", "reload"].map((name) =>
        readFile("shared/contracts/dist/" + name + ".js", "utf8"),
      ),
    )
  ).join("\n"),
);
files.push("shell/pricing.js");
await mkdir(output + "devices", { recursive: true });
for (const file of ["index.js", "browser.js"]) {
  await copyFile("desktop/devices/dist/" + file, output + "devices/" + file);
  files.push("devices/" + file);
}
for (const subset of ["arabic", "latin"]) {
  await copyFile(
    font + "files/alexandria-" + subset + "-wght-normal.woff2",
    output + subset + ".woff2",
  );
  files.push(subset + ".woff2");
}
await copyFile(font + "LICENSE", output + "Alexandria-LICENSE.txt");
await copyFile(base + "src/shell/demo.html", output + "demo.html");
files.push("demo.html");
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
    (await readFile(base + "src/shell/pos.css", "utf8")) +
    "\n" +
    (await readFile("shared/ui-tokens/station.css", "utf8")) +
    "\n" +
    (await readFile("shared/ui-tokens/checks.css", "utf8")),
);
let raw = 0,
  compressed = 0;
for (const file of files) {
  const data = await readFile(output + file);
  raw += data.length;
  compressed += file.endsWith(".woff2") ? data.length : gzipSync(data).length;
}
console.log("POS assets including fonts (bytes)", { raw, compressed });
