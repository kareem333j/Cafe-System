import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { resolve } from "node:path";
import { crc32, deflateSync } from "node:zlib";

if (process.platform !== "win32") throw new Error("Build on Windows x64");
const cwd = resolve("desktop/pos/windows");
const output = resolve(cwd, "dist");
mkdirSync(output, { recursive: true });
function run(exe, ...args) {
  const result = spawnSync(exe, args, {
    cwd,
    stdio: "inherit",
    windowsHide: true,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(exe + " failed");
}
function sdk(name, version, sha) {
  const path = resolve(output, name + ".zip");
  if (!existsSync(path))
    run(
      "curl.exe",
      "-fsS",
      "--retry",
      "2",
      "https://api.nuget.org/v3-flatcontainer/" +
        name +
        "/" +
        version +
        "/" +
        name +
        "." +
        version +
        ".nupkg",
      "-o",
      path,
    );
  if (createHash("sha256").update(readFileSync(path)).digest("hex") !== sha)
    throw new Error("Unexpected SDK digest: " + name);
  const folder = resolve(output, name);
  mkdirSync(folder, { recursive: true });
  run("tar.exe", "-xf", path, "-C", folder);
  return folder;
}
const wix = sdk(
  "wix",
  "3.14.1",
  "15d50463c73dce31fbea5440ac33af47e92d54d4188166d207e9e39577b8fe0f",
);
const web = sdk(
  "microsoft.web.webview2",
  "1.0.2903.40",
  "ef128016dd1e51c59178c827ed5b8aa3322c57afa8675d930f8109505542ad74",
);
const libs = [
  "Microsoft.Web.WebView2.Core.dll",
  "Microsoft.Web.WebView2.WinForms.dll",
];
for (const name of libs)
  copyFileSync(resolve(web, "lib/net462", name), resolve(output, name));
for (const name of ["LICENSE.txt", "NOTICE.txt"])
  copyFileSync(resolve(web, name), resolve(output, "WebView2-" + name));
copyFileSync(
  resolve(web, "runtimes/win-x64/native/WebView2Loader.dll"),
  resolve(output, "WebView2Loader.dll"),
);

// Rasterize the station cup at 128px and embed a PNG frame in the Windows icon.
function icon() {
  const rows = [];
  for (let i = 0; i < 128; i++) {
    rows.push(0);
    for (let j = 0; j < 128; j++) {
      const x = (j + 0.5) / 4,
        y = (i + 0.5) / 4;
      const round =
        Math.hypot(
          Math.max(0, Math.abs(x - 16) - 9),
          Math.max(0, Math.abs(y - 16) - 9),
        ) <= 7;
      const cup =
        x >= 6 &&
        x <= 22 &&
        y >= 12 &&
        y <= 25 &&
        Math.hypot(Math.max(0, Math.abs(x - 14) - 2), Math.max(0, y - 19)) <= 6;
      const handle =
        x >= 21 && Math.abs(Math.hypot(x - 22, y - 17) - 3.6) < 1.2;
      const steam =
        y >= 5 &&
        y <= 9 &&
        [11, 16].some((a) => Math.abs(x - a - 0.55 * Math.sin(y)) < 1);
      rows.push(
        ...(cup || handle || steam ? [50, 26, 20] : [255, 211, 64]),
        round ? 255 : 0,
      );
    }
  }
  const int = (n) => {
    const b = Buffer.alloc(4);
    b.writeUInt32BE(n);
    return b;
  };
  function chunk(name, data) {
    const bytes = Buffer.concat([Buffer.from(name), data]);
    return Buffer.concat([int(data.length), bytes, int(crc32(bytes))]);
  }
  const png = Buffer.concat([
    Buffer.from("89504e470d0a1a0a", "hex"),
    chunk(
      "IHDR",
      Buffer.concat([int(128), int(128), Buffer.from([8, 6, 0, 0, 0])]),
    ),
    chunk("IDAT", deflateSync(Buffer.from(rows))),
    chunk("IEND", Buffer.alloc(0)),
  ]);
  const header = Buffer.from(
    "00000100010080800000010020000000000016000000",
    "hex",
  );
  header.writeUInt32LE(png.length, 14);
  writeFileSync(resolve(output, "station.ico"), Buffer.concat([header, png]));
}
icon();
writeFileSync(
  resolve(output, "cup.png"),
  readFileSync(resolve(output, "station.ico")).subarray(22),
);
run(
  resolve(
    process.env.SystemRoot,
    "Microsoft.NET/Framework64/v4.0.30319/csc.exe",
  ),
  "/nologo",
  "/target:winexe",
  "/platform:x64",
  "/optimize+",
  "/out:dist\\CafeStation.exe",
  "/win32icon:dist\\station.ico",
  "/r:System.Security.dll",
  "/r:System.Net.Http.dll",
  "/r:System.Web.Extensions.dll",
  ...libs.map((name) => "/r:dist\\" + name),
  "/resource:ar.txt,ar.txt",
  "/resource:dist\\cup.png,cup.png",
  "/resource:station-navigation.js,navigation.js",
  "Station.cs",
  "MenuDraft.cs",
  "/resource:chrome-ar.txt,chrome.txt",
  "WindowBar.cs",
  "ChromeStyle.cs",
  "IdentityCopy.cs",
  "Brand.cs",
  "TrialActivation.cs",
  "TrialDialog.cs",
);
run(
  resolve(wix, "tools/candle.exe"),
  "-nologo",
  "-arch",
  "x64",
  "-out",
  "dist\\Station.wixobj",
  "Station.wxs",
);
run(
  resolve(wix, "tools/light.exe"),
  "-nologo",
  "-out",
  "dist\\StationTemplate.msi",
  "dist\\Station.wixobj",
);
console.log(
  "MSI SHA-256",
  createHash("sha256")
    .update(readFileSync(resolve(output, "StationTemplate.msi")))
    .digest("hex"),
);

run(
  resolve(
    process.env.SystemRoot,
    "Microsoft.NET/Framework64/v4.0.30319/csc.exe",
  ),
  "/nologo",
  "/target:winexe",
  "/platform:x64",
  "/optimize+",
  "/out:dist\\CustomCafeSetup.exe",
  "/win32icon:dist\\station.ico",
  "/resource:dist\\StationTemplate.msi,Station.msi",
  "/resource:setup-ar.txt,setup.txt",
  "/resource:dist\\cup.png,cup.png",
  "/resource:setup-cafe.jpg,cafe.jpg",
  "SetupDesign.cs",
  "Setup.cs",
  "Package.cs",
  "/resource:chrome-ar.txt,chrome.txt",
  "WindowBar.cs",
  "ChromeStyle.cs",
  "IdentityCopy.cs",
  "Brand.cs",
);
console.log(
  "Setup SHA-256",
  createHash("sha256")
    .update(readFileSync(resolve(output, "CustomCafeSetup.exe")))
    .digest("hex"),
);
