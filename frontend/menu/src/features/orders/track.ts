import type { Bill, OrderResult, Ticket, Submission } from "@cafe/contracts";
import { amount, el } from "../catalog/display.js";
import { c } from "../catalog/ar.js";
import { t } from "../pricing/ar.js";
import { o } from "./ar.js";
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
function track(root: HTMLElement, key: string, initial?: Ticket) {
  let busy = false;
  const status = el("p");
  status.role = "status";
  const retry = action(o.check, () => void update());
  const content = el("section");
  root.replaceChildren(content, status, retry);
  let timer: number | undefined;
  function show(order: Ticket) {
    content.replaceChildren(
      el("h1", o[order.state]),
      el("h2", o.table + " " + order.table),
      el("small", o.receipt + " · " + order.id),
    );
    for (const [i, l] of order.lines.entries())
      content.append(
        el(
          "p",
          [
            l.quantity + " × " + l.details.name,
            l.size,
            order.stages?.[i] ? o.stage[order.stages[i]] : "",
            ...Object.entries(l.extras).map(([name, n]) =>
              name === l.milk ? t.milk + " · " + name : n + " × " + name,
            ),
            l.details.allergens && c.allergens + " · " + l.details.allergens,
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      );
    content.append(billView(order.bill));
    status.textContent = "";
    if (order.state !== "served")
      timer = window.setTimeout(() => void update(), 5000);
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
    } finally {
      busy = false;
      retry.disabled = false;
    }
  }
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
