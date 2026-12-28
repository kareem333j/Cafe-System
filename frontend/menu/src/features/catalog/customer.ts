import { el, amount, image } from "./display.js";
import { basket, type Line } from "../pricing/cart.js";
import type { Selection, PublishedMenu } from "@cafe/contracts";
import { c } from "./ar.js";
function normalize(s: string) {
  return s
    .trim()
    .toLowerCase()
    .replace(/[أإآ]/g, "ا")
    .replace(/[٠-٩]/g, (v) => String(v.charCodeAt(0) - 1632));
}
export function showMenu(
  panel: HTMLElement,
  data: PublishedMenu,
  selection: Selection,
  lines: Line[],
  refresh: () => void,
) {
  const search = el("input");
  search.type = "search";
  search.placeholder = c.search;
  search.setAttribute("aria-label", c.search);
  const choices = el("nav"),
    list = el("section"),
    filters = el("section");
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
  const net = (
    navigator as Navigator & {
      connection?: { saveData?: boolean; effectiveType?: string };
    }
  ).connection;
  low.checked =
    !!net?.saveData ||
    ["slow-2g", "2g", "3g"].includes(net?.effectiveType ?? "");
  const bag = basket(panel, data, selection, lines, refresh, () => low.checked);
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
    list.replaceChildren();
    for (const item of data.menu.items) {
      const d = item.details;
      if (
        (category && category !== item.category) ||
        (only.checked && !item.orderable) ||
        !normalize(d.name).includes(normalize(search.value))
      )
        continue;
      const row = el("article"),
        info = el("section");
      if (d.image) row.append(image(item, data.id, low.checked));
      info.append(el("h3", d.name), el("small", c[d.state]));
      if (d.description) info.append(el("p", d.description));
      if (d.allergens) info.append(el("p", c.allergens + " · " + d.allergens));
      info.append(
        el(
          "strong",
          d.sizes.length
            ? d.sizes.map((s) => s.name + " " + amount(s.price)).join(" / ")
            : amount(d.price),
        ),
      );
      if (d.extras.length) {
        const extras = el("details");
        extras.append(el("summary", c.extras));
        for (const o of d.extras)
          extras.append(
            el(
              "p",
              o.name + " · " + (o.available ? amount(o.price) : c.unavailable),
            ),
          );
        info.append(extras);
      }
      if (item.orderable) info.append(bag.choose(item));
      row.append(info);
      list.append(row);
    }
    if (!list.children.length)
      list.append(el("p", data.menu.items.length ? c.noMatch : c.empty));
  }
  search.oninput = draw;
  panel.append(el("h1", c.menu), search, choices, filters, list, bag.open);
  draw();
}
