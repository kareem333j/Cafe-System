import { begin, view } from "./position.js";
import {
  estimateUnit,
  type Bill,
  type CartRow,
  type PublishedMenu,
  type ReceiptTemplate,
} from "@cafe/contracts";
import {
  el,
  button,
  input,
  money,
  summary,
  itemTile,
  stationLabel,
  trayIcon,
  printIcon,
  openReceiptPrinter,
} from "./controls.js";
import { ar, desk as d } from "./ar.js";

import { sampleMenu } from "./showroom.js";
type Item = PublishedMenu["menu"]["items"][number];
type Line = { row: CartRow; item: Item; note: string };
type Payload = Record<string, unknown>;
type Draft = {
  rows: Line[];
  name: string;
  phone: string;
  attempt: string;
  menuVersion?: number | undefined;
};

type Context = {
  sample?: boolean;
  branch: string;
  branchName: () => string;
  receiptTemplate: () => ReceiptTemplate | undefined;
  receiptLogoUrl: () => string | null;
  modal: HTMLDialogElement;
  notice: HTMLElement;
  dialog: (title: string) => void;
  failure: (e: unknown) => string;
  api: <T>(body?: Payload, key?: string, suffix?: string) => Promise<T>;
  command: (data: Payload, key?: string) => Promise<boolean>;
};

