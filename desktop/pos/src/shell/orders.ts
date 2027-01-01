import { view as position } from "./position.js";
import {
  el,
  button,
  input,
  money,
  summary,
  itemTile,
  makeSplitter,
  trayIcon,
  printIcon,
  openReceiptPrinter,
} from "./controls.js";
import { register } from "./register.js";
import type { Bill, ReceiptTemplate } from "@cafe/contracts";
import { ar, desk as d } from "./ar.js";

type Line = {
  index?: number;
  name: string;
  size: string;
  quantity: number;
  unit: number;
  extras: Record<string, number>;
  note: string;
  station: string;
  allergens: string;
  image?: string;
};

type Ticket = {
  requests: { id: string; kind: "water" | "help" | "bill" }[];
  id: string;
  table: number;
  version: number;
  name: string;
  created: string;
  paid: string | null;
  bill: Bill;
  total: number;
  stages: string[];
  lines: Line[];
  state: string;
};

type Board = {
  menuVersion: number | null;
  manual: boolean;
  history: boolean;
  revision: string;
  orders: Ticket[];
  branch: string;
  staff: string;
  receipt?: ReceiptTemplate;
  receiptVersion?: number;
  hasLogo?: boolean;
  stations: string[];
  collect: boolean;
  shift: string | null;
  total: number;
};

type Payload = Record<string, unknown>;

type LayoutState = {
  basketW: number;
  menuPct: number;
  lanes: [number, number, number];
};

const DEFAULT_LAYOUT: LayoutState = {
  basketW: 360,
  menuPct: 47,
  lanes: [1, 1, 1],
};

function clamp(n: number, min: number, max: number) {
  return Math.min(max, Math.max(min, n));
}

function title(t: Ticket) {
  return (
    (t.table ? ar.tableOrder + " " + t.table : d.counter) +
    " · #" +
    t.id.slice(0, 8)
  );
}

function requestLabel(kind: "water" | "help" | "bill") {
  return kind === "water"
    ? d.reqWater
    : kind === "help"
      ? d.reqHelp
      : d.reqBill;
}

