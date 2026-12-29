import { el, amount, image } from "./display.js";
import { showHistory } from "../orders/history.js";
import { basket, type Line } from "../pricing/cart.js";
import type { Selection, PublishedMenu, MenuItem } from "@cafe/contracts";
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
  let category = "";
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
  function draw() {
    terms = exclusion.value.split(/[,،]/).map(normalize).filter(Boolean);
    applied.hidden = !terms.length && !only.checked;
    summary.textContent = applied.hidden
      ? ""
      : [c.filtered, only.checked ? c.only : "", terms.join("، ")]
          .filter(Boolean)
          .join(" · ");
    hero.hidden = !!featured && !allowed(featured);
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
      const row = el("article"),
        info = el("section");
      if (d.image) row.append(image(item, data.id, low.checked));
      const name = el("h3", d.name);
      name.id = "product-" + item.id;
      row.append(name);
      if (!item.orderable) info.append(el("small", c[d.state]));
      info.append(
        el(
          "strong",
          d.sizes.length
            ? d.sizes.map((s) => s.name + " " + amount(s.price)).join(" / ")
            : amount(d.price),
        ),
      );
      if (item.orderable) {
        const add = bag.choose(item);
        add.setAttribute("aria-label", add.textContent!);
        add.setAttribute("aria-describedby", name.id);
        add.textContent = "+";
        info.append(add);
        row.onclick = (e) => {
          if (e.target instanceof Element && !e.target.closest("button"))
            bag.configure(item);
        };
      }
      row.append(info);
      if (
        !item.orderable &&
        (d.description || d.allergens || d.extras.length)
      ) {
        const more = el("details");
        more.append(el("summary", c.details));
        if (d.description) more.append(el("p", d.description));
        if (d.allergens)
          more.append(el("p", c.allergens + " · " + d.allergens));
        for (const o of d.extras)
          more.append(
            el(
              "p",
              o.name + " · " + (o.available ? amount(o.price) : c.unavailable),
            ),
          );
        row.append(more);
      }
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
}
