import type { Bill, ReceiptSection, ReceiptTemplate } from "@cafe/contracts";
import { ar, desk as d } from "./ar.js";

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, text = "") {
  const e = document.createElement(tag);
  e.textContent = text;
  return e;
}

export function button(label: string, run: () => void, primary = false) {
  const b = el("button", label);
  b.type = "button";
  b.onclick = run;
  if (primary) b.className = "primary";
  return b;
}

export function input(label: string, type = "text") {
  const field = el("input");
  field.type = type;
  field.placeholder = label;
  field.setAttribute("aria-label", label);
  field.autocomplete = "off";
  return field;
}

export function money(n: number) {
  return (
    (BigInt(n) / 100n).toString() +
    "." +
    String(n % 100).padStart(2, "0") +
    " " +
    ar.moneyOrder
  );
}

export function summary(b: Bill) {
  const box = el("section");
  box.className = "amounts";
  for (const k of [
    "subtotal",
    "discount",
    "service",
    "tax",
    "total",
  ] as const) {
    const row = el("div");
    row.append(el("span", d[k]), el("b", money(b[k])));
    box.append(row);
  }
  return box;
}

const SVG_NS = "http://www.w3.org/2000/svg";

function svgIcon(paths: string[], viewBox = "0 0 24 24"): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", viewBox);
  svg.setAttribute("aria-hidden", "true");
  for (const dStr of paths) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", dStr);
    svg.append(path);
  }
  return svg;
}

export function cupPlaceholder(): SVGSVGElement {
  return svgIcon([
    "M5 9h11v6a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5V9z",
    "M16 10h2a2.5 2.5 0 0 1 0 5h-2",
    "M8 6c0-1 .8-1.6.8-2.6",
    "M12 6c0-1 .8-1.6.8-2.6",
    "M4 20h13",
  ]);
}

export function trayIcon(): SVGSVGElement {
  return svgIcon([
    "M3 13h18v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z",
    "M5 13l2-7h10l2 7",
  ]);
}

export type TileSize = "xs" | "sm" | "md" | "card" | "hero";

export function productSrc(
  image: string | undefined,
  size: TileSize,
  branch: string,
  opts?: { itemId?: string; orderId?: string; lineIndex?: number },
): string | null {
  if (!image) return null;
  if (image === "private" || image.includes(":")) {
    if (opts?.orderId !== undefined && opts.lineIndex !== undefined)
      return `/api/v1/staff/${branch}/counter/image/${opts.orderId}/${opts.lineIndex}/`;
    if (opts?.itemId)
      return `/api/v1/staff/${branch}/counter/photo/${opts.itemId}/`;
    return null;
  }
  const width = size === "card" || size === "hero" ? 320 : 160;
  return `/${branch === "demo" ? "demo" : "menu"}/media/${encodeURIComponent(image)}-${width}.webp`;
}

export function itemTile(
  image: string | undefined,
  alt: string,
  size: TileSize,
  branch: string,
  opts?: { itemId?: string; orderId?: string; lineIndex?: number },
): HTMLElement {
  const frame = el("span");
  frame.className = "item-tile";
  frame.dataset.size = size;
  if (image && !image.includes(":") && image !== "private")
    frame.dataset.photo = image;
  const src = productSrc(image, size, branch, opts);
  if (!src) {
    frame.classList.add("is-fallback");
    frame.append(cupPlaceholder());
    return frame;
  }
  const img = document.createElement("img");
  img.alt = alt;
  img.loading = size === "hero" ? "eager" : "lazy";
  img.decoding = "async";
  img.draggable = false;
  img.onerror = () => {
    frame.classList.add("is-fallback");
    frame.replaceChildren(cupPlaceholder());
  };
  img.src = src;
  frame.append(img);
  return frame;
}

export function stationLabel(station: string): string {
  return station === "kitchen" ? d.kitchenStation : d.barStation;
}