export function register(
  host: HTMLElement,
  {
    sample = false,
    branch,
    branchName,
    receiptTemplate,
    receiptLogoUrl,
    modal,
    notice,
    dialog,
    failure,
    api,
    command,
  }: Context,
) {
  const position: typeof view =
    sample && location.pathname !== "/demo/" ? {} : view;
  const draftKey = "cafe.pos.draft:" + branch;
  const name = input(d.name),
    phone = input(d.phone, "tel"),
    search = input(d.menu, "search"),
    products = el("section"),
    cart = el("section"),
    picker = el("section"),
    basket = el("section"),
    tabs = el("nav"),
    totals = el("div"),
    info = el("p"),
    count = el("b"),
    identity = el("div"),
    head = el("div");
  search.title = d.menu + " · F2";
  name.maxLength = 100;
  phone.maxLength = 24;
  phone.dir = "ltr";
  picker.className = "picker";
  basket.className = "basket";
  products.className = "products";
  cart.className = "cart-lines";
  tabs.className = "categories";
  identity.className = "guest";
  head.className = "cart-head";
  totals.className = "cart-total";
  info.role = "status";
  info.className = "picker-status";

  const rows: Line[] = [];
  let data: PublishedMenu | undefined,
    category = "",
    timer: number | undefined,
    revision = 0,
    fetchId = 0,
    attempt: string = crypto.randomUUID(),
    disposed = false,
    quoteId = 0,
    restoredVersion: number | undefined,
    restoredBanner = false,
    lastBill: Bill | undefined;

  function loadDraft(): Draft | null {
    try {
      if (sample) return null;
      const raw = sessionStorage.getItem(draftKey);
      if (!raw) return null;
      const parsed = JSON.parse(raw) as Partial<Draft>;
      if (!Array.isArray(parsed.rows)) return null;
      const validRows = parsed.rows.filter(
        (l): l is Line =>
          Boolean(l) &&
          typeof l === "object" &&
          Boolean(l.row) &&
          typeof l.row.id === "string" &&
          typeof l.row.quantity === "number" &&
          l.row.quantity >= 1 &&
          l.row.quantity <= 99 &&
          Boolean(l.item) &&
          typeof l.item.id === "string" &&
          Boolean(l.item.details) &&
          typeof l.note === "string",
      );
      return {
        rows: validRows,
        name: typeof parsed.name === "string" ? parsed.name : "",
        phone: typeof parsed.phone === "string" ? parsed.phone : "",
        attempt:
          typeof parsed.attempt === "string" && parsed.attempt
            ? parsed.attempt
            : crypto.randomUUID(),
        menuVersion:
          typeof parsed.menuVersion === "number"
            ? parsed.menuVersion
            : undefined,
      };
    } catch {
      return null;
    }
  }

  function saveDraft() {
    if (sample) return;
    try {
      if (!rows.length && !name.value && !phone.value) {
        sessionStorage.removeItem(draftKey);
        return;
      }
      const payload: Draft = {
        rows,
        name: name.value,
        phone: phone.value,
        attempt,
        menuVersion: data?.version ?? restoredVersion,
      };
      sessionStorage.setItem(draftKey, JSON.stringify(payload));
    } catch {
      // Ignore storage quota or restriction errors.
    }
  }

  function clearDraftStorage() {
    if (sample) return;
    try {
      sessionStorage.removeItem(draftKey);
    } catch {
      // Ignore storage errors.
    }
  }

  const savedDraft = loadDraft();
  if (savedDraft) {
    rows.push(...savedDraft.rows);
    name.value = savedDraft.name;
    phone.value = savedDraft.phone;
    attempt = savedDraft.attempt;
    restoredVersion = savedDraft.menuVersion;
    restoredBanner = rows.length > 0;
  }

  const refresh = button(d.refresh, () => void load()),
    review = button(d.quote, () => void checkout(), true),
    printDraftBtn = button(d.printDraft, () => printDraft());
  review.title = d.quote + " · F8";
  printDraftBtn.className = "print-draft-btn";
  printDraftBtn.prepend(printIcon());

  function printDraft(overrideBill?: Bill) {
    if (!rows.length) return;
    let est = 0;
    const printLines = rows.map((line) => {
      const unit = estimateUnit(line.item, line.row) ?? 0;
      est += unit * line.row.quantity;
      return {
        name: line.item.details.name,
        quantity: line.row.quantity,
        unit,
        size: line.row.size,
        extras: line.row.extras,
        note: line.note,
      };
    });
    const billToUse = overrideBill ?? lastBill;
    openReceiptPrinter(modal, {
      branch: branchName(),
      heading: d.counter,
      timestamp: new Date().toLocaleString("ar-EG"),
      customer: name.value.trim(),
      phone: phone.value.trim(),
      status: "draft",
      lines: printLines,
      ...(billToUse ? { bill: billToUse } : { estimatedSubtotal: est }),
      template: receiptTemplate(),
      logoUrl: receiptLogoUrl(),
    });
  }

  const basketFooter = el("div");
  basketFooter.className = "basket-actions";
  basketFooter.append(review, printDraftBtn);

  const controls = el("div");
  controls.className = "finder";
  const density = button(d.compact, () => {
    const on = picker.classList.toggle("compact");
    density.setAttribute("aria-pressed", String(on));
  });
  density.setAttribute("aria-pressed", "false");
  controls.append(search, density);
  if (!sample)
    controls.append(
      button(d.demo, () => openSample()),
      refresh,
    );
  else {
    identity.hidden = true;
    printDraftBtn.hidden = true;
  }
  picker.append(controls, tabs, info, products);

  const clearBtn = button(d.clear, () => {
    if (!rows.length && !name.value && !phone.value) return;
    if (window.confirm(d.clearAsk)) clear();
  });
  clearBtn.className = "clear-cart-btn";
  const headTitle = el("div");
  headTitle.className = "cart-head-title";
  headTitle.append(el("h2", d.basket), count);
  head.append(headTitle, clearBtn);

  identity.append(name, phone);
  name.oninput = saveDraft;
  phone.oninput = saveDraft;

  basket.append(head, identity, cart, totals, basketFooter);

  const jump = el("nav"),
    jumpBasket = button(d.basket, () =>
      basket.scrollIntoView({ block: "start" }),
    );
  jump.className = "register-jump";
  jump.append(
    button(d.newOrder, () => picker.scrollIntoView({ block: "start" })),
    jumpBasket,
    button(ar.live, () =>
      host.parentElement
        ?.querySelector(".archive:not([hidden]), .live-board:not([hidden])")
        ?.scrollIntoView({ block: "start" }),
    ),
  );
  host.append(picker, basket, jump);

  function clear() {
    rows.length = 0;
    name.value = phone.value = "";
    attempt = crypto.randomUUID();
    restoredBanner = false;
    clearDraftStorage();
    paint();
    search.focus();
  }

  function payload() {
    return {
      cart: {
        version: data?.version ?? restoredVersion,
        lines: rows.map((r) => r.row),
      },
      notes: rows.map((r) => r.note),
    };
  }

  async function price() {
    if (sample) {
      const total = rows.reduce(
        (sum, l) => sum + (estimateUnit(l.item, l.row) ?? 0) * l.row.quantity,
        0,
      );
      return { subtotal: total, total, discount: 0, tax: 0, service: 0 };
    }
    return (await api<{ bill: Bill }>({ action: "quote", ...payload() })).bill;
  }

  function buildMeta(line: Line): HTMLElement {
    const meta = el("div");
    meta.className = "line-chips";
    if (line.row.size) {
      const s = el("span", line.row.size);
      s.className = "chip chip-size";
      meta.append(s);
    }
    for (const [k, n] of Object.entries(line.row.extras)) {
      const c = el("span", n > 1 ? n + " × " + k : k);
      c.className = "chip chip-extra";
      meta.append(c);
    }
    return meta;
  }

  async function checkout() {
    if (!rows.length) return;
    for (const f of sample ? [] : [name, phone])
      if (!f.value.trim()) {
        f.focus();
        f.setCustomValidity(d.invalid);
        f.reportValidity();
        f.oninput = () => {
          f.setCustomValidity("");
          saveDraft();
        };
        return;
      }
    const current = ++quoteId;
    const sale = {
      ...payload(),
      name: sample ? d.sampleGuest : name.value.trim(),
      phone: phone.value.trim(),
    };
    dialog(d.review);
    notice.textContent = d.loading;
    const anchor = el("section");
    anchor.className = "checkout-review";
    modal.append(anchor);
    try {
      const bill = await price();
      if (current !== quoteId || !anchor.isConnected || !modal.open) return;
      notice.textContent = "";
      const guestCard = el("div");
      guestCard.className = "review-guest";
      guestCard.append(el("strong", sale.name), el("span", sale.phone));

      const itemsList = el("div");
      itemsList.className = "review-lines";
      for (const line of rows) {
        const unit = estimateUnit(line.item, line.row) ?? 0;
        const rowEl = el("div");
        rowEl.className = "detail-line";
        const body = el("div");
        body.className = "detail-line-body";
        const headRow = el("div");
        headRow.className = "detail-line-head";
        const qtyBadge = el("span", String(line.row.quantity) + "×");
        qtyBadge.className = "qty-pill";
        headRow.append(qtyBadge, el("strong", line.item.details.name));
        body.append(headRow);
        const chips = buildMeta(line);
        if (chips.childElementCount) body.append(chips);
        if (line.note) {
          const noteEl = el("p", d.noteLabel + ": " + line.note);
          noteEl.className = "line-note";
          body.append(noteEl);
        }
        const priceEl = el("b", money(unit * line.row.quantity));
        priceEl.className = "line-price";
        rowEl.append(
          itemTile(
            line.item.details.image,
            line.item.details.name,
            "sm",
            branch,
            {
              itemId: line.item.id,
            },
          ),
          body,
          priceEl,
        );
        itemsList.append(rowEl);
      }

      const reviewActions = el("div");
      reviewActions.className = "dialog-actions";
      const printPreviewBtn = button(d.printDraft, () => printDraft(bill));
      printPreviewBtn.prepend(printIcon());
      if (sample) {
        reviewActions.append(
          button(
            d.finishDemo,
            () => {
              modal.close();
              clear();
              info.textContent = d.demoDone + " · " + money(bill.total);
            },
            true,
          ),
        );
      } else
        reviewActions.append(
          button(
            d.save,
            async () => {
              if (await command({ action: "create", ...sale, bill }, attempt))
                clear();
            },
            true,
          ),
          printPreviewBtn,
        );
      anchor.append(guestCard, itemsList, summary(bill), reviewActions);
    } catch (e) {
      if (anchor.isConnected) notice.textContent = failure(e);
    }
  }

  function paint() {
    const rev = ++revision;
    clearTimeout(timer);
    cart.replaceChildren();
    const qtyTotal = rows.reduce((s, l) => s + l.row.quantity, 0);
    count.textContent = String(qtyTotal);
    jumpBasket.textContent = d.basket + " · " + qtyTotal;
    let subtotal = 0,
      valid = true;

    for (const line of rows) {
      const r = el("article");
      r.className = "cart-line-card";
      const q = line.row.quantity,
        unit = estimateUnit(line.item, line.row);
      if (unit === undefined) valid = false;
      else subtotal += unit * q;

      const body = el("div");
      body.className = "cart-line-body";
      const topRow = el("div");
      topRow.className = "cart-line-top";
      topRow.append(
        el("b", line.item.details.name),
        el("strong", unit === undefined ? d.invalid : money(unit * q)),
      );
      body.append(topRow);
      const chips = buildMeta(line);
      if (chips.childElementCount) body.append(chips);
      if (line.note) {
        const noteEl = el("p", line.note);
        noteEl.className = "line-note";
        body.append(noteEl);
      }

      const actions = el("div");
      actions.className = "cart-line-actions";
      const stepper = el("div");
      stepper.className = "qty-stepper";
      const adjust = (delta: number) => {
        line.row.quantity += delta;
        saveDraft();
        paint();
      };
      const plus = button("+", () => adjust(1)),
        minus = button("−", () => adjust(-1));
      plus.setAttribute("aria-label", d.plus);
      minus.setAttribute("aria-label", d.minus);
      plus.disabled = q >= 99;
      minus.disabled = q <= 1;
      stepper.append(minus, el("b", String(q)), plus);

      const editBtn = button(d.adjust, () => choose(line.item, line));
      editBtn.className = "ghost-btn";
      const delBtn = button(d.remove, () => {
        rows.splice(rows.indexOf(line), 1);
        saveDraft();
        paint();
      });
      delBtn.className = "danger-btn";
      actions.append(stepper, editBtn, delBtn);

      r.append(
        itemTile(
          line.item.details.image,
          line.item.details.name,
          "sm",
          branch,
          {
            itemId: line.item.id,
          },
        ),
        body,
        actions,
      );
      cart.append(r);
    }

    lastBill = undefined;
    review.disabled = !rows.length || !valid || !data;
    printDraftBtn.disabled = !rows.length || !valid;
    if (!rows.length) {
      const empty = el("div");
      empty.className = "cart-empty";
      empty.append(trayIcon(), el("p", d.chooseItems));
      cart.append(empty);
    }

    const totalRow = el("div");
    totalRow.className = "cart-total-row";
    totalRow.append(
      el("span", valid ? (rows.length ? d.estimate : d.total) : d.staleMenu),
      el("strong", valid ? money(subtotal) : "—"),
    );
    totals.replaceChildren(totalRow);

    if (rows.length && valid && data)
      timer = window.setTimeout(async () => {
        try {
          const bill = await price();
          if (rev === revision && !disposed) {
            lastBill = bill;
            totals.replaceChildren(summary(bill));
          }
        } catch (e) {
          if (rev === revision && !disposed)
            totals.replaceChildren(el("p", failure(e)));
        }
      }, 180);
  }

  function addLine(line: Line, original?: Line) {
    const same = rows.find(
      (l) =>
        l !== original &&
        l.row.id === line.row.id &&
        l.row.size === line.row.size &&
        l.note === line.note &&
        JSON.stringify(l.row.extras) === JSON.stringify(line.row.extras),
    );
    if (original) {
      const idx = rows.indexOf(original);
      if (idx !== -1) rows[idx] = line;
    } else if (same && same.row.quantity + line.row.quantity <= 99)
      same.row.quantity += line.row.quantity;
    else rows.push(line);
    restoredBanner = false;
    saveDraft();
    paint();
    cart.scrollTop = cart.scrollHeight;
  }

  function select(item: Item) {
    const detail = item.details;
    if (
      detail.sizes.length > 1 ||
      detail.extras.some((e) => e.group === "sugar") ||
      detail.groups?.some((g) => g.minimum > 0)
    ) {
      choose(item);
      return;
    }
    addLine({
      item,
      note: "",
      row: {
        id: item.id,
        size: detail.sizes[0]?.name ?? "",
        quantity: 1,
        extras: {},
      },
    });
  }

  function choose(item: Item, original?: Line) {
    const detail = item.details;
    dialog(detail.name);
    const editor = el("section");
    editor.className = "item-editor";
    modal.append(editor);

    const hero = el("div");
    hero.className = "editor-hero";
    const heroMeta = el("div");
    heroMeta.className = "editor-hero-meta";
    const stTag = el("span", stationLabel(detail.station));
    stTag.className = "station-tag";
    heroMeta.append(stTag);
    if (detail.description) heroMeta.append(el("p", detail.description));
    if (detail.allergens) {
      const alg = el("small", d.allergenLabel + ": " + detail.allergens);
      alg.className = "allergen-chip";
      heroMeta.append(alg);
    }
    hero.append(
      itemTile(detail.image, detail.name, "hero", branch, { itemId: item.id }),
      heroMeta,
    );
    editor.append(hero);

    const size = el("select");
    size.setAttribute("aria-label", d.choose);
    for (const s of detail.sizes)
      size.add(new Option(s.name + " · " + money(s.price), s.name));
    if (detail.sizes.length) {
      const sizeWrap = el("label", d.choose);
      sizeWrap.className = "editor-field";
      sizeWrap.append(size);
      editor.append(sizeWrap);
    }

    for (const g of detail.groups ?? []) {
      const gp = el(
        "p",
        g.name +
          " · " +
          g.minimum +
          " – " +
          g.maximum +
          " · " +
          g.members.join("، "),
      );
      gp.className = "editor-group-hint";
      editor.append(gp);
    }

    const choices = new Map<string, HTMLInputElement>();
    const extrasList = detail.extras.filter((o) => o.available);
    if (extrasList.length) {
      const groupBox = el("div");
      groupBox.className = "editor-options";
      for (const o of extrasList) {
        const label = el("label");
        label.className = "editor-option";
        const field = input(
          o.name,
          o.group ? "radio" : o.limit === 1 ? "checkbox" : "number",
        );
        field.name = o.group ?? o.name;
        field.min = "0";
        field.max = String(o.limit);
        field.value = o.limit === 1 || o.group ? "1" : "0";
        choices.set(o.name, field);
        const textSpan = el("span", o.name);
        const priceSpan = el("strong", o.price ? money(o.price) : d.optional);
        if (o.allergens) {
          const al = el("small", o.allergens);
          al.className = "option-allergen";
          textSpan.append(al);
        }
        label.append(field, textSpan, priceSpan);
        groupBox.append(label);
      }
      editor.append(groupBox);
    }

    if (detail.extras.some((o) => o.group === "milk")) {
      const reset = button(d.cancelMilk, () => {
        for (const field of choices.values())
          if (field.name === "milk") field.checked = false;
        preview();
      });
      reset.className = "ghost-btn";
      editor.append(reset);
    }

    const qty = input(d.qty, "number"),
      note = input(d.note);
    qty.min = "1";
    qty.max = "99";
    qty.value = "1";
    note.maxLength = 250;
    if (detail.notes) {
      const noteWrap = el("label", d.note);
      noteWrap.className = "editor-field";
      noteWrap.append(note);
      editor.append(noteWrap);
    }

    if (original) {
      size.value = original.row.size;
      note.value = original.note;
      qty.value = String(original.row.quantity);
      for (const [k, field] of choices) {
        const n = original.row.extras[k] ?? 0;
        if (field.type === "number") field.value = String(n);
        else field.checked = n > 0;
      }
    }

    function line() {
      const extras: Record<string, number> = Object.create(null);
      for (const [k, field] of choices) {
        const n =
          field.type === "number" ? Number(field.value) : Number(field.checked);
        if (n) extras[k] = n;
      }
      return {
        item,
        note: note.value,
        row: {
          id: item.id,
          size: size.value,
          quantity: Number(qty.value),
          extras,
        },
      };
    }

    const apply = button(
        original ? d.update : d.add,
        () => {
          if (preview()) {
            addLine(line(), original);
            modal.close();
          }
        },
        true,
      ),
      value = el("strong");
    value.className = "editor-total";

    function preview() {
      const selection = line(),
        unit = estimateUnit(item, selection.row);
      const ok =
        unit !== undefined &&
        qty.checkValidity() &&
        selection.row.quantity >= 1 &&
        [...choices.values()].every((field) => field.checkValidity());
      apply.disabled = !ok;
      value.textContent = ok
        ? money((unit ?? 0) * selection.row.quantity)
        : d.invalid;
      return ok;
    }

    const foot = el("div");
    foot.className = "editor-footer";
    const qtyLabel = el("label", d.qty);
    qtyLabel.className = "editor-qty";
    qtyLabel.append(qty);
    foot.append(qtyLabel, value, apply);
    editor.append(foot);
    editor.oninput = preview;
    preview();
  }

  function list() {
    products.replaceChildren();
    products.scrollTop = 0;
    const q = search.value.trim().toLowerCase();
    for (const item of data?.menu.items ?? []) {
      if (
        !item.orderable ||
        (category && category !== item.category) ||
        !item.details.name.toLowerCase().includes(q)
      )
        continue;
      const tile = el("article");
      tile.className = "product-card";
      const pick = document.createElement("button");
      pick.type = "button";
      pick.className = "product-pick";
      pick.onclick = () => select(item);

      const media = itemTile(
        item.details.image,
        item.details.name,
        "card",
        branch,
        {
          itemId: item.id,
        },
      );
      const body = el("div");
      body.className = "product-meta";
      const topRow = el("div");
      topRow.className = "product-name-row";
      const nameEl = el("span", item.details.name);
      nameEl.className = "product-name";
      const st = el("span", stationLabel(item.details.station));
      st.className = "station-dot station-" + item.details.station;
      topRow.append(nameEl, st);

      const priceEl = el(
        "strong",
        money(item.details.sizes[0]?.price ?? item.details.price),
      );
      priceEl.className = "product-price";
      body.append(topRow, priceEl);
      pick.append(media, body);

      const custom = button(d.adjust, () => choose(item));
      custom.className = "product-custom";
      custom.setAttribute("aria-label", d.adjust + " " + item.details.name);
      tile.append(pick, custom);
      products.append(tile);
    }
    if (!products.childElementCount) {
      const empty = el("div");
      empty.className = "menu-empty";
      empty.append(el("p", d.emptyMenu));
      products.append(empty);
    }
  }

  function categories() {
    tabs.replaceChildren();
    for (const c of [
      { id: "", name: d.all },
      ...(data?.menu.categories ?? []),
    ]) {
      const b = button(c.name, () => {
        category = c.id;
        position.category = category;
        categories();
        list();
      });
      b.setAttribute("aria-pressed", String(c.id === category));
      tabs.append(b);
      if (category && c.id === category)
        b.scrollIntoView({ block: "nearest", inline: "nearest" });
    }
  }

  async function load() {
    const id = ++fetchId;
    refresh.disabled = true;
    info.textContent = ar.busy;
    try {
      const result = sample
        ? sampleMenu()
        : await api<PublishedMenu>(undefined, undefined, "?menu=1");
      if (disposed || id !== fetchId) return;
      const versionChanged =
        rows.length > 0 &&
        ((data && data.version !== result.version) ||
          (restoredVersion !== undefined &&
            restoredVersion !== result.version));
      data = result;
      restoredVersion = result.version;
      category =
        result.menu.categories.find((c) => c.id === position.category)?.id ??
        "";
      position.category = category;
      info.textContent = versionChanged
        ? d.staleMenu
        : restoredBanner
          ? d.restoredDraft
          : "";
      restoredBanner = false;
      for (const line of rows) {
        const current = data.menu.items.find((i) => i.id === line.item.id);
        line.item = current ?? { ...line.item, orderable: false };
      }
      saveDraft();
      categories();
      list();
      paint();
    } catch (e) {
      if (!disposed) info.textContent = failure(e);
    } finally {
      refresh.disabled = false;
    }
  }

  search.oninput = list;
  paint();
  void load();
  return {
    refresh: () => void load(),
    review: () => {
      if (!review.disabled) review.click();
    },
    focus: () => {
      search.focus();
      search.select();
    },
    destroy: () => {
      disposed = true;
      clearTimeout(timer);
      host.replaceChildren();
    },
  };
}

