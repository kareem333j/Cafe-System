import type {
  HistoryLine,
  OrderHistory,
  PublishedMenu,
  Selection,
} from "@cafe/contracts";
import { amount, el, image } from "../catalog/display.js";
import { c } from "../catalog/ar.js";
import { o } from "./ar.js";

function button(label: string, run: () => void) {
  const b = el("button", label);
  b.type = "button";
  b.onclick = run;
  return b;
}
export function showHistory(
  panel: HTMLElement,
  data: PublishedMenu,
  selection: Selection,
  low: boolean,
  repeat: (line: HistoryLine) => void,
  cart: () => void,
  repeatOrder: (lines: HistoryLine[]) => void,
) {
  const dialog = el("dialog");
  dialog.className = "cart history";
  dialog.setAttribute("aria-label", c.orders);
  const list = el("section");
  const status = el("p");
  status.role = "status";
  const controller = new AbortController();
  dialog.onclose = () => {
    controller.abort();
    dialog.remove();
  };
  const close = () => dialog.close();
  const more = button(o.older, () => void load(cursor));
  const reload = button(o.reloadHistory, () => void load(null));
  const actions = el("section");
  actions.className = "history-actions";
  actions.append(
    reload,
    button(o.openCart, () => {
      close();
      cart();
    }),
  );
  const end = el("footer");
  end.className = "history-end";
  dialog.append(
    el("h2", c.orders),
    button(c.close, close),
    el("p", selection.tenant + " · " + selection.branch),
    actions,
    status,
    list,
    more,
    end,
  );
  panel.append(dialog);
  dialog.showModal();
  let cursor: string | null = null;
  async function load(before: string | null) {
    if (!before) {
      list.replaceChildren();
      end.replaceChildren();
      cursor = null;
    }
    reload.disabled = true;
    more.hidden = true;
    status.textContent = o.historyLoading;
    try {
      const response = await fetch(
        "/api/v1/customer/history/" +
          (before ? "?before=" + encodeURIComponent(before) : ""),
        {
          mode: "same-origin",
          redirect: "error",
          cache: "no-store",
          headers: { "X-Selection": selection.nonce },
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(12000),
          ]),
        },
      );
      if (!dialog.open) return;
      if (response.status === 403 || response.status === 409) {
        list.replaceChildren();
        end.replaceChildren();
        cursor = null;
        status.textContent = o.historyExpired;
        return;
      }
      if (!response.ok) throw Error("history");
      const result: OrderHistory = await response.json();
      if (!dialog.open) return;
      const fragment = document.createDocumentFragment();
      for (const order of result.orders) {
        const card = el("section");
        card.className = "past-order";
        const date = new Date(order.created).toLocaleString("ar-EG", {
          dateStyle: "medium",
          timeStyle: "short",
        });
        card.append(
          el("small", date),
          el("h3", o[order.state]),
          el("strong", o.total + " · " + amount(order.total)),
        );
        for (const line of order.lines) {
          const item = data.menu.items.find((i) => i.id === line.id);
          const row = el("section");
          row.className = "past-line";
          if (item?.details.image) row.append(image(item, data.id, low));
          row.append(el("b", line.quantity + " × " + line.name));
          const options = [
            line.size,
            ...Object.entries(line.extras).map(([name, n]) => n + " × " + name),
          ].filter(Boolean);
          if (options.length) row.append(el("p", options.join(" · ")));
          row.append(el("span", amount(line.unit * line.quantity)));
          if (item?.orderable)
            row.append(
              button(o.repeat, () => {
                close();
                repeat(line);
              }),
            );
          else row.append(el("small", c.unavailable));
          card.append(row);
        }
        fragment.append(card);
      }
      list.append(fragment);
      const last = result.orders.find((v) => v.state === "served");
      if (last && !end.childElementCount)
        end.append(
          el("small", o.reviewHint),
          button(o.again, () => {
            close();
            repeatOrder(last.lines);
          }),
        );
      cursor = result.before;
      status.textContent = list.childElementCount ? "" : o.historyEmpty;
    } catch {
      if (dialog.open) status.textContent = o.historyError;
    } finally {
      reload.disabled = false;
      more.hidden = !cursor;
    }
  }
  void load(null);
}