export function makeSplitter(
  orientation: "vertical" | "horizontal",
  label: string,
  onDrag: (deltaPx: number, startValue: number) => void,
  getStart: () => number,
  onReset: () => void,
  onEnd?: () => void,
): HTMLDivElement {
  const bar = el("div");
  bar.className = "splitter splitter-" + orientation;
  bar.setAttribute("role", "separator");
  bar.setAttribute("aria-orientation", orientation);
  bar.setAttribute("aria-label", label);
  bar.title = label;
  bar.tabIndex = 0;

  bar.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const startPos = orientation === "vertical" ? e.clientX : e.clientY;
    const startVal = getStart();
    bar.setPointerCapture(e.pointerId);
    bar.classList.add("is-dragging");
    document.body.classList.add("is-resizing-" + orientation);

    const move = (ev: PointerEvent) => {
      const pos = orientation === "vertical" ? ev.clientX : ev.clientY;
      onDrag(pos - startPos, startVal);
    };
    const stop = () => {
      bar.classList.remove("is-dragging");
      document.body.classList.remove("is-resizing-" + orientation);
      bar.removeEventListener("pointermove", move);
      bar.removeEventListener("pointerup", stop);
      bar.removeEventListener("pointercancel", stop);
      onEnd?.();
    };
    bar.addEventListener("pointermove", move);
    bar.addEventListener("pointerup", stop);
    bar.addEventListener("pointercancel", stop);
  });

  bar.addEventListener("dblclick", () => {
    onReset();
    onEnd?.();
  });

  bar.addEventListener("keydown", (e) => {
    const step = e.shiftKey ? 40 : 16;
    if (orientation === "vertical") {
      if (e.key === "ArrowLeft") onDrag(-step, getStart());
      else if (e.key === "ArrowRight") onDrag(step, getStart());
      else if (e.key === "Home" || e.key === "Enter") onReset();
      else return;
    } else {
      if (e.key === "ArrowUp") onDrag(-step, getStart());
      else if (e.key === "ArrowDown") onDrag(step, getStart());
      else if (e.key === "Home" || e.key === "Enter") onReset();
      else return;
    }
    e.preventDefault();
    onEnd?.();
  });

  return bar;
}

export type PrintableLine = {
  name: string;
  quantity: number;
  unit: number;
  size?: string;
  extras?: Record<string, number>;
  note?: string;
};

export type PrintableReceipt = {
  branch: string;
  heading: string;
  ref?: string;
  timestamp: string;
  customer?: string;
  phone?: string;
  status: "draft" | "unpaid" | "paid";
  lines: PrintableLine[];
  bill?: Bill;
  estimatedSubtotal?: number;
  template?: ReceiptTemplate | undefined;
  logoUrl?: string | null | undefined;
};

const DEFAULT_ORDER: ReceiptSection[] = [
  "logo",
  "brand",
  "info",
  "extra_top",
  "status",
  "meta",
  "items",
  "totals",
  "extra_bottom",
  "footer",
];

const FALLBACK_TEMPLATE: ReceiptTemplate = {
  paper: "80",
  fontSize: "md",
  lineSpacing: "normal",
  density: "normal",
  divider: "dashed",
  borderStyle: "none",
  align: "center",
  showLogo: true,
  logoWidth: 65,
  logoAlign: "center",
  logoMono: true,
  showBrand: true,
  brandText: "",
  brandSize: "lg",
  brandBold: true,
  showBranch: true,
  subtitle: "",
  address: "",
  phone: "",
  taxNumber: "",
  crNumber: "",
  showStatus: true,
  statusStyle: "box",
  draftLabel: d.draftReceipt,
  unpaidLabel: d.unpaidReceipt,
  paidLabel: d.paidReceipt,
  showOrderRef: true,
  showDate: true,
  showCustomer: true,
  showPhone: false,
  itemsStyle: "rows",
  showUnitPrice: false,
  showExtras: true,
  showNotes: true,
  itemBold: false,
  showSubtotal: true,
  showDiscount: true,
  showService: true,
  showTax: true,
  showZeroRows: true,
  totalStyle: "line",
  currencyLabel: ar.moneyOrder,
  extraHeaderBlocks: [],
  extraFooterBlocks: [],
  footerText: d.thankYou,
  showQrHint: false,
  qrHintText: "",
  showCutMark: false,
  order: DEFAULT_ORDER,
};

function fmtCur(n: number, cur: string) {
  return (
    (BigInt(n) / 100n).toString() +
    "." +
    String(n % 100).padStart(2, "0") +
    " " +
    (cur || ar.moneyOrder)
  );
}

const PAPER_KEY = "cafe.pos.paper";

export function printIcon(): SVGSVGElement {
  return svgIcon([
    "M6 9V3h12v6",
    "M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2",
    "M6 14h12v7H6z",
  ]);
}

