import { view as position } from "./position.js";
import type {
  Station,
  WorkTicket,
  WorkCommand,
  WorkLine,
} from "@cafe/contracts";
import { ar as a, desk } from "./ar.js";

const titles = {
  bar: a.prepBar,
  kitchen: a.prepKitchen,
  handoff: a.prepHandoff,
};
const stages = {
  waiting: a.prepQueued,
  preparing: a.prepStarted,
  ready: a.prepReady,
  served: a.prepServed,
};
const actions = {
  start: a.prepStart,
  finish: a.prepFinish,
  serve: a.prepServe,
};
function node<K extends keyof HTMLElementTagNameMap>(tag: K, label = "") {
  const el = document.createElement(tag);
  el.textContent = label;
  return el;
}
function button(label: string, fn: () => void) {
  const el = node("button", label);
  el.type = "button";
  el.onclick = fn;
  return el;
}
function picture(line: WorkLine, url: string) {
  const frame = node("picture");
  function load() {
    const img = node("img");
    img.width = 96;
    img.height = 96;
    img.alt = line.name;
    img.loading = "lazy";
    img.onerror = () => frame.replaceChildren(button(a.prepRetry, load));
    img.src =
      line.image === "private"
        ? url + line.index + "/image/"
        : "/menu/media/" + line.image + "-160.webp";
    frame.replaceChildren(img);
  }
  load();
  return frame;
}
export function watchPreparation(
  root: HTMLElement,
  branch: string,
  workspace: HTMLElement,
  onReady: () => void,
) {
  let changedView = false;
  function onView() {
    clear();
    message.textContent = a.prepLoading;
    if (busy) changedView = true;
    else void sync();
  }
  workspace.addEventListener("viewchange", onView);
  const base = "/api/v1/staff/" + branch + "/preparation/";
  const nav = node("nav"),
    message = node("p", a.prepLoading),
    board = node("section"),
    refresh = button(a.prepRefresh, () => void sync());
  const heading = node("section");
  heading.append(node("h2", a.preparation), refresh);
  nav.setAttribute("aria-label", a.prepMenu);
  message.role = "status";
  board.className = "tickets";
  root.replaceChildren(heading, nav, message, board);
  let station: Station | undefined,
    stopped = false,
    busy = false,
    timer: number | undefined,
    rendered = "";
  const attempts = new Map<string, string>();
  function clear() {
    board.replaceChildren();
    rendered = "";
  }
  function select(s: Station) {
    if (busy) return;
    station = s;
    position.station = s;
    clear();
    message.textContent = a.prepLoading;
    for (const el of nav.children)
      el.setAttribute("aria-pressed", String(el.textContent === titles[s]));
    void sync();
  }
  function ticket(t: WorkTicket, view: Station) {
    const card = node("article"),
      title = node(
        "h3",
        (t.table ? a.tableOrder + " " + t.table : desk.counter) +
          " · " +
          t.id.slice(0, 8),
      );
    card.append(
      title,
      node(
        "time",
        new Date(t.created).toLocaleTimeString("ar-EG", {
          hour: "2-digit",
          minute: "2-digit",
        }),
      ),
    );
    if (view === "handoff") {
      const waiting = new Set(
        t.lines
          .filter((l) => l.state === "waiting" || l.state === "preparing")
          .map((l) => titles[l.station]),
      );
      card.append(
        node(
          "strong",
          waiting.size
            ? a.prepWait + " · " + [...waiting].join("، ")
            : a.prepComplete,
        ),
      );
    }
    for (const l of t.lines) {
      const row = node("section"),
        info = node("section");
      row.className = "workline";
      if (l.image) row.append(picture(l, base + view + "/" + t.id + "/"));
      info.append(
        node("b", l.quantity + " × " + l.name + (l.size ? " · " + l.size : "")),
        node("p", titles[l.station] + " · " + stages[l.state]),
      );
      for (const [name, n] of Object.entries(l.extras))
        info.append(
          node(
            "p",
            name === l.milk ? a.milk + " · " + name : "+ " + n + " × " + name,
          ),
        );
      if (l.note) info.append(node("strong", a.prepNote + " · " + l.note));
      if (l.allergens)
        info.append(node("strong", a.prepAllergens + " · " + l.allergens));
      row.append(info);
      const action =
        view === "handoff"
          ? l.state === "ready"
            ? "serve"
            : null
          : l.state === "waiting"
            ? "start"
            : "finish";
      if (action) {
        const btn = button(
          actions[action],
          () =>
            void sync({ id: t.id, index: l.index, version: l.version, action }),
        );
        btn.className = "primary";
        btn.setAttribute(
          "aria-label",
          actions[action] +
            " · " +
            l.name +
            " · " +
            a.tableOrder +
            " " +
            t.table,
        );
        row.append(btn);
      }
      card.append(row);
    }
    if (t.lines.length > 1) {
      const action =
        view === "handoff"
          ? "serve"
          : t.lines.some((line) => line.state === "waiting")
            ? "start"
            : "finish";
      if (
        action !== "serve" ||
        t.lines.every((l) => l.state === "ready" || l.state === "served")
      ) {
        const bulk = button(
          view === "handoff"
            ? desk.serve
            : action === "start"
              ? a.batchStart
              : a.batchFinish,
          () => void sync({ id: t.id, version: t.version, action, all: true }),
        );
        bulk.className = "primary";
        card.prepend(bulk);
      }
    }
    return card;
  }
  async function sync(command?: WorkCommand) {
    if (stopped || busy) return;
    clearTimeout(timer);
    busy = true;
    const signature = JSON.stringify(command);
    const key = command ? (attempts.get(signature) ?? crypto.randomUUID()) : "";
    if (command) attempts.set(signature, key);
    const options: RequestInit = {
      cache: "no-store",
      redirect: "error",
      mode: "same-origin",
    };
    const request = (path: string, init: RequestInit = {}) =>
      fetch(base + path, {
        ...options,
        ...init,
        signal: AbortSignal.timeout(10000),
      });
    // All reads can race a click, including manual refresh and polling.
    const controls = Array.from(root.querySelectorAll("button")).filter(
      (b) => !b.disabled,
    );
    for (const control of controls) control.disabled = true;
    try {
      let changed = false;
      if (!station) {
        const response = await request("");
        if (stopped) return;
        if (!response.ok) throw Error("stations");
        const { stations }: { stations: Station[] } = await response.json();
        if (stopped) return;
        station = stations.find((s) => s === position.station) ?? stations[0];
        root.hidden = !station;
        if (!station) return;
        position.station = station;
        onReady();
        nav.replaceChildren(
          ...stations.map((s) => {
            const b = button(titles[s], () => select(s));
            b.disabled = true;
            controls.push(b);
            b.setAttribute("aria-pressed", String(s === station));
            return b;
          }),
        );
      }
      if (!command && document.body.dataset.view !== "prep") return;
      const path = station + "/";
      if (command) {
        const result = await request(path, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken":
              document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
            "Idempotency-Key": key,
          },
          body: signature,
        });
        if (stopped) return;
        if (!result.ok && result.status !== 409 && result.status !== 403)
          throw Error("transition");
        attempts.delete(signature);
        changed = result.status === 409;
      }
      const response = await request(path);
      if (stopped) return;
      if (response.status === 403) {
        clear();

        station = undefined;
        nav.replaceChildren();
        message.textContent = a.prepDenied;
        return;
      }
      if (!response.ok) throw Error("station");
      const { tickets }: { tickets: WorkTicket[] } = await response.json();
      if (stopped) return;
      if (changedView) return;
      const next = JSON.stringify(tickets);
      if (rendered !== next) {
        const view = station;
        board.replaceChildren(...tickets.map((t) => ticket(t, view)));
        rendered = next;
      }
      message.textContent = changed
        ? a.prepChanged
        : tickets.length
          ? ""
          : a.prepEmpty;
    } catch {
      if (!stopped) {
        root.hidden = false;
        clear();

        message.textContent = a.prepOffline;
      }
    } finally {
      busy = false;
      if (!stopped) {
        for (const control of controls) control.disabled = false;
        if (changedView) {
          changedView = false;
          void sync();
        } else if (!root.hidden)
          timer = window.setTimeout(() => void sync(), 5000);
      }
    }
  }
  void sync();
  return () => {
    workspace.removeEventListener("viewchange", onView);

    stopped = true;
    clearTimeout(timer);
    root.hidden = true;
    root.replaceChildren();
  };
}
