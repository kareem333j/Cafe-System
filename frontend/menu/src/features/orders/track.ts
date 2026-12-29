import type {
  PublishedMenu,
  Bill,
  OrderResult,
  Ticket,
  Submission,
} from "@cafe/contracts";
import { amount, el, image } from "../catalog/display.js";
import { c } from "../catalog/ar.js";
import { t } from "../pricing/ar.js";
import { services } from "./service.js";
import { o, helpText as h } from "./ar.js";
const storage = "cafe.order.attempt";
function action(label: string, click: () => void) {
  const b = el("button", label);
  b.type = "button";
  b.onclick = click;
  return b;
}
export function billView(bill: Bill) {
  const view = el("section");
  view.className = "bill";
  for (const k of [
    "subtotal",
    "discount",
    "service",
    "tax",
    "total",
  ] as const) {
    const row = el("p");
    row.append(
      el("span", o[k]),
      el("b", (k === "discount" && bill[k] ? "− " : "") + amount(bill[k])),
    );
    view.append(row);
  }
  return view;
}
async function call(
  key: string,
  send?: { nonce: string; payload: Submission },
): Promise<OrderResult> {
  const r = await fetch("/api/v1/customer/orders/", {
    cache: "no-store",
    mode: "same-origin",
    redirect: "error",
    signal: AbortSignal.timeout(12000),
    headers: {
      "Idempotency-Key": key,
      ...(send
        ? {
            "Content-Type": "application/json",
            "X-Selection": send.nonce,
            "X-CSRFToken":
              document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
          }
        : {}),
    },
    ...(send ? { method: "POST", body: JSON.stringify(send.payload) } : {}),
  });
  const data: OrderResult = await r.json();
  if (!data.state || r.status >= 500) throw Error("order");
  return data;
}
function visitMenu(root: HTMLElement, base: string) {
  const dialog = el("dialog");
  dialog.className = "cart visit-menu";
  dialog.setAttribute("aria-label", c.menu);
  const content = el("section");
  const controller = new AbortController();
  dialog.onclose = () => {
    controller.abort();
    dialog.remove();
  };
  dialog.append(
    el("h2", c.menu),
    action(o.backTrack, () => dialog.close()),
    el("p", o.viewOnly),
    content,
  );
  root.append(dialog);
  dialog.showModal();
  async function load() {
    content.replaceChildren(el("p", o.menuLoading));
    try {
      const response = await fetch(base, {
        cache: "no-store",
        mode: "same-origin",
        redirect: "error",
        signal: AbortSignal.any([
          controller.signal,
          AbortSignal.timeout(12000),
        ]),
      });
      if (response.status === 403) {
        content.replaceChildren(el("p", o.menuDenied));
        return;
      }
      if (!response.ok) throw Error("menu");
      const data: PublishedMenu = await response.json();
      if (!dialog.open) return;
      content.replaceChildren();
      if (!data.menu.items.length) content.append(el("p", c.empty));
      for (const category of data.menu.categories) {
        content.append(el("h3", category.name));
        for (const item of data.menu.items.filter(
          (v) => v.category === category.id,
        )) {
          const d = item.details;
          const card = el("section");
          card.className = "line";
          if (d.image) card.append(image(item, data.id, true, false, base));
          card.append(
            el("b", d.name),
            el(
              "p",
              d.sizes.map((s) => s.name + " " + amount(s.price)).join(" · ") ||
                amount(d.price),
            ),
          );
          if (!item.orderable) card.append(el("small", c[d.state]));
          if (d.description) card.append(el("p", d.description));
          if (d.allergens)
            card.append(el("small", c.allergens + " · " + d.allergens));
          content.append(card);
        }
      }
    } catch {
      if (dialog.open)
        content.replaceChildren(
          el("p", o.menuError),
          action(o.reloadMenu, () => void load()),
        );
    }
  }
  void load();
}
function track(root: HTMLElement, key: string, initial?: Ticket) {
  let busy = false;
  const status = el("p");
  status.role = "status";
  const retry = action(o.check, () => void update());
  const content = el("section");
  root.classList.add("tracking");
  content.className = "order-progress";
  const header = el("header");
  header.append(el("h2", o.tracking), retry);
  root.replaceChildren(header, status, content);
  let timer: number | undefined;
  let displayed = 0;
  function show(order: Ticket) {
    status.textContent = "";
    if (!order.paid)
      timer = window.setTimeout(
        () => void update(),
        order.state === "served" ? 10000 : 5000,
      );
    if (order.version === displayed) return;
    displayed = order.version;
    const base = "/api/v1/customer/orders/" + order.id + "/menu/";
    const hero = el("section");
    hero.className = "order-banner";
    const mascot = el("img");
    mascot.src = new URL("../catalog/cup.png", import.meta.url).href;
    mascot.alt = "";
    const copy = el("section");
    const title = el("h1", order.paid ? h.paid : o[order.state]);
    title.setAttribute("aria-live", "polite");
    copy.append(el("b", o.receipt + " · " + order.id.slice(0, 8)), title);
    hero.append(copy, mascot);
    const step =
      order.state === "served"
        ? 3
        : order.state === "ready"
          ? 2
          : order.state === "submitted" || order.state === "accepted"
            ? 0
            : 1;
    const timeline = el("ol");
    [o.received, o.making, o.readyStep, o.delivered].forEach((label, i) => {
      const li = el("li");
      li.append(
        el("span", i < step || step === 3 ? "✓" : String(i + 1)),
        el("b", label),
      );
      if (i <= step) li.className = "reached";
      if (i === step) li.setAttribute("aria-current", "step");
      timeline.append(li);
    });
    const totals = el("section");
    totals.className = "order-totals";
    totals.append(
      el("b", o.table + " " + order.table),
      el("b", amount(order.total)),
    );
    const lines = el("details");
    lines.open = content.querySelector("details")?.open ?? false;
    lines.append(
      el("summary", o.itemSummary),
      el("small", o.receipt + " · " + order.id),
    );
    for (const [i, l] of order.lines.entries()) {
      const card = el("section");
      card.className = "tracked-line";
      if (l.details.image && !order.paid)
        card.append(image(l, "", true, false, base, base + "lines/" + i + "/"));
      card.append(
        el(
          "b",
          l.quantity +
            " × " +
            l.details.name +
            " · " +
            amount(l.unit * l.quantity),
        ),
        el(
          "p",
          [
            l.size,
            ...Object.entries(l.extras).map(([name, n]) =>
              name === l.milk ? t.milk + " · " + name : n + " × " + name,
            ),
            l.details.allergens && c.allergens + " · " + l.details.allergens,
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      );
      const stage = order.stages?.[i];
      if (stage) card.append(el("strong", o.stage[stage]));
      lines.append(card);
    }
    lines.append(billView(order.bill));
    content.replaceChildren(
      hero,
      timeline,
      totals,
      order.paid
        ? action(h.print, () => {
            lines.open = true;
            window.print();
          })
        : action(o.viewMenu, () => visitMenu(root, base)),
      action(h.title, () => services(root, key, order.state === "served")),
      lines,
    );
  }
  async function update() {
    if (busy || !root.contains(content)) return;
    clearTimeout(timer);
    busy = true;
    retry.disabled = true;
    try {
      const result = await call(key);
      if ("id" in result) show(result);
      else {
        displayed = 0;
        root
          .querySelector<HTMLDialogElement>(".visit-menu, .service-sheet")
          ?.close();
        content.replaceChildren(el("p", o[result.state]));
        if (result.state === "missing" || result.state === "denied")
          content.append(
            action(o.back, () => {
              sessionStorage.removeItem(storage);
              location.reload();
            }),
          );
      }
    } catch {
      status.textContent = content.firstChild ? o.offline : o.unknown;
      timer = window.setTimeout(() => void update(), 10000);
    } finally {
      busy = false;
      retry.disabled = false;
    }
  }
  window.addEventListener("online", () => void update());
  if (initial) show(initial);
  else void update();
}
export function resume(root: HTMLElement, newScan: boolean) {
  try {
    if (newScan) {
      sessionStorage.removeItem(storage);
      return false;
    }
    const key = sessionStorage.getItem(storage);
    if (!key) return false;
    track(root, key);
    return true;
  } catch {
    return false;
  }
}
export function submit(
  dialog: HTMLDialogElement,
  nonce: string,
  payload: Submission,
  review: () => void,
  refresh: () => void,
) {
  const key = crypto.randomUUID();
  const root = dialog.closest("main");
  if (!root) return;
  try {
    sessionStorage.setItem(storage, key);
  } catch {
    dialog.replaceChildren(el("p", o.storage), action(o.review, review));
    return;
  }
  dialog.oncancel = (e) => e.preventDefault();
  async function send() {
    dialog.replaceChildren(el("p", o.sending));
    try {
      const result = await call(key, { nonce, payload });
      if ("id" in result) {
        dialog.close();
        if (root) track(root, key, result);
        return;
      }
      dialog.oncancel = null;
      if (result.state === "stale" || result.state === "denied") {
        dialog.close();
        if (root) track(root, key);
        return;
      }
      sessionStorage.removeItem(storage);
      const occupied = result.state === "occupied";
      dialog.replaceChildren(
        el("p", o[result.state]),
        action(occupied ? o.back : o.review, () => {
          if (occupied) {
            dialog.close();
            refresh();
          } else review();
        }),
      );
    } catch {
      dialog.replaceChildren(
        el("p", o.unknown),
        action(o.retry, () => void send()),
        action(o.check, () => {
          dialog.close();
          if (root) track(root, key);
        }),
      );
    }
  }
  void send();
}
