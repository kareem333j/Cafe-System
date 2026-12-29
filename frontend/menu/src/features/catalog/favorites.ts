import {
  estimateUnit,
  type Favorite,
  type FavoriteCommand,
  type PublishedMenu,
  type Selection,
  type MenuItem,
  type CartRow,
} from "@cafe/contracts";
import { el, image, amount } from "./display.js";
import { t } from "../pricing/ar.js";
import { c, f } from "./ar.js";

const endpoint = "/api/v1/customer/favorites/";
function button(label: string, action: () => void) {
  const b = el("button", label);
  b.type = "button";
  b.onclick = action;
  return b;
}
function mutation(
  nonce: string,
  label: string,
  command: () => FavoriteCommand,
  done: (version: number) => void,
) {
  const box = el("section"),
    status = el("small");
  status.role = "status";
  box.className = "favorite-action";
  let payload = "";
  let pending = false,
    attempt = "",
    previous = "";
  const control = button(label, () => void send());
  box.append(control, status);
  async function send() {
    if (pending) return;
    const next = structuredClone(command());
    const body = JSON.stringify(next);
    pending = true;
    control.disabled = true;
    status.textContent = f.saving;
    try {
      if (previous !== body) {
        if (next.version === 0) {
          const check = await fetch(endpoint, {
            headers: { "X-Selection": nonce },
            cache: "no-store",
          });
          if (check.status === 403) {
            status.textContent = f.denied;
            return;
          }
          if (!check.ok) throw Error();
          const entries: { items: Favorite[] } = await check.json();
          const saved = entries.items.find((i) => i.id === next.id);
          if (saved?.selection) {
            status.textContent = f.exists;
            return;
          }
          next.version = saved?.version ?? 0;
        }
        payload = JSON.stringify(next);
        attempt = crypto.randomUUID();
        previous = body;
      }
      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Selection": nonce,
          "Idempotency-Key": attempt,
          "X-CSRFToken":
            document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
        },
        body: payload,
      });
      if (!box.isConnected) return;
      if (response.status === 403) {
        status.textContent = f.denied;
        return;
      }
      if (response.status === 409 || response.status === 400) {
        status.textContent = f.changed;
        return;
      }
      if (!response.ok) throw Error();
      const result: { version: number } = await response.json();
      status.textContent = f.done;
      done(result.version);
    } catch {
      status.textContent = f.failed;
    } finally {
      pending = false;
      control.disabled = false;
    }
  }
  return { box, control, status, busy: () => pending };
}
export function favoriteEditor(
  nonce: string,
  menuVersion: number,
  row: CartRow,
  version: number,
) {
  const action = mutation(
    nonce,
    version ? f.update : f.save,
    () => ({
      id: row.id,
      version,
      menuVersion,
      size: row.size,
      extras: row.extras,
    }),
    (next) => {
      version = next;
      action.control.textContent = f.update;
    },
  );
  action.box.prepend(el("small", f.hint));
  return {
    box: action.box,
    update(valid: boolean) {
      action.control.disabled = !valid || action.busy();
      if (!action.busy()) action.status.textContent = "";
    },
  };
}

export function showFavorites(
  panel: HTMLElement,
  data: PublishedMenu,
  selection: Selection,
  low: boolean,
  edit: (item: MenuItem, row: CartRow, version: number) => void,
) {
  const dialog = el("dialog"),
    list = el("section"),
    status = el("p"),
    head = el("header");
  dialog.className = "cart favorites";
  dialog.setAttribute("aria-label", f.title);
  status.role = "status";
  const back = button("›", () => dialog.close());
  back.setAttribute("aria-label", c.close);
  head.append(el("h2", f.title), back);
  const reload = button(f.refresh, () => void load());
  dialog.append(
    head,
    el("h3", f.subtitle),
    status,
    reload,
    list,
    el(
      "p",
      [
        selection.branch,
        selection.table?.area,
        t.table + " " + selection.table?.number,
      ].join(" · "),
    ),
    button(f.browse, () => dialog.close()),
  );
  panel.append(dialog);
  dialog.onclose = () => dialog.remove();
  dialog.showModal();
  function card(item: MenuItem, saved: Favorite) {
    if (!saved.selection) return;
    const { id, version, notify } = saved;
    const row = { ...saved.selection, id, quantity: 1 };
    const block = el("article"),
      text = el("section");
    if (item.details.image) block.append(image(item, data.id, low));
    const price = estimateUnit(item, row);
    text.append(
      el("h3", item.details.name),
      el(
        "p",
        [
          row.size,
          ...Object.entries(row.extras).map(([k, v]) =>
            v === 1 ? k : k + " × " + v,
          ),
        ]
          .filter(Boolean)
          .join(" • "),
      ),
    );
    block.append(text);
    const change = (label: string, cmd: FavoriteCommand) =>
      mutation(
        selection.nonce,
        label,
        () => cmd,
        () => void load(),
      ).box;
    if (item.orderable) {
      if (notify) text.append(el("strong", f.back));
      block.append(el("b", price === undefined ? f.check : amount(price)));
      block.append(
        button(f.edit, () => {
          dialog.close();
          edit(item, row, version);
        }),
      );
    } else {
      text.append(el("b", c[item.details.state]));
      block.classList.add("waiting");
      block.append(
        change(notify ? f.cancel : f.notify, { id, version, notify: !notify }),
        el("small", f.notice),
      );
    }
    const remove = change(f.remove, { id, version, remove: true });
    const cross = remove.querySelector("button")!;
    cross.setAttribute("aria-label", f.remove);
    cross.title = f.remove;
    cross.textContent = "×";
    if (notify && item.orderable)
      block.append(change(f.cancel, { id, version, notify: false }));
    block.append(remove);
    list.append(block);
  }
  async function load() {
    reload.disabled = true;
    status.textContent = f.loading;
    reload.hidden = true;
    list.replaceChildren();
    try {
      const response = await fetch(endpoint, {
        headers: { "X-Selection": selection.nonce },
        cache: "no-store",
      });
      if (response.status === 403) {
        status.textContent = f.denied;
        return;
      }
      if (response.status === 409) {
        status.textContent = f.changed;
        return;
      }
      if (!response.ok) throw Error();
      const result: { menuVersion: number; items: Favorite[] } =
        await response.json();
      if (result.menuVersion !== data.version) {
        status.textContent = f.changed;
        return;
      }
      const entries = new Map(data.menu.items.map((i) => [i.id, i]));
      for (const saved of result.items) {
        const item = entries.get(saved.id);
        if (item)
          card(
            {
              ...item,
              orderable: saved.state === "available",
              details: { ...item.details, state: saved.state },
            },
            saved,
          );
      }
      status.textContent = list.childElementCount ? "" : f.empty;
    } catch {
      status.textContent = f.failed;
    } finally {
      reload.hidden = !status.textContent;
      reload.disabled = false;
    }
  }
  void load();
}
