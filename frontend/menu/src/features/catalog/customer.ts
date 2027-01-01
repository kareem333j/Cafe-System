import { remember, takeView, restoreTop } from "../position.js";
import { el, amount, image, makeSheetHandle, dismissSheet } from "./display.js";
import { showHistory } from "../orders/history.js";
import { basket, type Line } from "../pricing/cart.js";
import type {
  Selection,
  PublishedMenu,
  MenuItem,
  Favorite,
} from "@cafe/contracts";
import { a } from "../identity/ar.js";
import { showFavorites } from "./favorites.js";
import { c, f } from "./ar.js";
function normalize(s: string) {
  return s
    .trim()
    .toLowerCase()
    .replace(/[ـً-ْٰ]/g, "")
    .replace(/\s+/g, " ")
    .replace(/[أإآ]/g, "ا")
    .replace(/[٠-٩]/g, (v) => String(v.charCodeAt(0) - 1632));
}
export function showMenu(
  panel: HTMLElement,
  data: PublishedMenu,
  selection: Selection,
  lines: Line[],
  refresh: () => void,
  logout: () => void,
) {
  const search = el("input");
  search.type = "search";
  search.placeholder = c.search;
  search.setAttribute("aria-label", c.search);
  const choices = el("nav"),
    list = el("section"),
    filters = el("section");
  const top = el("header"),
    title = el("h1", selection.tenant),
    seat = el("button", selection.branch + " · " + selection.table?.number);
  const profile = el("dialog"),
    account = el("button", c.account),
    close = el("button", c.close),
    reload = el("button", a.refresh),
    exit = el("button", a.logout);
  profile.className = "cart";
  profile.setAttribute("aria-label", c.account);
  profile.append(
    el("h2", selection.tenant),
    el("p", seat.textContent + " · " + selection.table?.area),
    close,
    reload,
    exit,
  );
  close.onclick = () => profile.close();
  reload.onclick = refresh;
  exit.onclick = logout;
  account.onclick = seat.onclick = () => profile.showModal();
  top.append(title, seat);
  const tabs = el("nav"),
    home = el("button", c.home),
    menu = el("button", c.menu),
    orders = el("button", c.orders);
  tabs.className = "tabs";
  home.setAttribute("aria-current", "page");
  home.onclick = () => {
    menu.removeAttribute("aria-current");
    home.setAttribute("aria-current", "page");
    window.scrollTo(0, 0);
  };
  menu.onclick = () => {
    home.removeAttribute("aria-current");
    menu.setAttribute("aria-current", "page");
    choices.scrollIntoView({ block: "start" });
    choices.querySelector("button")?.focus({ preventScroll: true });
  };
  const favorites = el("button", f.title);
  tabs.append(home, menu, favorites, orders, account);
  const glyphs = [
    "M3 10 12 3l9 7v11h-6v-7H9v7H3Z",
    "M4 4h16v16H4zM8 9h8M8 14h5",
    "M12 21 4 13C-3 5 7 0 12 7c5-7 15-2 8 6Z",
    "M5 3h14v18l-4-2-3 2-3-2-4 2ZM9 8h6M9 13h6",
    "M3 21c0-9 18-9 18 0M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  ];
  Array.from(tabs.children).forEach((tab, index) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
      path = document.createElementNS(svg.namespaceURI!, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    path.setAttribute("d", glyphs[index]!);
    svg.append(path);
    tab.prepend(svg);
  });
  const tools = el("section"),
    toggle = el("button", c.options),
    heading = el("header"),
    count = el("small");
  tools.className = "tools";
  filters.hidden = true;
  toggle.setAttribute("aria-expanded", "false");
  toggle.onclick = () => {
    filters.hidden = !filters.hidden;
    toggle.setAttribute("aria-expanded", String(!filters.hidden));
  };
  tools.append(search, toggle);
  heading.append(el("h2", c.picks), tools, count);
  list.className = "products";
  choices.className = "categories";
  filters.className = "options";
  function option(label: string) {
    const input = el("input");
    input.type = "checkbox";
    const row = el("label", label);
    row.prepend(input);
    filters.append(row);
    input.onchange = draw;
    return input;
  }
  const only = option(c.only),
    low = option(c.saving);
  const exclusion = el("input"),
    exclusionLabel = el("label", c.exclude),
    hint = el("p", c.excludeHint),
    applied = el("section"),
    clear = el("button", c.clearFilters),
    summary = el("span");
  exclusion.type = "text";
  exclusion.maxLength = 120;
  exclusion.autocomplete = "off";
  exclusion.placeholder = c.excludeExample;
  exclusion.oninput = draw;
  exclusionLabel.className = "exclusion";
  hint.id = "exclusion-help";
  exclusion.setAttribute("aria-describedby", hint.id);
  exclusionLabel.append(exclusion);
  filters.append(exclusionLabel, hint);
  applied.className = "applied";
  summary.role = "status";
  applied.append(summary, clear);
  clear.onclick = () => {
    only.checked = false;
    exclusion.value = "";
    draw();
    toggle.focus();
  };
  let terms: string[] = [];
  function allowed(item: MenuItem) {
    if (!terms.length) return true;
    const declarations = [
      item.details.allergens,
      ...item.details.extras
        .filter((o) => o.group === "milk")
        .map((o) => o.allergens),
    ];
    return declarations.every((value) => {
      const text = normalize(value ?? "");
      return !!text && !terms.some((term) => text.includes(term));
    });
  }
  const net = (
    navigator as Navigator & {
      connection?: { saveData?: boolean; effectiveType?: string };
    }
  ).connection;
  low.checked =
    !!net?.saveData ||
    ["slow-2g", "2g", "3g"].includes(net?.effectiveType ?? "");
  const bag = basket(
    panel,
    data,
    selection,
    lines,
    refresh,
    () => low.checked,
    allowed,
  );
  const saved = () =>
    showFavorites(panel, data, selection, low.checked, (item, row, version) =>
      bag.configure(
        item,
        { row, unit: 0, edition: data.id, note: "", name: item.details.name },
        "repeat",
        saved,
        version,
      ),
    );
  favorites.onclick = saved;
  const history = () =>
    showHistory(
      panel,
      data,
      selection,
      low.checked,
      (line) => {
        const item = data.menu.items.find((v) => v.id === line.id);
        if (item?.orderable)
          bag.configure(
            item,
            {
              name: line.name,
              unit: line.unit,
              note: "",
              edition: "",
              row: {
                id: line.id,
                size: line.size,
                quantity: 1,
                extras: line.extras,
              },
            },
            "repeat",
            history,
          );
      },
      () => bag.open.click(),
      (lines) => bag.repeatOrder(lines, history),
    );
  orders.onclick = history;
  panel.classList.add("storefront");
  panel.append(top, profile);
  const featured = data.menu.items.find((item) => item.orderable);
  const hero = el("aside");
  if (featured) {
    const cup = el("img"),
      offer = el("section"),
      cta = el("button", c.now);
    cup.src = new URL("./cup.png", import.meta.url).href;
    cup.alt = "";
    cta.onclick = () => bag.configure(featured);
    offer.append(
      el("strong", c.greeting),
      el("span", c.try + " " + featured.details.name),
      cta,
    );
    hero.append(offer, cup);
    panel.append(hero);
  }
  const scope = "table:" + selection.table?.id;
  const view = takeView(scope);
  let category =
    data.menu.categories.find((c) => c.id === view.category)?.id ?? "";
  if (view.filters === "true") toggle.click();
  only.checked = view.only === "true";
  low.checked = view.low === "true";
  remember(() => {
    if (!panel.contains(list)) return {};
    const dialog = panel.querySelector<HTMLDialogElement>("dialog[open]");
    return {
      scope,
      category,
      filters: String(!filters.hidden),
      only: String(only.checked),
      low: String(low.checked),
      menu: String(menu.hasAttribute("aria-current")),
      product: dialog?.dataset.product,
      section: profile.open
        ? "account"
        : dialog?.classList.contains("favorites")
          ? "favorites"
          : dialog?.classList.contains("history")
            ? "history"
            : "",
    };
  });
  for (const group of [{ id: "", name: c.all }, ...data.menu.categories]) {
    const button = el("button", group.name);
    button.setAttribute("aria-pressed", String(group.id === category));
    button.onclick = () => {
      category = group.id;
      for (const b of choices.children)
        b.setAttribute("aria-pressed", String(b === button));
      draw();
    };
    choices.append(button);
  }
  const favoriteState = new Map<string, { version: number; active: boolean }>();
  const favoriteButtons = new Map<string, HTMLButtonElement>();
  const favoritePending = new Set<string>();
  const heartSvg = (filled: boolean) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(svg.namespaceURI!, "path");
    path.setAttribute(
      "d",
      "M12 20.6l-1.35-1.23C5.8 14.95 2.5 11.96 2.5 8.3A4.8 4.8 0 0 1 7.4 3.5c1.64 0 3.22.77 4.6 2 1.38-1.23 2.96-2 4.6-2A4.8 4.8 0 0 1 21.5 8.3c0 3.66-3.3 6.65-8.15 11.07z",
    );
    path.setAttribute("fill", filled ? "currentColor" : "none");
    svg.append(path);
    return svg;
  };
  function paintHeart(btn: HTMLButtonElement, active: boolean) {
    btn.classList.toggle("is-saved", active);
    btn.setAttribute("aria-pressed", String(active));
    btn.setAttribute(
      "aria-label",
      [active ? f.remove : f.save, btn.dataset.product].join(" "),
    );
    btn.replaceChildren(heartSvg(active));
  }
  async function loadFavorites() {
    try {
      const res = await fetch("/api/v1/customer/favorites/", {
        headers: { "X-Selection": selection.nonce },
        cache: "no-store",
      });
      if (!res.ok) return;
      const body: { items: Favorite[] } = await res.json();
      for (const entry of body.items) {
        const active = Boolean(entry.selection);
        favoriteState.set(entry.id, { version: entry.version, active });
        const btn = favoriteButtons.get(entry.id);
        if (btn) paintHeart(btn, active);
      }
    } catch {
      // Non-blocking background sync.
    }
  }
  async function toggleFavorite(item: MenuItem, btn: HTMLButtonElement) {
    if (favoritePending.has(item.id)) return;
    favoritePending.add(item.id);
    btn.disabled = true;
    const prev = favoriteState.get(item.id) ?? { version: 0, active: false };
    const remove = prev.active;
    try {
      const payload = remove
        ? { id: item.id, version: prev.version, remove: true }
        : {
            id: item.id,
            version: prev.version,
            menuVersion: data.version,
            size: item.details.sizes[0]?.name ?? "",
            extras: {},
          };
      const res = await fetch("/api/v1/customer/favorites/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Selection": selection.nonce,
          "Idempotency-Key": crypto.randomUUID(),
          "X-CSRFToken":
            document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
        },
        body: JSON.stringify(payload),
      });
      if (!res.ok) return;
      const result: { version: number } = await res.json();
      const next = { version: result.version, active: !remove };
      favoriteState.set(item.id, next);
      paintHeart(btn, next.active);
    } finally {
      favoritePending.delete(item.id);
      btn.disabled = false;
    }
  }
  function openItemDetails(item: MenuItem) {
    const d = item.details;
    const dlg = el("dialog");
    dlg.dataset.product = item.id;
    dlg.className = "cart item-details-sheet bottom-sheet";
    dlg.setAttribute("aria-label", d.name);
    const header = el("div");
    header.className = "sheet-head";
    const closeBtn = el("button", c.close);
    closeBtn.type = "button";
    closeBtn.className = "sheet-close";
    closeBtn.onclick = () => dismissSheet(dlg);
    header.append(el("h2", d.name), closeBtn);
    dlg.append(makeSheetHandle(dlg), header);
    if (d.image) {
      const media = el("div");
      media.className = "sheet-media";
      if (!d.image.includes(":")) media.dataset.photo = d.image;
      media.append(image(item, data.id, low.checked, true));
      dlg.append(media);
    }
    const statusRow = el("div");
    statusRow.className = "sheet-status-row";
    const pill = el("span", c[d.state]);
    pill.className = "status-pill is-" + d.state;
    const price = el(
      "strong",
      d.sizes.length
        ? d.sizes.map((s) => s.name + " · " + amount(s.price)).join(" / ")
        : amount(d.price),
    );
    statusRow.append(price, pill);
    dlg.append(statusRow);
    if (d.description) dlg.append(el("p", d.description));
    if (d.allergens) {
      const alg = el("p", c.allergens + ": " + d.allergens);
      alg.className = "sheet-allergen";
      dlg.append(alg);
    }
    if (d.extras.length) {
      const listBox = el("div");
      listBox.className = "sheet-extras";
      for (const o of d.extras) {
        const line = el("div");
        line.className = "sheet-extra-row";
        line.append(
          el("span", o.name),
          el("b", o.available ? amount(o.price) : c.unavailable),
        );
        listBox.append(line);
      }
      dlg.append(listBox);
    }
    dlg.onclose = () => dlg.remove();
    panel.append(dlg);
    dlg.showModal();
  }
  function draw() {
    terms = exclusion.value.split(/[,،]/).map(normalize).filter(Boolean);
    applied.hidden = !terms.length && !only.checked;
    summary.textContent = applied.hidden
      ? ""
      : [c.filtered, only.checked ? c.only : "", terms.join("، ")]
          .filter(Boolean)
          .join(" · ");
    hero.hidden = !!featured && !allowed(featured);
    favoriteButtons.clear();
    list.replaceChildren();
    for (const item of data.menu.items) {
      const d = item.details;
      if (
        (category && category !== item.category) ||
        (only.checked && !item.orderable) ||
        !allowed(item) ||
        !normalize(d.name).includes(normalize(search.value))
      )
        continue;
      const row = el("article");
      row.className = "prod-tile" + (item.orderable ? "" : " is-unavailable");

      // Edge-to-edge studio photo frame flush with top of card (object-fit: contain, zero overlay)
      const media = el("div");
      media.className = "prod-tile-media";
      if (d.image && !d.image.includes(":")) media.dataset.photo = d.image;
      if (d.image) media.append(image(item, data.id, low.checked));
      row.append(media);

      // Card body: title + concise starting price
      const body = el("div");
      body.className = "prod-tile-body";
      const name = el("h3", d.name);
      name.id = "product-" + item.id;
      const minPrice = d.sizes.length
        ? Math.min(...d.sizes.map((s) => s.price))
        : d.price;
      const priceEl = el("strong", amount(minPrice));
      priceEl.className = "prod-tile-price";
      body.append(name, priceEl);
      if (d.sizes.length > 1) {
        const hint = el("span", d.sizes.length + " أحجام");
        hint.className = "prod-tile-sizes";
        body.append(hint);
      }
      row.append(body);

      // Grounded footer row: favorite heart + tactile + button (or status pill)
      const foot = el("div");
      foot.className = "prod-tile-foot";
      const favBtn = el("button");
      favBtn.type = "button";
      favBtn.className = "prod-fav-btn";
      favBtn.dataset.product = d.name;
      paintHeart(favBtn, Boolean(favoriteState.get(item.id)?.active));
      favBtn.onclick = (e) => {
        e.stopPropagation();
        void toggleFavorite(item, favBtn);
      };
      favoriteButtons.set(item.id, favBtn);

      if (item.orderable) {
        const add = bag.choose(item);
        add.className = "prod-add-btn";
        add.setAttribute("aria-label", add.textContent!);
        add.setAttribute("aria-describedby", name.id);
        add.textContent = "+";
        foot.append(favBtn, add);
      } else {
        const badge = el("span", c[d.state]);
        badge.className = "status-pill is-" + d.state;
        foot.append(badge, favBtn);
      }
      row.append(foot);

      row.tabIndex = 0;
      row.setAttribute("role", "button");
      row.onclick = (e) => {
        if (e.target instanceof Element && e.target.closest("button")) return;
        if (item.orderable) bag.configure(item);
        else openItemDetails(item);
      };
      row.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          if (e.target instanceof Element && e.target.closest("button")) return;
          e.preventDefault();
          if (item.orderable) bag.configure(item);
          else openItemDetails(item);
        }
      };

      list.append(row);
    }
    const total = list.childElementCount;
    count.textContent =
      total === 1
        ? c.single
        : total === 2
          ? c.pair
          : total + " " + (total >= 3 && total <= 10 ? c.items : c.item);
    if (!list.children.length)
      list.append(el("p", data.menu.items.length ? c.noMatch : c.empty));
  }
  search.oninput = draw;
  panel.append(choices, heading, filters, applied, list, bag.open, tabs);
  draw();
  if (view.menu === "true") menu.click();
  const item = data.menu.items.find((i) => i.id === view.product);
  if (item) {
    if (item.orderable) bag.configure(item);
    else openItemDetails(item);
  } else if (view.section === "account") profile.showModal();
  else if (view.section === "favorites") saved();
  else if (view.section === "history") history();
  restoreTop(view);
  void loadFavorites();
}