export function watchOrders(root: HTMLElement, branch: string) {
  const base = "/api/v1/staff/" + branch + "/counter/";
  const layoutKey = "cafe.pos.layout:" + branch;
  const panel = document.getElementById("console")!,
    working = document.getElementById("working")!,
    waiting = document.getElementById("serving")!,
    ready = document.getElementById("ready")!,
    workspace = document.getElementById("workspace")!;
  const modal = el("dialog"),
    notice = el("p"),
    status = el("p"),
    toolbar = el("section"),
    metrics = el("section"),
    archive = el("section"),
    board = root.parentElement!;
  document.body.append(modal);
  modal.className = "counter-dialog";
  notice.role = status.role = "status";
  toolbar.className = "counter-tools";
  metrics.className = "metrics";
  archive.className = "archive";
  const registerHost = el("div");
  registerHost.className = "register-host";
  registerHost.hidden = true;
  panel.replaceChildren(metrics, toolbar, status, archive);
  panel.after(registerHost);

  // Resizable split layout state (persisted per branch)
  function loadLayout(): LayoutState {
    try {
      const raw = localStorage.getItem(layoutKey);
      if (!raw) return { ...DEFAULT_LAYOUT, lanes: [...DEFAULT_LAYOUT.lanes] };
      const p = JSON.parse(raw) as Partial<LayoutState>;
      const lanes =
        Array.isArray(p.lanes) && p.lanes.length === 3
          ? ([
              clamp(Number(p.lanes[0]) || 1, 0.5, 3),
              clamp(Number(p.lanes[1]) || 1, 0.5, 3),
              clamp(Number(p.lanes[2]) || 1, 0.5, 3),
            ] as [number, number, number])
          : ([...DEFAULT_LAYOUT.lanes] as [number, number, number]);
      return {
        basketW: clamp(Number(p.basketW) || DEFAULT_LAYOUT.basketW, 290, 620),
        menuPct: clamp(Number(p.menuPct) || DEFAULT_LAYOUT.menuPct, 24, 72),
        lanes,
      };
    } catch {
      return { ...DEFAULT_LAYOUT, lanes: [...DEFAULT_LAYOUT.lanes] };
    }
  }

  let layout = loadLayout();
  function applyLayout() {
    const maxBasket = Math.max(
      300,
      Math.min(620, Math.floor(window.innerWidth * 0.48)),
    );
    const bw = clamp(layout.basketW, 290, maxBasket);
    const mp = clamp(layout.menuPct, 24, 72);
    ready.style.setProperty("--basket-w", bw + "px");
    ready.style.setProperty("--menu-fr", mp + "fr");
    ready.style.setProperty("--board-fr", 100 - mp + "fr");
    if (window.innerWidth >= 960 && window.innerHeight >= 620) {
      board.style.gridTemplateColumns =
        `minmax(140px, ${layout.lanes[0]}fr) 8px ` +
        `minmax(140px, ${layout.lanes[1]}fr) 8px ` +
        `minmax(140px, ${layout.lanes[2]}fr)`;
    } else {
      board.style.gridTemplateColumns = "";
    }
  }
  function saveLayout() {
    try {
      localStorage.setItem(layoutKey, JSON.stringify(layout));
    } catch {
      // Ignore storage errors.
    }
  }
  function resetLayout() {
    layout = { ...DEFAULT_LAYOUT, lanes: [...DEFAULT_LAYOUT.lanes] };
    applyLayout();
    saveLayout();
  }
  applyLayout();
  window.addEventListener("resize", applyLayout);

  // Splitters for basket width (vertical), menu/board height (horizontal), and lane widths (vertical)
  const basketSplit = makeSplitter(
    "vertical",
    d.resizeBasket,
    (dx, start) => {
      // RTL: basket sits on the left edge (inline-end); dragging right shrinks it, dragging left widens it.
      layout.basketW = clamp(
        start + dx,
        290,
        Math.max(300, Math.min(620, Math.floor(window.innerWidth * 0.48))),
      );
      applyLayout();
    },
    () => layout.basketW,
    () => {
      layout.basketW = DEFAULT_LAYOUT.basketW;
      applyLayout();
    },
    saveLayout,
  );
  basketSplit.classList.add("split-basket");

  const rowSplit = makeSplitter(
    "horizontal",
    d.resizeMenu,
    (dy, start) => {
      const totalH = Math.max(320, ready.clientHeight - 108);
      layout.menuPct = clamp(start + (dy / totalH) * 100, 24, 72);
      applyLayout();
    },
    () => layout.menuPct,
    () => {
      layout.menuPct = DEFAULT_LAYOUT.menuPct;
      applyLayout();
    },
    saveLayout,
  );
  rowSplit.classList.add("split-row");

  const laneSplit1 = makeSplitter(
    "vertical",
    d.resizeLane,
    (dx, start) => {
      const totalW = Math.max(360, board.clientWidth);
      const sum = layout.lanes[0] + layout.lanes[1] + layout.lanes[2];
      const delta = (-dx / totalW) * sum;
      const pair = start + layout.lanes[1];
      const next0 = clamp(start + delta, 0.55, pair - 0.55);
      layout.lanes[0] = next0;
      layout.lanes[1] = pair - next0;
      applyLayout();
    },
    () => layout.lanes[0],
    () => {
      layout.lanes = [...DEFAULT_LAYOUT.lanes];
      applyLayout();
    },
    saveLayout,
  );
  laneSplit1.classList.add("split-lane-1");

  const laneSplit2 = makeSplitter(
    "vertical",
    d.resizeLane,
    (dx, start) => {
      const totalW = Math.max(360, board.clientWidth);
      const sum = layout.lanes[0] + layout.lanes[1] + layout.lanes[2];
      const delta = (-dx / totalW) * sum;
      const pair = start + layout.lanes[2];
      const next1 = clamp(start + delta, 0.55, pair - 0.55);
      layout.lanes[1] = next1;
      layout.lanes[2] = pair - next1;
      applyLayout();
    },
    () => layout.lanes[1],
    () => {
      layout.lanes = [...DEFAULT_LAYOUT.lanes];
      applyLayout();
    },
    saveLayout,
  );
  laneSplit2.classList.add("split-lane-2");

  // Mount splitters in DOM (hidden on mobile via CSS)
  ready.append(basketSplit, rowSplit);
  board.insertBefore(laneSplit1, working);
  board.insertBefore(laneSplit2, waiting);

  let sale: ReturnType<typeof register> | undefined;
  const filters = new Map<HTMLElement, HTMLInputElement>();
  let state: Board | undefined,
    stopped = false,
    busy = false,
    reading = false,
    serial = 0,
    timer: number | undefined,
    past = position.archive === "true",
    signature = "";
  const attempts = new Map<string, string>();

  async function api<T>(body?: Payload, key?: string, suffix = ""): Promise<T> {
    const response = await fetch(base + suffix, {
      method: body ? "POST" : "GET",
      cache: "no-store",
      mode: "same-origin",
      redirect: "error",
      signal: AbortSignal.timeout(12000),
      headers: {
        "Content-Type": "application/json",
        ...(!body && !suffix && signature && state
          ? { "X-Board-Revision": state.revision }
          : {}),
        "X-CSRFToken":
          document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
        "Idempotency-Key": key ?? crypto.randomUUID(),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    const result = await response.json();
    if (!response.ok)
      throw Error(
        (
          {
            password: d.badPassword,
            closed: d.locked,
            denied: d.denied,
            changed: d.changed,
            invalid: d.invalid,
            limited: d.limit,
            unconfigured: d.config,
          } as Record<string, string>
        )[String(result.state)] ?? d.offline,
      );
    return result;
  }

  function failure(e: unknown) {
    return e instanceof Error && Object.values<string>(d).includes(e.message)
      ? e.message
      : d.offline;
  }

  function dialog(label: string) {
    const heading = el("header");
    heading.className = "screen-only";
    const closeBtn = button(d.no, () => modal.close());
    closeBtn.className = "ghost-btn";
    heading.append(el("h2", label), closeBtn);
    notice.textContent = "";
    notice.className = "screen-only";
    modal.replaceChildren(heading, notice);
    modal.setAttribute("aria-label", label);
    if (!modal.open) modal.showModal();
    modal.scrollTop = 0;
  }

  async function command(data: Payload, attempt?: string) {
    if (stopped || busy) return false;
    busy = true;
    serial++;
    clearTimeout(timer);
    panel.inert = board.inert = modal.inert = true;
    const safe = { ...data };
    delete safe.password;
    const id = attempt ?? JSON.stringify(safe);
    const key = attempts.get(id) ?? crypto.randomUUID();
    attempts.set(id, key);
    try {
      await api(data, key);
      if (stopped) return false;
      attempts.delete(id);
      modal.close();
      signature = "";
      status.textContent = d.saved;
      return true;
    } catch (e) {
      (modal.open ? notice : status).textContent = failure(e);
      return false;
    } finally {
      busy = false;
      panel.inert = board.inert = modal.inert = false;
      void sync();
    }
  }

  function renderLineMeta(l: Line): HTMLElement {
    const chips = el("div");
    chips.className = "line-chips";
    if (l.size) {
      const s = el("span", l.size);
      s.className = "chip chip-size";
      chips.append(s);
    }
    for (const [k, n] of Object.entries(l.extras)) {
      const e = el("span", n > 1 ? n + " × " + k : k);
      e.className = "chip chip-extra";
      chips.append(e);
    }
    return chips;
  }

  function receiptLogoUrl() {
    return state?.hasLogo
      ? `/api/v1/staff/${branch}/counter/logo/?v=${state.receiptVersion ?? 0}`
      : null;
  }

  function printTicket(t: Ticket) {
    openReceiptPrinter(modal, {
      branch: state?.branch ?? "",
      heading: t.table ? ar.tableOrder + " " + t.table : d.counter,
      ref: t.id,
      timestamp: new Date(t.paid ?? t.created).toLocaleString("ar-EG"),
      customer: t.name,
      status: t.paid ? "paid" : "unpaid",
      lines: t.lines.map((l) => ({
        name: l.name,
        quantity: l.quantity,
        unit: l.unit,
        size: l.size,
        extras: l.extras,
        note: t.paid ? "" : l.note,
      })),
      bill: t.bill,
      template: state?.receipt,
      logoUrl: receiptLogoUrl(),
    });
  }

  function receipt(t: Ticket) {
    dialog(t.paid ? d.invoice : d.details);
    const page = el("section");
    page.className = "receipt";
    const meta = el("div");
    meta.className = "receipt-meta";
    meta.append(
      el("h2", state?.branch),
      el("strong", title(t)),
      el("small", t.id),
      el("p", new Date(t.paid ?? t.created).toLocaleString("ar-EG")),
    );
    if (t.name) meta.append(el("p", t.name));
    page.append(meta);

    const itemsBox = el("div");
    itemsBox.className = "receipt-items";
    t.lines.forEach((l, idx) => {
      const row = el("div");
      row.className = "detail-line";
      const body = el("div");
      body.className = "detail-line-body";
      const head = el("div");
      head.className = "detail-line-head";
      const qty = el("span", String(l.quantity) + "×");
      qty.className = "qty-pill";
      head.append(qty, el("strong", l.name));
      body.append(head);
      const chips = renderLineMeta(l);
      if (chips.childElementCount) body.append(chips);
      if (!t.paid) {
        if (l.note) {
          const noteEl = el("p", d.noteLabel + ": " + l.note);
          noteEl.className = "line-note";
          body.append(noteEl);
        }
        if (l.allergens) {
          const alg = el("small", ar.prepAllergens + ": " + l.allergens);
          alg.className = "allergen-chip";
          body.append(alg);
        }
      }
      const priceCol = el("div");
      priceCol.className = "detail-line-price";
      priceCol.append(
        el("b", money(l.unit * l.quantity)),
        el("small", money(l.unit) + " × " + l.quantity),
      );
      row.append(
        itemTile(l.image, l.name, "md", branch, {
          orderId: t.id,
          lineIndex: l.index ?? idx,
        }),
        body,
        priceCol,
      );
      itemsBox.append(row);
    });
    page.append(itemsBox, summary(t.bill));
    modal.append(page);

    const footer = el("div");
    footer.className = "dialog-actions screen-only";
    const printBtn = button(t.paid ? d.print : d.printReceipt, () =>
      printTicket(t),
    );
    printBtn.prepend(printIcon());
    if (t.paid) {
      page.append(el("b", d.invoice));
      printBtn.className = "primary";
      footer.append(printBtn);
    } else {
      actions(t, footer);
      footer.append(printBtn);
    }
    if (footer.childElementCount) modal.append(footer);
  }

  function pay(t: Ticket) {
    dialog(d.pay);
    const shift = state?.shift;
    const received = input(d.received),
      change = el("b");
    change.className = "pay-change";
    received.inputMode = "decimal";
    received.value =
      String(BigInt(t.total) / 100n) +
      "." +
      String(t.total % 100).padStart(2, "0");
    const confirm = button(
      d.confirm,
      () =>
        void command({
          action: "pay",
          id: t.id,
          version: t.version,
          amount: t.total,
          shift,
        }),
      true,
    );
    received.oninput = () => {
      const v = received.value
        .trim()
        .replace("٫", ".")
        .replace(/[٠-٩]/g, (x) => String(x.charCodeAt(0) - 1632));
      const parts = v.split(".");
      const n = /^\d{1,13}(\.\d{0,2})?$/.test(v)
        ? Number(parts[0]) * 100 + Number((parts[1] ?? "").padEnd(2, "0"))
        : -1;
      confirm.disabled = n < t.total;
      change.textContent = confirm.disabled
        ? d.exact
        : d.change + " · " + money(n - t.total);
    };
    modal.append(
      el("h3", title(t)),
      summary(t.bill),
      el("p", d.received),
      received,
      change,
      confirm,
    );
    received.dispatchEvent(new Event("input"));
    received.select();
  }

  function actions(t: Ticket, box: HTMLElement) {
    if (!state || t.paid) return;
    for (const item of t.requests) {
      const btn = button(
        d[item.kind],
        () => void command({ action: "resolve", signal: item.id }),
      );
      btn.className = "signal-btn";
      box.append(btn);
    }
    const s = state.stations;
    const advance = (label: string, action: string) =>
      box.append(
        button(
          label,
          () => void command({ action, id: t.id, version: t.version }),
          true,
        ),
      );
    if (t.state === "submitted") {
      advance(ar.acceptOrder, "accept");
      return;
    }
    const next = t.stages.includes("waiting")
      ? "waiting"
      : t.stages.includes("preparing")
        ? "preparing"
        : "ready";
    if (next !== "ready") {
      if (
        t.lines.every((l, i) => t.stages[i] !== next || s.includes(l.station))
      )
        advance(
          next === "waiting" ? d.start : d.finish,
          next === "waiting" ? "start" : "finish",
        );
      return;
    }
    if (t.state !== "served" && s.includes("handoff"))
      advance(d.serve, "serve");
    if (state.collect && (t.state === "served" || s.includes("handoff"))) {
      if (state.shift) box.append(button(d.pay, () => pay(t), true));
      else box.append(el("small", d.need));
    }
  }

  function card(t: Ticket) {
    const a = el("article");
    a.className = "ticket-card";
    if (t.requests.length) a.classList.add("has-signal");

    const head = el("div");
    head.className = "ticket-head";
    const badge = el(
      "strong",
      t.table ? ar.tableOrder + " " + t.table : d.counter,
    );
    badge.className = t.table ? "seat-badge is-table" : "seat-badge is-counter";
    const code = el("small", "#" + t.id.slice(0, 8));
    code.className = "order-code";
    const timeEl = el(
      "small",
      new Date(t.created).toLocaleTimeString("ar-EG", {
        hour: "2-digit",
        minute: "2-digit",
      }),
    );
    timeEl.className = "ticket-time";
    head.append(badge, code, timeEl);
    a.append(head);

    if (t.name) {
      const guestEl = el("small", t.name);
      guestEl.className = "ticket-guest";
      a.append(guestEl);
    }

    if (t.requests.length) {
      const sigRow = el("div");
      sigRow.className = "signal-pills";
      for (const req of t.requests) {
        const pill = el("span", requestLabel(req.kind));
        pill.className = "signal-pill";
        sigRow.append(pill);
      }
      a.append(sigRow);
    }

    const linesWrap = el("div");
    linesWrap.className = "ticket-lines";
    t.lines.forEach((l, idx) => {
      const lineEl = el("div");
      lineEl.className = "ticket-line";
      const body = el("div");
      body.className = "ticket-line-body";
      const nameRow = el("div");
      nameRow.className = "ticket-line-name";
      const qBadge = el("span", l.quantity + "×");
      qBadge.className = "qty-pill";
      nameRow.append(qBadge, el("span", l.name));
      body.append(nameRow);
      const chips = renderLineMeta(l);
      if (chips.childElementCount) body.append(chips);
      if (l.note && !t.paid) {
        const noteEl = el("small", l.note);
        noteEl.className = "line-note";
        body.append(noteEl);
      }
      lineEl.append(
        itemTile(l.image, l.name, "xs", branch, {
          orderId: t.id,
          lineIndex: l.index ?? idx,
        }),
        body,
      );
      linesWrap.append(lineEl);
    });
    a.append(linesWrap);

    const foot = el("div");
    foot.className = "ticket-foot";
    const totalEl = el("b", money(t.total));
    totalEl.className = "ticket-total";
    const btns = el("div");
    btns.className = "ticket-actions";
    const detailBtn = button(d.details, () => receipt(t));
    const printBtn = button("", () => printTicket(t));
    printBtn.className = "icon-print-btn";
    printBtn.title = t.paid ? d.print : d.printReceipt;
    printBtn.setAttribute("aria-label", t.paid ? d.print : d.printReceipt);
    printBtn.append(printIcon());
    btns.append(detailBtn, printBtn);
    actions(t, btns);
    foot.append(totalEl, btns);
    a.append(foot);
    return a;
  }

  function shift(b: Board) {
    if (!b.shift) {
      void command({ action: "open" });
      return;
    }
    dialog(d.close);
    const pass = input(d.pass, "password"),
      confirm = button(
        d.close,
        () => {
          const password = pass.value;
          pass.value = "";
          void command({
            action: "close",
            shift: b.shift,
            total: b.total,
            password,
          });
        },
        true,
      );
    modal.append(
      el("p", b.staff + " · " + b.branch),
      el("h2", d.sales + " · " + money(b.total)),
      pass,
      confirm,
    );
    pass.focus();
  }

  const invoices = document.getElementById("invoices")!;
  invoices.onclick = () => {
    invoices.setAttribute("aria-pressed", "true");
    search(true);
  };
  modal.addEventListener("close", () => {
    invoices.setAttribute("aria-pressed", "false");
  });

  function search(paidOnly = false) {
    dialog(paidOnly ? ar.invoices : d.find);
    const field = input(paidOnly ? d.lookup : d.search),
      list = el("section");
    list.className = "search-results";
    async function find() {
      if (field.value.trim().length < 2 && !(paidOnly && !field.value)) return;
      const q = field.value;
      try {
        list.replaceChildren();
        notice.textContent = ar.busy;
        const r = await api<Board>({ action: "search", query: q });
        if (q !== field.value || !list.isConnected) return;
        const matches = paidOnly ? r.orders.filter((t) => t.paid) : r.orders;
        notice.textContent = matches.length
          ? paidOnly && !q
            ? d.archive
            : d.results
          : d.empty;
        list.replaceChildren(...matches.map(card));
      } catch (e) {
        if (list.isConnected && q === field.value)
          notice.textContent = failure(e);
      }
    }
    field.onkeydown = (e) => {
      if (e.key === "Enter") void find();
    };
    if (state?.history) {
      modal.append(
        field,
        button(d.find, () => void find(), true),
      );
      field.focus();
    }
    modal.append(list);
    if (paidOnly) void find();
  }

  function draw(b: Board) {
    invoices.hidden = false;
    if (
      state &&
      ((state.manual && !b.manual) ||
        (state.history && !b.history) ||
        (state.collect && !b.collect))
    )
      modal.close();
    if (state && state.menuVersion !== b.menuVersion && b.manual) {
      modal.close();
      sale?.refresh();
    }
    state = b;
    registerHost.hidden = !b.manual;
    ready.classList.toggle("has-register", b.manual);
    basketSplit.hidden = !b.manual;
    rowSplit.hidden = !b.manual;
    if (!b.manual) {
      sale?.destroy();
      sale = undefined;
    } else
      sale ??= register(registerHost, {
        branch,
        branchName: () => state?.branch ?? "",
        receiptTemplate: () => state?.receipt,
        receiptLogoUrl,
        api,
        modal,
        notice,
        dialog,
        command,
        failure,
      });

    const pending = b.orders.filter((t) => !t.paid),
      done = b.orders.filter((t) => t.paid),
      readyList = pending.filter((t) => ["ready", "served"].includes(t.state)),
      incoming = pending.filter((t) => t.state === "submitted"),
      active = pending.filter(
        (t) => !readyList.includes(t) && !incoming.includes(t),
      );

    metrics.replaceChildren();
    for (const [label, value, kind] of [
      [d.unpaid, String(pending.length), "open"],
      [d.waiting, String(readyList.length), "ready"],
      [d.paid, String(done.length), "done"],
      ...(b.collect ? [[d.sales, money(b.total), "sales"]] : []),
    ]) {
      const item = el("section");
      item.dataset.metric = kind;
      item.append(el("small", label), el("strong", value));
      metrics.append(item);
    }

    const resetBtn = button(d.resetLayout, resetLayout);
    resetBtn.className = "layout-reset-btn";

    toolbar.replaceChildren(
      ...(b.manual ? [button("＋ " + d.new, () => sale?.focus(), true)] : []),
      button(past ? d.live : d.archive, () => {
        past = !past;
        position.archive = String(past);
        draw(b);
      }),
      ...(b.history ? [button(d.find, () => search())] : []),
      button(ar.prepRefresh, () => {
        status.textContent = "";
        void sync();
      }),
      ...(b.manual ? [resetBtn] : []),
    );
    if (b.history) {
      const find = Array.from(toolbar.querySelectorAll("button")).find(
        (v) => v.textContent === d.find,
      );
      if (find) find.title = d.find + " · F4";
    }
    if (b.collect)
      toolbar.append(button(b.shift ? d.close : d.open, () => shift(b)));
    const who = el(
      "small",
      b.staff + " · " + (b.shift ? d.openShift : d.closed),
    );
    who.className = b.shift ? "shift-pill is-open" : "shift-pill is-closed";
    if (b.collect) toolbar.append(who);

    board.hidden = past;
    archive.hidden = !past;

    function lane(
      box: HTMLElement,
      label: string,
      rows: Ticket[],
      emptyText: string,
    ) {
      const field =
        filters.get(box) ?? input(d.filter + " · " + label, "search");
      if (!filters.has(box)) {
        filters.set(box, field);
        const h = el("h3");
        h.className = "lane-head";
        box.replaceChildren(h, field, el("div"));
        box.classList.add("queue");
      }
      const results = box.lastElementChild!;
      function render() {
        const q = field.value.trim().toLowerCase();
        const matches = q
          ? rows.filter((t) =>
              [t.name, t.id, title(t), ...t.lines.map((l) => l.name)]
                .join(" ")
                .toLowerCase()
                .includes(q),
            )
          : rows;
        const headEl = box.firstElementChild!;
        const titleSpan = el("span", label);
        const countBadge = el("b", String(matches.length));
        countBadge.className = "lane-count";
        headEl.replaceChildren(titleSpan, countBadge);
        results.replaceChildren(...matches.map(card));
        if (!matches.length) {
          const empty = el("div");
          empty.className = "lane-empty";
          empty.append(trayIcon(), el("p", emptyText));
          results.append(empty);
        }
      }
      field.oninput = render;
      render();
    }

    if (past) lane(archive, d.archive, done, d.emptyDone);
    working.hidden = waiting.hidden = false;
    lane(root, ar.incoming, incoming, d.emptyPending);
    lane(working, d.working, active, d.emptyWorking);
    lane(waiting, d.waiting, readyList, d.emptyWaiting);
  }

  async function sync() {
    if (stopped || busy || document.body.dataset.view !== "orders") return;
    clearTimeout(timer);
    const generation = ++serial;
    reading = true;
    try {
      const data = await api<Board | { unchanged: true }>();
      if ("unchanged" in data) return;
      if (stopped || generation !== serial) return;
      const hash = data.revision;
      if (signature !== hash) {
        signature = hash;
        draw(data);
      }
      if (status.textContent === d.offline) status.textContent = "";
    } catch (e) {
      if (!stopped && generation === serial) {
        signature = "";
        invoices.hidden = true;
        state = undefined;
        registerHost.hidden = true;
        ready.classList.remove("has-register");
        basketSplit.hidden = true;
        rowSplit.hidden = true;
        if (failure(e) === d.denied) {
          sale?.destroy();
          sale = undefined;
        }
        filters.clear();
        modal.close();
        metrics.replaceChildren();
        archive.replaceChildren();
        toolbar.replaceChildren(button(ar.prepRefresh, () => void sync()));
        for (const box of [root, working, waiting]) box.replaceChildren();
        status.textContent = failure(e);
      }
    } finally {
      reading = false;
      if (!stopped && generation === serial)
        timer = window.setTimeout(
          () => void sync(),
          document.hidden ? 15000 : state ? 2000 : 5000,
        );
    }
  }

  function shortcuts(e: KeyboardEvent) {
    if (
      !state ||
      busy ||
      e.repeat ||
      e.altKey ||
      e.ctrlKey ||
      e.metaKey ||
      document.querySelector("dialog[open]") ||
      document.body.dataset.view !== "orders"
    )
      return;
    if (e.key === "F2" && sale) sale.focus();
    else if (e.key === "F4" && state.history) search();
    else if (e.key === "F8" && sale) sale.review();
    else return;
    e.preventDefault();
  }

  document.addEventListener("keydown", shortcuts);
  function onView() {
    if (!reading) void sync();
  }
  document.addEventListener("visibilitychange", onView);
  workspace.addEventListener("viewchange", onView);
  void sync();

  return () => {
    stopped = true;
    invoices.hidden = true;
    invoices.onclick = null;
    clearTimeout(timer);
    window.removeEventListener("resize", applyLayout);
    document.removeEventListener("visibilitychange", onView);
    workspace.removeEventListener("viewchange", onView);
    sale?.destroy();
    registerHost.remove();
    basketSplit.remove();
    rowSplit.remove();
    laneSplit1.remove();
    laneSplit2.remove();
    ready.classList.remove("has-register");
    document.removeEventListener("keydown", shortcuts);
    modal.remove();
    for (const box of [archive, root, working, waiting])
      box.classList.remove("queue");
    for (const box of [root, working, waiting, panel]) box.replaceChildren();
    board.style.gridTemplateColumns = "";
    board.hidden = false;
  };
}
