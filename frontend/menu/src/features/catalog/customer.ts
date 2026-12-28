import type { MenuItem, PublishedMenu } from "@cafe/contracts";
import { c } from "./ar.js";
const amount = (v: number) =>
  String(BigInt(v) / 100n) +
  "." +
  String(BigInt(v) % 100n).padStart(2, "0") +
  " " +
  c.money;
function normalize(s: string) {
  return s
    .trim()
    .toLowerCase()
    .replace(/[أإآ]/g, "ا")
    .replace(/[٠-٩]/g, (v) => String(v.charCodeAt(0) - 1632));
}
function el<K extends keyof HTMLElementTagNameMap>(tag: K, label = "") {
  const element = document.createElement(tag);
  element.textContent = label;
  return element;
}
function image(item: MenuItem, edition: string, low: boolean) {
  const frame = el("picture"),
    img = el("img"),
    ref = item.details.image,
    local = ref.includes(":");
  const url = (w: number, format: string) =>
    local
      ? "/api/v1/customer/" +
        edition +
        "/" +
        item.id +
        "/" +
        w +
        "." +
        format +
        "/"
      : "/menu/media/" + ref + "-" + w + ".webp";
  const variants = (format: string) =>
    [96, 160, 320].map((w) => url(w, format) + " " + w + "w").join(",");
  frame.className = ref.endsWith(":cut") ? "cut" : "";
  img.alt = item.details.name;
  img.width = 96;
  img.height = 96;
  img.loading = "lazy";
  img.decoding = "async";
  img.sizes = "96px";
  const source = el("source");
  source.type = "image/webp";
  source.sizes = "96px";
  source.srcset = low ? url(96, "webp") : variants("webp");
  let failed = false;
  img.onerror = () => {
    if (!failed) {
      failed = true;
      source.remove();
      img.src = url(96, local ? "jpeg" : "webp");
      return;
    }
    const retry = el("button", c.retry);
    retry.onclick = () => frame.replaceWith(image(item, edition, low));
    frame.replaceChildren(retry);
  };
  frame.append(source, img);
  img.src = url(96, local ? "jpeg" : "webp");
  return frame;
}
export function showMenu(panel: HTMLElement, data: PublishedMenu) {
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
      row.append(info);
      list.append(row);
    }
    if (!list.children.length)
      list.append(el("p", data.menu.items.length ? c.noMatch : c.empty));
  }
  search.oninput = draw;
  panel.append(el("h1", c.menu), search, choices, filters, list);
  draw();
}
