import {
  estimateUnit as unit,
  groupUsage,
  selectMilk,
  choiceAllergens,
  selectSugar,
} from "@cafe/contracts";
import type {
  CartRequest,
  CartResult,
  CartRow,
  MenuItem,
  PublishedMenu,
  Selection,
} from "@cafe/contracts";
import { c } from "../catalog/ar.js";
import { el, image, decimal, amount } from "../catalog/display.js";
import { billView, submit } from "../orders/track.js";
import { o } from "../orders/ar.js";
import { t } from "./ar.js";

export type Line = {
  row: CartRow;
  note: string;
  unit: number;
  name: string;
  edition: string;
};
function button(label: string, run: () => void) {
  const b = el("button", label);
  b.type = "button";
  b.onclick = run;
  return b;
}
function key(l: Line) {
  return JSON.stringify([
    l.edition,
    l.row.id,
    l.row.size,
    Object.entries(l.row.extras).sort(([a], [b]) => a.localeCompare(b)),
    l.note,
  ]);
}
function count(lines: Line[]) {
  return lines.reduce((sum, l) => sum + l.row.quantity, 0);
}
function commit(lines: Line[], next: Line, previous?: Line, single = false) {
  const copy = structuredClone(lines);
  if (previous) {
    const index = lines.indexOf(previous);
    const original = copy[index];
    if (!original) return false;
    if (single && original.row.quantity > 1) original.row.quantity--;
    else copy.splice(index, 1);
  }
  const same = copy.find((l) => key(l) === key(next));
  if (same) same.row.quantity += next.row.quantity;
  else copy.push(next);
  if (
    copy.length > 50 ||
    count(copy) > 1000 ||
    copy.some((l) => l.row.quantity > 99)
  )
    return false;
  lines.splice(0, lines.length, ...copy);
  return true;
}
export function basket(
  panel: HTMLElement,
  data: PublishedMenu,
  selection: Selection,
  lines: Line[],
  refresh: () => void,
  low: () => boolean,
) {
  const dialog = el("dialog");
  dialog.className = "cart";
  panel.append(dialog);
  const open = button(t.cart, () => review());
  function badge() {
    open.className = "basket";
    open.hidden = !lines.length;
    open.textContent = t.cart + " · " + count(lines);
  }
  function screen(title: string) {
    dialog.className = "cart";
    dialog.replaceChildren(el("h2", title));
    dialog.setAttribute("aria-label", title);
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    dialog.focus();
  }
  function configure(
    item: MenuItem,
    prior?: Line,
    mode: "all" | "single" | "duplicate" | "suggestion" = "all",
  ) {
    const single = mode === "single",
      duplicate = mode === "duplicate",
      fromCart = mode === "suggestion";
    const previous = duplicate ? undefined : prior;
    const d = item.details;
    screen(d.name);
    dialog.classList.add("detail");
    const back = () => (prior || fromCart ? review() : dialog.close());
    dialog.append(button(t.back, back));
    if (d.description) dialog.append(el("p", d.description));
    const declaration = el("p");
    declaration.setAttribute("aria-live", "polite");
    if (d.image) dialog.append(image(item, data.id, low(), true));
    const row: CartRow = prior
      ? structuredClone(prior.row)
      : { id: item.id, size: d.sizes[0]?.name ?? "", extras: {}, quantity: 1 };
    if (single || duplicate) row.quantity = 1;
    const sugar = d.extras.filter((o) => o.group === "sugar"),
      milk = d.extras.filter((o) => o.group === "milk"),
      optional = d.extras.filter(
        (o) => !o.group && !d.groups?.some((g) => g.members.includes(o.name)),
      );
    const status = el("p");
    status.role = "alert";
    const sum = el("strong");
    sum.role = "status";
    const note = el("input");
    note.type = "text";
    note.placeholder = t.placeholder;
    if (d.notes) note.value = previous?.note ?? "";
    const save = button(previous ? t.save : t.add, () => {
      const price = unit(item, row);
      if (price === undefined) return;
      if (
        !commit(
          lines,
          {
            row,
            unit: price,
            name: d.name,
            note: note.value.trim(),
            edition: data.id,
          },
          previous,
          single,
        )
      ) {
        status.textContent = t.limit;
        return;
      }
      badge();
      if (prior || fromCart) review();
      else dialog.close();
    });
    const refreshGroups: Array<() => string> = [];
    function update() {
      const missing = refreshGroups.map((refresh) => refresh()).find(Boolean);
      declaration.textContent =
        c.allergens + " · " + choiceAllergens(d, row.extras);
      const price = unit(item, row);
      sum.textContent =
        price === undefined
          ? sugar.length &&
            !sugar.some((o) => Object.hasOwn(row.extras, o.name))
            ? t.sugarPrompt
            : missing || t.invalid
          : amount(price * row.quantity);
      save.disabled =
        price === undefined || note.getAttribute("aria-invalid") === "true";
      if (prior && prior.edition !== data.id && prior.unit !== price)
        save.textContent = t.accept;
      else save.textContent = previous ? t.save : t.add;
    }
    if (prior && prior.edition !== data.id) {
      dialog.append(
        el("p", t.review + " · " + t.previous + " " + amount(prior.unit)),
      );
      if (unit(item, row) === undefined || (!d.notes && prior.note)) {
        dialog.append(el("p", t.blocked));
        return;
      }
    }
    if (d.sizes.length) {
      const group = el("fieldset");
      group.append(el("legend", t.size));
      for (const s of d.sizes) {
        const label = el("label", s.name + " · " + amount(s.price)),
          radio = el("input");
        radio.type = "radio";
        radio.name = "size";
        radio.checked = row.size === s.name;
        radio.onchange = () => {
          row.size = s.name;
          update();
        };
        label.prepend(radio);
        group.append(label);
      }
      dialog.append(group);
    }
    function step(
      label: string,
      min: number,
      max: number,
      value: number,
      set: (n: number) => void,
      parent: HTMLElement = dialog,
    ) {
      const controls = el("section");
      controls.className = "step";
      const output = el("output");
      const minus = button("−", () => change(-1)),
        plus = button("+", () => change(1));
      minus.setAttribute("aria-label", "− " + label);
      plus.setAttribute("aria-label", "+ " + label);
      function change(delta: number) {
        value += delta;
        minus.disabled = value <= min;
        plus.disabled = value >= max;
        output.textContent = String(value);
        if (delta) {
          set(value);
          update();
        }
      }
      change(0);
      controls.append(el("span", label), minus, output, plus);
      parent.append(controls);
      return { plus, minus };
    }
    if (sugar.length) {
      const group = el("fieldset");
      group.className = "sugar";
      group.append(el("legend", t.sugar));
      for (const o of sugar) {
        const label = el(
            "label",
            o.name + (o.available ? "" : " · " + t.unavailable),
          ),
          radio = el("input");
        radio.type = "radio";
        radio.name = "sugar";
        radio.required = true;
        radio.disabled = !o.available;
        radio.checked = Object.hasOwn(row.extras, o.name);
        radio.onchange = () => {
          row.extras = selectSugar(row.extras, sugar, o.name);
          update();
        };
        label.prepend(radio);
        group.append(label);
      }
      dialog.append(group);
    }
    if (milk.length) {
      const group = el("fieldset");
      group.className = "sugar milk";
      group.append(el("legend", t.milk));
      for (const o of [{ name: "", price: 0, available: true }, ...milk]) {
        const label = el("label", o.name || t.originalMilk);
        if (!o.available) label.append(el("span", t.unavailable));
        else if (o.price) {
          const surcharge = el("span");
          const number = el("bdi", "+" + decimal(o.price));
          number.dir = "ltr";
          surcharge.append(number, " " + c.money);
          label.append(surcharge);
        }
        const radio = el("input");
        radio.type = "radio";
        radio.name = "milk";
        radio.disabled = !o.available;
        radio.checked = o.name
          ? Object.hasOwn(row.extras, o.name)
          : !milk.some((v) => Object.hasOwn(row.extras, v.name));
        radio.onchange = () => {
          row.extras = selectMilk(row.extras, milk, o.name);
          update();
        };
        label.prepend(radio);
        group.append(label);
      }
      dialog.append(group);
    }
    if (d.allergens) dialog.append(declaration);
    for (const group of d.groups ?? []) {
      const panel = el("section");
      panel.className = "extra-pool";
      const summary = el("p");
      summary.setAttribute("aria-live", "polite");
      panel.append(
        el("h3", group.name),
        el(
          "p",
          t.groupRange +
            " " +
            group.minimum +
            " " +
            t.upTo +
            " " +
            group.maximum +
            " · " +
            t.freeCount +
            " " +
            group.free,
        ),
      );
      if (group.free) panel.append(el("small", t.priority));
      panel.append(summary);
      const controls = groupUsage(group, d.extras, row.extras).rows.map(
        ({ choice, quantity }) => {
          if (!choice.available) {
            panel.append(el("p", choice.name + " · " + t.unavailable));
            return;
          }
          const rate = choice.price ? amount(choice.price) : t.free;
          const { plus } = step(
            choice.name,
            0,
            choice.limit,
            quantity,
            (n) => {
              if (n) row.extras = { ...row.extras, [choice.name]: n };
              else delete row.extras[choice.name];
            },
            panel,
          );
          const cost = el("small");
          panel.append(cost);
          return { plus, cost, rate };
        },
      );
      refreshGroups.push(() => {
        const { rows, count, remaining } = groupUsage(
          group,
          d.extras,
          row.extras,
        );
        summary.textContent =
          t.selectedUnits +
          " " +
          count +
          " / " +
          group.maximum +
          " · " +
          t.remainingFree +
          " " +
          remaining;
        rows.forEach(({ quantity, free, choice, charge }, i) => {
          const control = controls[i];
          if (!control) return;
          control.plus.disabled =
            count >= group.maximum || quantity >= choice.limit;
          control.cost.textContent =
            (group.free ? t.afterFree + " · " : "") +
            control.rate +
            (quantity
              ? free === quantity
                ? " · " + t.free
                : (free ? " · " + free + " " + t.free : "") +
                  " · " +
                  t.extraTotal +
                  " " +
                  amount(charge)
              : "");
        });
        return count < group.minimum ? t.missingGroup + " " + group.name : "";
      });
      dialog.append(panel);
    }
    if (optional.length) dialog.append(el("h3", t.options));
    for (const o of optional) {
      if (!o.available) {
        dialog.append(el("p", o.name + " · " + t.unavailable));
        continue;
      }
      const charge = o.price ? amount(o.price) : t.free;
      if (o.limit === 1) {
        const toggle = button(o.name, () => {
          if (Object.hasOwn(row.extras, o.name)) delete row.extras[o.name];
          else row.extras = { ...row.extras, [o.name]: 1 };
          reflect();
          update();
        });
        toggle.className = "choice";
        toggle.append(el("span", charge));
        function reflect() {
          const active = Object.hasOwn(row.extras, o.name);
          toggle.setAttribute("aria-pressed", String(active));
          toggle.setAttribute(
            "aria-label",
            (active ? "− " : "+ ") + o.name + " · " + charge,
          );
        }
        reflect();
        dialog.append(toggle);
        continue;
      }
      step(
        o.name + " · " + charge + " · " + t.maximum + " " + o.limit,
        0,
        o.limit,
        Object.hasOwn(row.extras, o.name) ? (row.extras[o.name] ?? 0) : 0,
        (n) => {
          row.extras = Object.fromEntries([
            ...Object.entries(row.extras).filter(([name]) => name !== o.name),
            ...(n ? [[o.name, n]] : []),
          ]);
        },
      );
    }
    if (d.notes) {
      const label = el("label", t.note);
      const counter = el("small");
      label.className = "note-field";
      const validate = () => {
        const length = Array.from(note.value).length;
        counter.textContent = length + " / 250";
        const invalid =
          length > 250 || /[\p{C}\p{Z}]/u.test(note.value.replace(/ /g, ""));
        note.setAttribute("aria-invalid", String(invalid));
        status.textContent = invalid ? t.invalidNote : "";
        update();
      };
      note.oninput = validate;
      validate();
      label.append(counter, note);
      dialog.append(label);
    }
    if (!single) step(t.count, 1, 99, row.quantity, (n) => (row.quantity = n));
    const footer = el("footer");
    footer.append(save, sum);
    const scroll = el("section");
    scroll.className = "choice-body";
    scroll.append(...dialog.children, status);
    dialog.append(scroll, footer);
    update();
  }
  function review(undo?: () => void) {
    badge();
    screen(t.cart + " · " + t.table + " " + selection.table?.number);
    dialog.append(
      button(t.continue, () => dialog.close()),
      el(
        "p",
        selection.branch +
          " / " +
          selection.table?.area +
          " / " +
          t.table +
          " " +
          selection.table?.number,
      ),
    );
    if (undo) dialog.append(button(t.undo, undo));
    if (!lines.length) {
      dialog.append(el("p", t.empty));
      return;
    }
    let blocked = false;
    const amounts: HTMLElement[] = [];
    for (const l of lines) {
      const r = l.row,
        item = data.menu.items.find((i) => i.id === r.id);
      const block = el("section");
      block.className = "line";
      const price = el("strong", amount(l.unit * r.quantity));
      amounts.push(price);
      if (item?.details.image) block.append(image(item, data.id, low()));
      block.append(
        el("h3", r.quantity + " × " + l.name),
        el(
          "p",
          [
            r.size,
            ...Object.entries(r.extras).map(([name, n]) => n + " × " + name),
          ]
            .filter(Boolean)
            .join(" · "),
        ),
        price,
      );
      if (
        item &&
        l.edition === data.id &&
        item.details.allergens &&
        unit(item, r) !== undefined
      )
        block.append(
          el(
            "p",
            c.allergens + " · " + choiceAllergens(item.details, r.extras),
          ),
        );
      if (l.note) {
        const note = el("p", t.note + " · " + l.note);
        note.className = "line-note";
        block.append(note);
      }
      const current = item && unit(item, r);
      if (!item || current === undefined || (!item.details.notes && l.note)) {
        blocked = true;
        block.append(el("p", t.blocked));
      } else {
        if (l.edition !== data.id) {
          blocked = true;
          block.append(
            el(
              "p",
              t.review +
                " · " +
                item.details.name +
                " · " +
                t.previous +
                " " +
                amount(l.unit) +
                " · " +
                t.current +
                " " +
                amount(current),
            ),
          );
        }
        block.append(button(t.edit, () => configure(item, l)));
        if (l.edition === data.id)
          block.append(
            button(t.duplicate, () => configure(item, l, "duplicate")),
          );
        if (r.quantity > 1)
          block.append(button(t.one, () => configure(item, l, "single")));
      }
      block.append(
        button(t.remove, () => {
          const index = lines.indexOf(l);
          lines.splice(index, 1);
          review(() => {
            lines.splice(index, 0, l);
            review();
          });
        }),
      );
      dialog.append(block);
    }
    const status = el("p");
    status.role = "status";
    dialog.append(el("small", t.local), status);
    if (blocked) return;
    const suggestion = data.menu.items.find(
      (item) => item.orderable && !lines.some((l) => l.row.id === item.id),
    );
    if (suggestion) {
      const offer = el("section");
      offer.className = "suggestion";
      if (suggestion.details.image)
        offer.append(image(suggestion, data.id, low()));
      offer.append(
        button(t.suggest + " " + suggestion.details.name + "؟", () =>
          configure(suggestion, undefined, "suggestion"),
        ),
      );
      status.before(offer);
    }
    const check = button(t.check, () => void calculate());
    const checkout = el("section");
    dialog.append(check, checkout);
    async function calculate() {
      check.disabled = true;
      checkout.replaceChildren();
      status.textContent = t.waiting;
      const body: CartRequest = {
        version: data.version,
        lines: lines.map((l) => l.row),
      };
      try {
        const response = await fetch("/api/v1/customer/quote/", {
          method: "POST",
          mode: "same-origin",
          cache: "no-store",
          redirect: "error",
          signal: AbortSignal.timeout(12000),
          headers: {
            "Content-Type": "application/json",
            "X-Selection": selection.nonce,
            "X-CSRFToken":
              document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
          },
          body: JSON.stringify(body),
        });
        const result: CartResult = await response.json();
        if (!status.isConnected || !dialog.open) return;
        if (result.state === "priced") {
          if (
            !response.ok ||
            result.version !== data.version ||
            result.lines.length !== lines.length
          )
            throw Error("quote");
          amounts.forEach((node, i) => {
            const value = result.lines[i];
            if (value === undefined) throw Error("line");
            node.textContent = amount(value);
          });
          status.textContent = t.sum + " · " + amount(result.total);
          const quote = result.quote;
          if (result.bill && quote) {
            checkout.append(
              billView(result.bill),
              button(o.confirm, () =>
                submit(
                  dialog,
                  selection.nonce,
                  { cart: body, notes: lines.map((l) => l.note), quote },
                  () => review(),
                  () => location.reload(),
                ),
              ),
            );
          } else checkout.append(el("small", o.disabled));
        } else if (result.state === "invalid") status.textContent = t.invalid;
        else {
          status.textContent =
            result.state === "changed" ? t.changed : t.expired;
          check.replaceWith(
            button(t.refresh, () => {
              dialog.close();
              refresh();
            }),
          );
        }
      } catch {
        status.textContent = t.error;
      } finally {
        check.disabled = false;
      }
    }
    void calculate();
  }
  badge();
  if (lines.length) review();
  return {
    open,
    configure,
    choose: (item: MenuItem) => button(t.choose, () => configure(item)),
  };
}
