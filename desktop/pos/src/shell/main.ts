import { begin, view } from "./position.js";
import { watchPreparation } from "./preparation.js";
import { watchOrders } from "./orders.js";
import { mountDevices } from "./devices.js";
import type { StaffSession } from "@cafe/contracts";
import { staffClient, StaffFailure } from "../connectivity/staff.js";
import { ar } from "./ar.js";
const stationName = (window as Window & { cafeStationName?: string })
  .cafeStationName;
const desktop = "cafeNavigation" in window;
if (desktop) document.documentElement.dataset.station = "true";
if (desktop) document.querySelector("aside .logo")?.remove();
if (stationName && !desktop) {
  const logo = new Image(34, 34);
  logo.src = "/station-logo.png";
  logo.alt = "";
  document.querySelector(".brand-mark")?.replaceChildren(logo);
  const text = document.querySelector(".brand-text");
  if (text?.firstChild) text.firstChild.textContent = stationName;
}
if (stationName) {
  document.title = stationName;
  const sample = document.querySelector("#ticket > strong");
  if (sample?.textContent === ar.brand) sample.textContent = stationName;
}
const api = staffClient(
  window.fetch.bind(window),
  () => document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
);
function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error("Missing element " + id);
  return node as T;
}
const error = el("error"),
  logout = el("logout"),
  retry = el("retry"),
  branches = el("branches");
const devices = mountDevices(el);
let reconnectTimer: number | undefined;
let failures = 0;
function scheduleReconnect(delay: number) {
  window.clearTimeout(reconnectTimer);
  if (logoutPending || !navigator.onLine) return;
  reconnectTimer = window.setTimeout(() => {
    if (logoutPending || !navigator.onLine) return;
    if (busy) {
      scheduleReconnect(500);
      return;
    }
    status("server", ar.reconnecting, false);
    void run(async () => {
      const state = await api.session();
      await render(state);
    });
  }, delay);
}
let busy = false,
  logoutPending = false,
  signedIn = false;
function status(id: string, text: string, ok: boolean) {
  const item = el(id);
  item.textContent = text;
  item.classList.toggle("ok", ok);
}
let stopOrders: (() => void) | undefined;
const workspace = el("workspace");
let resumePrep = false;
function switchView(id: string, notify = true) {
  resumePrep = false;
  view.page = id;
  document.body.dataset.view = id;
  if (notify) workspace.dispatchEvent(new Event("viewchange"));
  for (const button of workspace.children)
    button.setAttribute("aria-pressed", String(button.id === "show-" + id));
  document.querySelector("h1")!.textContent =
    id === "orders"
      ? ar.live
      : id === "prep"
        ? ar.preparation
        : id === "devices"
          ? ar.equipment
          : ar.shift;
}
for (const id of ["orders", "prep", "devices"])
  el("show-" + id).onclick = () => switchView(id);
new MutationObserver(() => {
  if (el("preparation").hidden && document.body.dataset.view === "prep")
    switchView("orders");
}).observe(el("preparation"), {
  attributes: true,
  attributeFilter: ["hidden"],
});
function panel(id: string) {
  stopOrders?.();
  workspace.hidden = id !== "ready";
  switchView(id === "ready" ? "orders" : "");
  stopOrders = undefined;
  devices(id === "ready");
  if (id !== "recover") {
    failures = 0;
    window.clearTimeout(reconnectTimer);
  }
  for (const section of ["choose", "ready", "recover"])
    el(section).hidden = section !== id;
  logout.hidden = !signedIn || logoutPending;
  el("heading").textContent =
    id === "choose" ? ar.choose : id === "ready" ? ar.confirmed : ar.employee;
  el("intro").textContent =
    id === "choose" ? ar.allowed : id === "ready" ? ar.details : ar.intro;
  el("check").hidden = logoutPending;
}
function showLogin() {
  signedIn = false;
  panel("");
  location.replace(
    document.documentElement.dataset.owner ? "/owner/" : "/manage/",
  );
}
el("management").onclick = () =>
  location.replace(
    document.documentElement.dataset.owner ? "/owner/" : "/manage/",
  );
