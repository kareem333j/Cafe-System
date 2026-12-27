import type { StaffSession } from "@cafe/contracts";
import { staffClient, StaffFailure } from "../connectivity/staff.js";
import { ar } from "./ar.js";
const api = staffClient(
  window.fetch.bind(window),
  () => document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
);
function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error("Missing element " + id);
  return node as T;
}
const username = el<HTMLInputElement>("username"),
  password = el<HTMLInputElement>("password"),
  form = el<HTMLFormElement>("login"),
  error = el("error"),
  logout = el("logout"),
  retry = el("retry"),
  branches = el("branches");
let busy = false,
  logoutPending = false,
  signedIn = false,
  retryAt = 0;
function status(id: string, text: string, ok: boolean) {
  const item = el(id);
  item.textContent = text;
  item.classList.toggle("ok", ok);
}
function panel(id: string) {
  for (const section of ["login", "choose", "ready", "recover"])
    el(section).hidden = section !== id;
  logout.hidden = !signedIn || logoutPending;
  el("heading").textContent =
    id === "choose" ? ar.choose : id === "ready" ? ar.confirmed : ar.employee;
  el("intro").textContent =
    id === "choose" ? ar.allowed : id === "ready" ? ar.details : ar.intro;
  el("check").hidden = logoutPending;
}
function mask() {
  password.type = "password";
  el("reveal").setAttribute("aria-label", ar.show);
  el("reveal").setAttribute("aria-pressed", "false");
}
function showLogin() {
  signedIn = false;
  branches.replaceChildren();
  form.reset();
  mask();
  status("account", ar.waiting, false);
  status("branch", ar.waiting, false);
  el("confirmed").textContent = "";
  panel("login");
}
async function render(session: StaffSession, choose = false) {
  status("server", ar.connected, true);
  if (!session.authenticated) {
    showLogin();
    return;
  }
  signedIn = true;
  form.reset();
  mask();
  branches.replaceChildren();
  status("account", ar.active, true);
  const current = session.branches.find(
    (b) => b.branch_id === session.selected,
  );
  status("branch", current?.name ?? ar.waiting, !!current);
  if (current && !choose) {
    const verified = await api.read(current.branch_id);
    el("confirmed").textContent = current.tenant + " · " + verified.name;
    el("switch").hidden = session.branches.length < 2;
    panel("ready");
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
}
function recover() {
  status("server", ar.offline, false);
  status("account", ar.waiting, false);
  status("branch", ar.waiting, false);
  password.value = "";
  mask();
  branches.replaceChildren();
  el("confirmed").textContent = "";
  error.textContent = logoutPending ? ar.failedLogout : ar.network;
  retry.textContent = logoutPending ? ar.retryLogout : ar.retry;
  panel("recover");
}
function cooldown() {
  const remaining = Math.ceil((retryAt - Date.now()) / 1000);
  el<HTMLButtonElement>("submit").disabled = remaining > 0 || busy;
  if (remaining > 0) {
    if (!form.hidden)
      error.textContent = ar.throttle + " " + remaining + " " + ar.seconds;
    window.setTimeout(cooldown, 1000);
  } else if (error.textContent?.startsWith(ar.throttle)) error.textContent = "";
}
async function run(action: () => Promise<void>) {
  if (busy) return;
  busy = true;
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
      reason.status === 429 &&
      !form.hidden &&
      !logoutPending
    ) {
      retryAt = Date.now() + reason.delay * 1000;
      password.value = "";
      mask();
      cooldown();
    } else if (
      reason instanceof StaffFailure &&
      reason.status === 401 &&
      !signedIn &&
      !logoutPending
    ) {
      password.value = "";
      mask();
      error.textContent = ar.invalid;
    } else if (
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
    el("work").inert = false;
    el("work").setAttribute("aria-busy", "false");
    el("loading").hidden = true;
    if (retryAt <= Date.now()) el<HTMLButtonElement>("submit").disabled = false;
    if (!form.hidden) (username.value ? password : username).focus();
    else if (!retry.hidden && !el("recover").hidden) retry.focus();
    else if (!el("ready").hidden) el("confirmed").focus();
    else el("heading").focus();
  }
}
async function exitSession() {
  logoutPending = true;
  await api.logout();
  logoutPending = false;
  showLogin();
  error.classList.add("success");
  error.textContent = ar.signedOut;
  status("server", ar.connected, true);
}
form.onsubmit = (e) => {
  e.preventDefault();
  if (busy || Date.now() < retryAt) return;
  void run(async () => {
    const pending = api.login({
      username: username.value,
      password: password.value,
    });
    password.value = "";
    mask();
    await render(await pending);
  });
};
el("reveal").onclick = () => {
  if (password.type === "text") {
    mask();
    return;
  }
  password.type = "text";
  el("reveal").setAttribute("aria-pressed", "true");
  el("reveal").setAttribute("aria-label", ar.hide);
};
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
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
void run(async () => render(await api.session()));
