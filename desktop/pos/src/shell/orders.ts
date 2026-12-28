import type { Ticket } from "@cafe/contracts";
import { ar } from "./ar.js";
function element<K extends keyof HTMLElementTagNameMap>(tag: K, label = "") {
  const node = document.createElement(tag);
  node.textContent = label;
  return node;
}
export function watchOrders(root: HTMLElement, branch: string) {
  const status = element("p", ar.pendingOrders),
    list = element("section"),
    refresh = element("button", ar.updateOrders);
  status.role = "status";
  root.replaceChildren(element("h3", ar.incoming), status, list, refresh);
  let stopped = false,
    busy = false,
    timer: number | undefined;
  const attempts = new Map<string, string>();
  async function sync(ticket?: Ticket) {
    if (stopped || busy) return;
    busy = true;
    clearTimeout(timer);
    root.inert = true;
    try {
      const key = ticket
        ? (attempts.get(ticket.id) ?? crypto.randomUUID())
        : "";
      if (ticket) attempts.set(ticket.id, key);
      const response = await fetch("/api/v1/staff/" + branch + "/orders/", {
        mode: "same-origin",
        redirect: "error",
        cache: "no-store",
        signal: AbortSignal.timeout(10000),
        ...(ticket
          ? {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "Idempotency-Key": key,
                "X-CSRFToken":
                  document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ??
                  "",
              },
              body: JSON.stringify({ id: ticket.id, version: ticket.version }),
            }
          : {}),
      });
      if (stopped) return;
      if (response.status === 403) {
        list.replaceChildren();
        status.textContent = ar.ordersDenied;
        return;
      }
      if (!response.ok && response.status !== 409) throw Error("queue");
      if (ticket) {
        attempts.delete(ticket.id);
        list.replaceChildren();
        status.textContent = ar.pendingOrders;
        timer = window.setTimeout(() => void sync(), 0);
        return;
      }
      const { orders }: { orders: Ticket[] } = await response.json();
      list.replaceChildren();
      status.textContent = orders.length ? "" : ar.noOrders;
      for (const order of orders) {
        const row = element("article");
        row.append(
          element(
            "strong",
            ar.tableOrder + " " + order.table + " · " + order.id.slice(0, 8),
          ),
          element("small", new Date(order.created).toLocaleTimeString("ar-EG")),
        );
        for (const line of order.lines)
          row.append(
            element(
              "p",
              [
                line.quantity + " × " + line.details.name,
                line.size,
                ...Object.entries(line.extras).map(
                  ([name, n]) => n + " × " + name,
                ),
                line.note,
              ]
                .filter(Boolean)
                .join(" · "),
            ),
          );
        const button = element("button", ar.acceptOrder);
        button.onclick = () => void sync(order);
        row.append(
          element(
            "b",
            String(BigInt(order.total) / 100n) +
              "." +
              String(order.total % 100).padStart(2, "0") +
              " " +
              ar.moneyOrder,
          ),
          button,
        );
        list.append(row);
      }
    } catch {
      list.replaceChildren();
      status.textContent = ar.orderOffline;
    } finally {
      busy = false;
      if (!stopped) {
        root.inert = false;
        if (!ticket || status.textContent === ar.orderOffline)
          timer = window.setTimeout(() => void sync(), 5000);
      }
    }
  }
  refresh.onclick = () => void sync();
  void sync();
  return () => {
    stopped = true;
    clearTimeout(timer);
    root.inert = false;
    root.replaceChildren();
  };
}