export function openReceiptPrinter(
  hostDialog: HTMLDialogElement,
  data: PrintableReceipt,
) {
  const tpl: ReceiptTemplate = data.template ?? FALLBACK_TEMPLATE;
  const cur = tpl.currencyLabel || ar.moneyOrder;
  let paper = tpl.paper || "80";
  try {
    const saved = localStorage.getItem(PAPER_KEY);
    if (saved === "58" || saved === "80") paper = saved;
  } catch {
    // Ignore storage errors.
  }

  const head = el("header");
  head.className = "screen-only";
  const closeBtn = button(d.closeView, () => hostDialog.close());
  closeBtn.className = "ghost-btn";
  head.append(el("h2", d.receiptPreview), closeBtn);

  const controls = el("div");
  controls.className = "receipt-toolbar screen-only";
  const paperLabel = el("label", d.paperWidth);
  paperLabel.className = "paper-picker";
  const select = document.createElement("select");
  select.add(new Option(d.paper58, "58"));
  select.add(new Option(d.paper80, "80"));
  select.value = paper;
  paperLabel.append(select);
  controls.append(paperLabel);

  const sheet = el("article");
  sheet.className = [
    "thermal-sheet",
    `fs-${tpl.fontSize}`,
    `lh-${tpl.lineSpacing}`,
    `den-${tpl.density}`,
    `div-${tpl.divider}`,
    `brd-${tpl.borderStyle}`,
    `aln-${tpl.align}`,
  ].join(" ");
  sheet.dataset.paper = paper;
  select.onchange = () => {
    sheet.dataset.paper = select.value;
    try {
      localStorage.setItem(PAPER_KEY, select.value);
    } catch {
      // Ignore storage errors.
    }
  };

  function buildBlocks(blocks: ReceiptTemplate["extraHeaderBlocks"]) {
    const visible = blocks.filter((b) => b.text);
    if (!visible.length) return null;
    const wrap = el("div");
    wrap.className = "rp-sec rp-blocks";
    for (const b of visible) {
      const node = el("div", b.text);
      node.className = `rp-block aln-${b.align} sz-${b.size}${b.bold ? " is-bold" : ""}`;
      wrap.append(node);
    }
    return wrap;
  }

  function renderSection(key: ReceiptSection): HTMLElement | null {
    switch (key) {
      case "logo": {
        if (!tpl.showLogo || !data.logoUrl) return null;
        const wrap = el("div");
        wrap.className = `rp-logo aln-${tpl.logoAlign}`;
        const img = document.createElement("img");
        img.src = data.logoUrl;
        img.alt = "";
        img.style.width = tpl.logoWidth + "%";
        if (tpl.logoMono) img.className = "is-mono";
        img.onerror = () => wrap.remove();
        wrap.append(img);
        return wrap;
      }
      case "brand": {
        if (!tpl.showBrand && !tpl.showBranch && !tpl.subtitle) return null;
        const wrap = el("div");
        wrap.className = "rp-sec rp-brand";
        if (tpl.showBrand) {
          const title = el(
            "strong",
            tpl.brandText ||
              (window as Window & { cafeStationName?: string })
                .cafeStationName ||
              ar.brand,
          );
          title.className = `rp-brand-title sz-${tpl.brandSize} ${tpl.brandBold ? "is-bold" : "is-reg"}`;
          wrap.append(title);
        }
        if (tpl.showBranch && data.branch) {
          const b = el("span", data.branch);
          b.className = "rp-branch";
          wrap.append(b);
        }
        if (tpl.subtitle) {
          const s = el("span", tpl.subtitle);
          s.className = "rp-sub";
          wrap.append(s);
        }
        return wrap;
      }
      case "info": {
        if (!tpl.address && !tpl.phone && !tpl.taxNumber && !tpl.crNumber)
          return null;
        const wrap = el("div");
        wrap.className = "rp-sec rp-info";
        if (tpl.address) wrap.append(el("div", tpl.address));
        if (tpl.phone) {
          const ph = el("div", tpl.phone);
          ph.dir = "ltr";
          wrap.append(ph);
        }
        if (tpl.taxNumber)
          wrap.append(el("div", "الرقم الضريبي: " + tpl.taxNumber));
        if (tpl.crNumber)
          wrap.append(el("div", "السجل التجاري: " + tpl.crNumber));
        return wrap;
      }
      case "extra_top":
        return buildBlocks(tpl.extraHeaderBlocks);
      case "status": {
        const text =
          data.status === "paid"
            ? tpl.paidLabel
            : data.status === "unpaid"
              ? tpl.unpaidLabel
              : tpl.draftLabel;
        if (!tpl.showStatus || !text) return null;
        const node = el("div", text);
        node.className = `rp-status st-${tpl.statusStyle}${data.status === "paid" ? " is-paid" : ""}`;
        return node;
      }
      case "meta": {
        if (
          !tpl.showOrderRef &&
          !tpl.showDate &&
          !tpl.showCustomer &&
          !tpl.showPhone
        )
          return null;
        const wrap = el("div");
        wrap.className = "rp-sec rp-meta";
        if (tpl.showOrderRef) {
          const h = el(
            "b",
            data.heading + (data.ref ? " · #" + data.ref.slice(0, 8) : ""),
          );
          h.dir = "auto";
          wrap.append(h);
        }
        if (tpl.showDate) wrap.append(el("small", data.timestamp));
        if (tpl.showCustomer && data.customer)
          wrap.append(el("small", d.customerLabel + ": " + data.customer));
        if (tpl.showPhone && data.phone) {
          const ph = el("small", data.phone);
          ph.dir = "ltr";
          wrap.append(ph);
        }
        return wrap;
      }
      case "items": {
        const wrap = el("div");
        wrap.className = `rp-sec rp-items is-${tpl.itemsStyle}`;
        if (tpl.itemsStyle === "table") {
          const thead = el("div");
          thead.className = "rp-thead";
          thead.append(
            el("span", "الصنف"),
            el("span", "الكمية"),
            el("span", "السعر"),
          );
          wrap.append(thead);
        }
        for (const l of data.lines) {
          const item = el("div");
          item.className = "rp-item";
          if (tpl.itemsStyle === "table") {
            const row = el("div");
            row.className = "rp-trow";
            const nm = el("span", l.name);
            if (tpl.itemBold) nm.className = "is-bold";
            const qt = el("span", String(l.quantity));
            qt.className = "rp-qty";
            row.append(nm, qt, el("b", fmtCur(l.unit * l.quantity, cur)));
            item.append(row);
          } else {
            const row = el("div");
            row.className = "rp-row";
            const nm = el("span", l.quantity + " × " + l.name);
            if (tpl.itemBold) nm.className = "is-bold";
            row.append(nm, el("b", fmtCur(l.unit * l.quantity, cur)));
            item.append(row);
          }
          if (tpl.showUnitPrice)
            item.append(el("small", fmtCur(l.unit, cur) + " × " + l.quantity));
          if (tpl.showExtras) {
            const details = [
              l.size ?? "",
              ...Object.entries(l.extras ?? {}).map(([k, n]) =>
                n > 1 ? n + " × " + k : k,
              ),
            ].filter(Boolean);
            if (details.length) item.append(el("small", details.join(" · ")));
          }
          if (tpl.showNotes && l.note)
            item.append(el("small", d.noteLabel + ": " + l.note));
          wrap.append(item);
        }
        return wrap;
      }
      case "totals": {
        const wrap = el("div");
        wrap.className = "rp-sec rp-totals";
        if (data.bill) {
          const rows: [string, number, boolean][] = [
            [d.subtotal, data.bill.subtotal, tpl.showSubtotal],
            [d.discount, data.bill.discount, tpl.showDiscount],
            [d.service, data.bill.service, tpl.showService],
            [d.tax, data.bill.tax, tpl.showTax],
          ];
          for (const [label, value, visible] of rows) {
            if (!visible || (!tpl.showZeroRows && value === 0)) continue;
            const r = el("div");
            r.className = "rp-total-row";
            r.append(el("span", label), el("b", fmtCur(value, cur)));
            wrap.append(r);
          }
          const grand = el("div");
          grand.className = `rp-grand tot-${tpl.totalStyle}`;
          grand.append(
            el("span", d.total),
            el("b", fmtCur(data.bill.total, cur)),
          );
          wrap.append(grand);
        } else if (typeof data.estimatedSubtotal === "number") {
          const grand = el("div");
          grand.className = `rp-grand tot-${tpl.totalStyle}`;
          grand.append(
            el("span", d.estimatedLabel),
            el("b", fmtCur(data.estimatedSubtotal, cur)),
          );
          wrap.append(grand);
        }
        return wrap;
      }
      case "extra_bottom":
        return buildBlocks(tpl.extraFooterBlocks);
      case "footer": {
        if (!tpl.footerText && !tpl.showQrHint && !tpl.showCutMark) return null;
        const foot = el("footer");
        foot.className = "rp-footer";
        if (tpl.footerText) foot.append(el("div", tpl.footerText));
        if (tpl.showQrHint && tpl.qrHintText) {
          const q = el("small", tpl.qrHintText);
          q.className = "rp-qr-hint";
          foot.append(q);
        }
        if (tpl.showCutMark) {
          const cut = el("div", "✂ ─── قص الإيصال ───");
          cut.className = "rp-cut";
          foot.append(cut);
        }
        return foot;
      }
    }
  }

  for (const key of tpl.order) {
    const section = renderSection(key);
    if (section) sheet.append(section);
  }

  const actionsBar = el("div");
  actionsBar.className = "dialog-actions screen-only";
  const printBtn = button(d.printNow, () => window.print(), true);
  printBtn.prepend(printIcon());
  actionsBar.append(printBtn);

  hostDialog.replaceChildren(head, controls, sheet, actionsBar);
  hostDialog.setAttribute("aria-label", d.receiptPreview);
  if (!hostDialog.open) hostDialog.showModal();
  hostDialog.scrollTop = 0;
}