export function openSample(target?: HTMLElement) {
  const overlay = el("dialog");
  const shell = target ?? overlay;
  shell.classList.add("showroom");
  const bar = el("div"),
    body = el("div"),
    modal = el("dialog"),
    notice = el("p");
  modal.className = "counter-dialog";
  notice.role = "status";
  bar.className = "showroom-bar";
  body.className = "sample-grid";
  bar.append(
    el("strong", d.demoTitle),
    el("span", d.demoNote),
    button(d.back, () => {
      if (target) location.assign("/");
      else overlay.close();
    }),
  );
  shell.append(bar, body, modal);
  if (!target) {
    document.body.append(overlay);
    overlay.showModal();
  }
  const offline = async (): Promise<never> => {
    throw Error(d.demoNote);
  };
  if (target) begin("demo");
  const desk = register(body, {
    sample: true,
    branch: "demo",
    branchName: () => d.demoTitle,
    receiptTemplate: () => undefined,
    receiptLogoUrl: () => null,
    modal,
    notice,
    dialog: (title) => {
      const head = el("header");
      head.append(
        el("h2", title),
        button(ar.close, () => modal.close()),
      );
      notice.textContent = "";
      modal.replaceChildren(head, notice);
      modal.showModal();
    },
    failure: () => d.demoNote,
    api: offline,
    command: offline,
  });
  function keyboard(e: KeyboardEvent) {
    if (!shell.contains(e.target as Node)) return;
    e.stopPropagation();
    if (modal.open) return;
    if (e.key === "F2") {
      e.preventDefault();
      desk.focus();
    }
    if (e.key === "F8") {
      e.preventDefault();
      desk.review();
    }
  }
  shell.addEventListener("keydown", keyboard);
  overlay.onclose = () => {
    desk.destroy();
    overlay.remove();
  };
}
