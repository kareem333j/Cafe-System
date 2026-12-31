import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { resolve } from "node:path";

const home = resolve(".cafe-local");
const data = resolve(home, "data");
const profile = JSON.parse(
  readFileSync(resolve(home, "connection.json"), "utf8"),
);
const env = { ...process.env };
for (const key of [
  "PGHOST",
  "PGPORT",
  "PGDATABASE",
  "PGUSER",
  "PGPASSWORD",
  "DJANGO_SECRET_KEY",
  "CAFE_CUSTOMER_INDEX_KEY",
  "CAFE_CUSTOMER_PHONE_KEY",
]) {
  if (typeof profile[key] !== "string" || !profile[key])
    throw new Error("Incomplete local database profile");
  env[key] = profile[key];
}
if (
  env.PGHOST !== "127.0.0.1" ||
  env.PGPORT !== "57421" ||
  env.PGUSER !== "cafe_dev" ||
  env.PGDATABASE !== "cafe_dev"
)
  throw new Error("Unexpected local database target");
const ctl = resolve(
  process.env.ProgramFiles ?? "C:/Program Files",
  "PostgreSQL/17/bin/pg_ctl.exe",
);
function run(command, args, stdio = "inherit") {
  const result = spawnSync(command, args, { env, stdio, windowsHide: true });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}
const status = spawnSync(ctl, ["status", "-D", data], {
  stdio: "ignore",
  windowsHide: true,
});
if (status.status === 3) {
  run(
    ctl,
    [
      "start",
      "-w",
      "-D",
      data,
      "-l",
      resolve(home, "log"),
      "-o",
      "-p 57421 -h 127.0.0.1",
    ],
    "ignore",
  );
} else if (status.status !== 0)
  throw new Error("Cannot check local PostgreSQL 17 status");
const python = ["run", "--directory", "backend", "--locked", "python"];
if (process.argv[2] === "backup") {
  run("uv", [...python, "manage.py", "cafe_backup", ...process.argv.slice(3)]);
  process.exit(0);
}
run("uv", [...python, "manage.py", "migrate", "--noinput"]);
const pairing = resolve(home, "Station.cafedesk");
if (!existsSync(pairing))
  writeFileSync(
    pairing,
    "http://localhost:8000\n" + randomBytes(32).toString("hex") + "\n",
    { flag: "wx", mode: 0o600 },
  );
const [origin, key] = readFileSync(pairing, "utf8").trim().split(/\r?\n/);
if (origin !== "http://localhost:8000" || !/^[a-f0-9]{64}$/.test(key))
  throw new Error("Invalid local station profile");
env.CAFE_DESKTOP_KEYS = key;
if (process.argv[2] === "seller")
  run("uv", [...python, "manage.py", "create_seller"]);
if (process.argv[2] === "reset-seller")
  run("uv", [...python, "manage.py", "create_seller", "--reset"]);
if (process.argv[2] === "serve") {
  env.CAFE_SERVER_BACKUPS = resolve(home, "server-vault");
  run("uv", [...python, "preview.py", "--photos"]);
}
