import { remember, takeView } from "../position.js";
import { resume } from "../orders/track.js";
import { account } from "../identity/entry.js";
import type { ScanCommand, Selection, Seat } from "@cafe/contracts";
import { t } from "./ar.js";
const root = document.querySelector("main")!;
document.title = t.title;
const code = location.hash.slice(1);
const site = /^\/api\/v1\/([a-z0-9-]+)\/menu$/.exec(location.pathname)?.[1];
if (!site) {
  if (code) takeView("");
  history.replaceState(history.state, "", location.pathname);
}
function add<K extends keyof HTMLElementTagNameMap>(tag: K, text: string) {
  const el = document.createElement(tag);
  el.textContent = text;
  root.append(el);
  return el;
}
function action(text: string, click: () => void) {
  const button = add("button", text);
  button.onclick = click;
}
function header(data: Selection) {
  root.classList.remove("menu");
  root.replaceChildren();
  add("h2", data.tenant);
  if (!data.table) add("p", data.branch);
}
function number(seat: Seat) {
  const tile = add("div", t.table + " ");
  const value = document.createElement("strong");
  value.textContent = String(seat.number);
  tile.append(value);
  add("p", seat.area);
}
function select(data: Selection, seat: Seat) {
  header(data);
  remember(() => ({ scope: "seats", seat: seat.id }));
  number(seat);
  action(t.confirm, () => void load({ nonce: data.nonce, table: seat.id }));
  action(t.back, () => draw(data));
}
function draw(data: Selection) {
  header(data);
  if (data.table) {
    number({ ...data.table, area: data.branch + " / " + data.table.area });
    account(root, data, () => void load());
    return;
  }
  remember(() => ({}));
  const view = takeView("seats");
  const selected = data.available.find((s) => s.id === view.seat);
  if (selected) return select(data, selected);
  add("h1", t.choose);
  add("p", data.available.length ? t.help : t.none);
  const seats = add("section", "");
  seats.className = "seats";
  for (const seat of data.available) {
    const button = document.createElement("button"),
      area = document.createElement("small");
    button.setAttribute(
      "aria-label",
      t.table + " " + seat.number + " · " + seat.area,
    );
    button.textContent = String(seat.number);
    area.textContent = seat.area + " · " + t.available;
    button.append(area);
    button.onclick = () => select(data, seat);
    seats.append(button);
  }
  action(t.refresh, () => void load());
}
async function load(command?: ScanCommand) {
  root.replaceChildren();
  add("p", t.loading);
  try {
    const path = "/api/v1/scan/";
    if (command && "token" in command) {
      const init = await fetch(path + "?init=1", {
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
      });
      if (!init.ok) throw new Error("init");
    }
    const response = await fetch(path, {
      cache: "no-store",
      mode: "same-origin",
      redirect: "error",
      signal: AbortSignal.timeout(10000),
      ...(command
        ? {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken":
                document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
            },
            body: JSON.stringify(command),
          }
        : {}),
    });
    root.replaceChildren();
    if (response.status === 409) {
      add("h1", t.busy);
      action(t.refresh, () => void load());
      return;
    }
    if (response.status === 403 || response.status === 400) {
      add("h1", t.invalid);
      return;
    }
    if (!response.ok) throw new Error("scan");
    const data: Selection | { mode: null } = await response.json();
    if (!data.mode) {
      add("h1", t.scan);
      return;
    }
    draw(data);
  } catch {
    root.replaceChildren();
    add("h1", t.offline);
    action(t.retry, () => void load(command));
  }
}
if (site) {
  void import("../catalog/public.js")
    .then(({ browse }) => browse(root, site))
    .catch(() => {
      add("h1", t.offline);
      action(t.retry, () => location.reload());
    });
} else if (!resume(root, !!code)) void load(code ? { token: code } : undefined);

window.addEventListener("hashchange", () => {
  if (location.hash) location.reload();
});
