import { remember, takeView, restoreTop } from "../position.js";
import type { MenuDirectory, PublicMenu } from "@cafe/contracts";
import { c } from "./ar.js";
import { amount, el, image } from "./display.js";

async function read<T>(path: string): Promise<T> {
  const res = await fetch(path, {
    credentials: "omit",
    mode: "same-origin",
    redirect: "error",
    signal: AbortSignal.timeout(12000),
  });
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}
export async function browse(root: HTMLElement, site: string) {
  const base = "/api/v1/" + site + "/";
  root.className = "public-menu";
  root.replaceChildren(el("p", c.publicMenu));
  try {
    const initial = document.getElementById("menu-directory");
    initial?.remove();
    const { name, branches }: MenuDirectory = initial?.textContent
      ? JSON.parse(initial.textContent)
      : await read<MenuDirectory>(base);
    document.title = name + " · " + c.publicMenu;
    const head = el("header");
    head.append(
      el("small", c.publicMenu),
      el("h1", name),
      el("span", c.browseHint),
    );
    root.replaceChildren(head);
    const requested = new URLSearchParams(location.search).get("branch");
    const branch =
      requested === null && branches.length === 1
        ? branches[0]
        : branches.find((b) => b.slug === requested);
    if (!branch || branches.length > 1) {
      const nav = el("nav");
      nav.setAttribute("aria-label", c.branchPicker);
      for (const b of branches) {
        const link = el("a", b.name + " · " + b.slug);
        link.href = "?branch=" + b.slug;
        if (b === branch) link.setAttribute("aria-current", "page");
        nav.append(link);
      }
      root.append(
        el(
          "h2",
          requested !== null && !branch ? c.missingBranch : c.branchPicker,
        ),
        nav,
      );
    }
    if (!branch) return;
    const path = base + "branches/" + branch.slug + "/menu";
    root.append(el("h2", branch.name));
    const menu = await read<PublicMenu>(path);
    const search = el("input"),
      filters = el("nav"),
      grid = el("section"),
      empty = el("p", c.empty);
    search.type = "search";
    search.placeholder = c.search;
    search.setAttribute("aria-label", c.search);
    root.append(search, filters, grid, empty);
    const scope = path,
      view = takeView(scope);
    let category =
      menu.categories.find((c) => c.id === view.category)?.id ?? "";
    remember(() => ({
      scope,
      category,
      expanded: Array.from(
        grid.querySelectorAll("details[open]"),
        (d) => d.id,
      ).join(","),
    }));
    const cards = menu.items.map((item) => {
      const card = el("article"),
        d = item.details;
      if (d.image) card.append(image(item, menu.id, false, false, path + "/"));
      card.append(el("h3", d.name), el("strong", amount(d.price)));
      if (d.state !== "available") card.append(el("mark", c[d.state]));
      if (d.description) card.append(el("p", d.description));
      if (d.allergens)
        card.append(el("small", c.allergens + " · " + d.allergens));
      for (const [title, choices] of [
        [c.sizesLabel, d.sizes],
        [c.extras, d.extras.filter((x) => x.available)],
      ] as const) {
        if (!choices.length) continue;
        const info = el("details");
        info.id =
          "option-" + item.id + "-" + (title === c.extras ? "extras" : "sizes");
        info.open = view.expanded?.split(",").includes(info.id) ?? false;
        info.append(el("summary", title));
        for (const option of choices)
          info.append(
            el(
              "p",
              option.name +
                " · " +
                amount(option.price) +
                ("allergens" in option && option.allergens
                  ? " · " + option.allergens
                  : ""),
            ),
          );
        card.append(info);
      }
      grid.append(card);
      return {
        card,
        id: item.category,
        text: (d.name + " " + d.description).toLowerCase(),
      };
    });
    function filter() {
      const query = search.value.trim().toLowerCase();
      let count = 0;
      for (const { card, id, text } of cards) {
        card.hidden = !!(category && category !== id) || !text.includes(query);
        if (!card.hidden) count++;
      }
      empty.hidden = count > 0;
    }
    search.oninput = filter;
    for (const section of [{ id: "", name: c.all }, ...menu.categories]) {
      const button = el("button", section.name);
      button.setAttribute("aria-pressed", String(section.id === category));
      button.onclick = () => {
        category = section.id;
        filters
          .querySelector("[aria-pressed=true]")
          ?.setAttribute("aria-pressed", "false");
        button.setAttribute("aria-pressed", "true");
        filter();
      };
      filters.append(button);
    }
    filter();
    restoreTop(view);
  } catch (err) {
    const retry = el("button", c.reloadMenu);
    retry.onclick = () => void browse(root, site);
    root.append(
      el(
        "p",
        err instanceof Error && err.message === "404" ? c.empty : c.publicError,
      ),
      retry,
    );
  }
}