async function render(session: StaffSession, choose = false) {
  status("server", ar.connected, true);
  if (!session.authenticated) {
    showLogin();
    return;
  }
  signedIn = true;
  el("management").hidden = !session.management;
  branches.replaceChildren();
  status("account", ar.active, true);
  const current = session.branches.find(
    (b) => b.branch_id === session.selected,
  );
  status("branch", current?.name ?? ar.waiting, !!current);
  const restore = begin(current?.branch_id ?? "");
  if (current && !choose && restore.page !== "choose") {
    const verified = await api.read(current.branch_id);
    el("confirmed").textContent = desktop
      ? verified.name
      : current.tenant + " · " + verified.name;
    el("switch").hidden = session.branches.length < 2;
    workspace.dataset.stationScope = current.branch_id;
    panel("ready");
    if (restore.page === "devices") switchView("devices");
    resumePrep = restore.page === "prep";
    const stopQueue = watchOrders(el("orders"), current.branch_id);
    const stopPrep = watchPreparation(
      el("preparation"),
      current.branch_id,
      workspace,
      () => {
        if (resumePrep) switchView("prep", false);
      },
    );
    stopOrders = () => {
      stopQueue();
      stopPrep();
    };
    return;
  }
  el("confirmed").textContent = "";
  el("empty").hidden = session.branches.length > 0;
  for (const b of session.branches) {
    const button = document.createElement("button"),
      name = document.createElement("b"),
      tenant = document.createElement("span");
    name.textContent = b.name;
    tenant.textContent = b.tenant;
    button.append(name, tenant);
    button.setAttribute("aria-pressed", String(b === current));
    button.onclick = () =>
      void run(async () => {
        await api.select({ branch_id: b.branch_id });
        const fresh = await api.session();
        if (!fresh.authenticated || fresh.selected !== b.branch_id)
          throw new StaffFailure(404);
        await render(fresh);
      });
    branches.append(button);
  }
  panel("choose");
  view.page = "choose";
}
function recover() {
  status("server", ar.offline, false);
  status("account", ar.waiting, false);
  status("branch", ar.waiting, false);
  el("management").hidden = true;
  branches.replaceChildren();
  el("confirmed").textContent = "";
  error.textContent = logoutPending ? ar.failedLogout : ar.network;
  retry.textContent = logoutPending ? ar.retryLogout : ar.retry;
  panel("recover");
  scheduleReconnect(Math.min(30000, 1000 * 2 ** Math.min(failures++, 5)));
}
async function run(action: () => Promise<void>) {
  if (busy) return;
  busy = true;
  el("devices").inert = true;
  error.classList.remove("success");
  error.textContent = "";
  el("loading").hidden = false;
  el("work").inert = true;
  el("work").setAttribute("aria-busy", "true");
  try {
    await action();
  } catch (reason) {
    if (
      reason instanceof StaffFailure &&
      [401, 403, 404].includes(reason.status) &&
      !logoutPending
    ) {
      try {
        await render(await api.session(), true);
        error.textContent = signedIn ? ar.denied : ar.expired;
      } catch {
        recover();
      }
    } else recover();
  } finally {
    busy = false;
    el("devices").inert = false;
    if (!navigator.onLine && !logoutPending && !el("ready").hidden) recover();
    el("work").inert = false;
    el("work").setAttribute("aria-busy", "false");
    el("loading").hidden = true;
    if (!retry.hidden && !el("recover").hidden) retry.focus();
    else if (!el("ready").hidden) el("confirmed").focus();
    else el("heading").focus();
  }
}
async function exitSession() {
  logoutPending = true;
  await api.logout();
  logoutPending = false;
  try {
    for (let i = sessionStorage.length - 1; i >= 0; i--) {
      const k = sessionStorage.key(i);
      if (k && k.startsWith("cafe.pos.draft:")) sessionStorage.removeItem(k);
    }
  } catch {
    // Ignore storage restriction on logout cleanup.
  }
  showLogin();
  error.classList.add("success");
  error.textContent = ar.signedOut;
  status("server", ar.connected, true);
}
logout.onclick = () => void run(exitSession);
retry.onclick = () =>
  void run(async () => {
    if (logoutPending) {
      await api.session();
      await exitSession();
    } else await render(await api.session());
  });
el("switch").onclick = el("refresh").onclick = () =>
  void run(async () => render(await api.session(), true));
el("check").onclick = () => void run(async () => render(await api.session()));
window.addEventListener("offline", () => {
  if (!busy && !logoutPending && signedIn) recover();
  else status("server", ar.offline, false);
});
window.addEventListener("online", () => {
  if (logoutPending) return;
  scheduleReconnect(150);
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
void run(async () => render(await api.session()));
