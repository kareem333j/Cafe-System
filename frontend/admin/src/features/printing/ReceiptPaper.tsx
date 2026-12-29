import type { ReceiptSection, ReceiptTemplate } from "@cafe/contracts";
import { r } from "./ar.js";

type Props = {
  template: ReceiptTemplate;
  brandName: string;
  branchName: string;
  logoUrl: string | null;
  previewState: "draft" | "unpaid" | "paid";
};

function fmt(minor: number, currency: string) {
  return (
    (BigInt(minor) / 100n).toString() +
    "." +
    String(minor % 100).padStart(2, "0") +
    " " +
    (currency || "ج.م")
  );
}

const SAMPLE_LINES = [
  {
    name: r.sampleItem1,
    qty: 2,
    unit: 8500,
    meta: r.sampleItem1Meta,
    note: r.sampleItem1Note,
  },
  {
    name: r.sampleItem2,
    qty: 1,
    unit: 4500,
    meta: r.sampleItem2Meta,
    note: "",
  },
];

const SAMPLE_BILL = {
  subtotal: 21500,
  discount: 2150,
  service: 1935,
  tax: 1064,
  total: 22349,
};

export function ReceiptPaper({
  template: t,
  brandName,
  branchName,
  logoUrl,
  previewState,
}: Props) {
  const cur = t.currencyLabel || "ج.م";
  const statusText =
    previewState === "paid"
      ? t.paidLabel
      : previewState === "unpaid"
        ? t.unpaidLabel
        : t.draftLabel;

  const classes = [
    "rd-paper",
    `paper-${t.paper}`,
    `fs-${t.fontSize}`,
    `lh-${t.lineSpacing}`,
    `den-${t.density}`,
    `div-${t.divider}`,
    `brd-${t.borderStyle}`,
    `aln-${t.align}`,
  ].join(" ");

  function renderSection(key: ReceiptSection) {
    switch (key) {
      case "logo":
        if (!t.showLogo || !logoUrl) return null;
        return (
          <div key={key} className={`rp-logo aln-${t.logoAlign}`}>
            <img
              src={logoUrl}
              alt=""
              style={{ width: `${t.logoWidth}%` }}
              className={t.logoMono ? "is-mono" : undefined}
            />
          </div>
        );
      case "brand":
        if (!t.showBrand && !t.showBranch && !t.subtitle) return null;
        return (
          <div key={key} className="rp-sec rp-brand">
            {t.showBrand && (
              <strong
                className={`rp-brand-title sz-${t.brandSize} ${t.brandBold ? "is-bold" : "is-reg"}`}
              >
                {t.brandText || brandName}
              </strong>
            )}
            {t.showBranch && branchName && (
              <span className="rp-branch">{branchName}</span>
            )}
            {t.subtitle && <span className="rp-sub">{t.subtitle}</span>}
          </div>
        );
      case "info":
        if (!t.address && !t.phone && !t.taxNumber && !t.crNumber) return null;
        return (
          <div key={key} className="rp-sec rp-info">
            {t.address && <div>{t.address}</div>}
            {t.phone && <div dir="ltr">{t.phone}</div>}
            {t.taxNumber && (
              <div>
                {r.taxNoPrefix}: <bdi>{t.taxNumber}</bdi>
              </div>
            )}
            {t.crNumber && (
              <div>
                {r.crNoPrefix}: <bdi>{t.crNumber}</bdi>
              </div>
            )}
          </div>
        );
      case "extra_top":
        if (!t.extraHeaderBlocks.some((b) => b.text)) return null;
        return (
          <div key={key} className="rp-sec rp-blocks">
            {t.extraHeaderBlocks
              .filter((b) => b.text)
              .map((b) => (
                <div
                  key={b.id}
                  className={`rp-block aln-${b.align} sz-${b.size} ${b.bold ? "is-bold" : ""}`}
                >
                  {b.text}
                </div>
              ))}
          </div>
        );
      case "status":
        if (!t.showStatus || !statusText) return null;
        return (
          <div
            key={key}
            className={`rp-status st-${t.statusStyle} ${previewState === "paid" ? "is-paid" : ""}`}
          >
            {statusText}
          </div>
        );
      case "meta":
        if (!t.showOrderRef && !t.showDate && !t.showCustomer && !t.showPhone)
          return null;
        return (
          <div key={key} className="rp-sec rp-meta">
            {t.showOrderRef && <b dir="auto">{r.sampleTable}</b>}
            {t.showDate && <small>{new Date().toLocaleString("ar-EG")}</small>}
            {t.showCustomer && (
              <small>
                {r.customer}: {r.sampleCustomer}
              </small>
            )}
            {t.showPhone && <small dir="ltr">{r.samplePhone}</small>}
          </div>
        );
      case "items":
        return (
          <div key={key} className={`rp-sec rp-items is-${t.itemsStyle}`}>
            {t.itemsStyle === "table" && (
              <div className="rp-thead">
                <span>{r.colItem}</span>
                <span>{r.colQty}</span>
                <span>{r.colPrice}</span>
              </div>
            )}
            {SAMPLE_LINES.map((line, i) => (
              <div key={i} className="rp-item">
                {t.itemsStyle === "table" ? (
                  <div className="rp-trow">
                    <span className={t.itemBold ? "is-bold" : undefined}>
                      {line.name}
                    </span>
                    <span className="rp-qty">{line.qty}</span>
                    <b>{fmt(line.unit * line.qty, cur)}</b>
                  </div>
                ) : (
                  <div className="rp-row">
                    <span className={t.itemBold ? "is-bold" : undefined}>
                      {line.qty} × {line.name}
                    </span>
                    <b>{fmt(line.unit * line.qty, cur)}</b>
                  </div>
                )}
                {t.showUnitPrice && (
                  <small>
                    {fmt(line.unit, cur)} × {line.qty}
                  </small>
                )}
                {t.showExtras && line.meta && <small>{line.meta}</small>}
                {t.showNotes && line.note && <small>{line.note}</small>}
              </div>
            ))}
          </div>
        );
      case "totals": {
        const rows: [string, number, boolean][] = [
          [r.subtotal, SAMPLE_BILL.subtotal, t.showSubtotal],
          [r.discount, SAMPLE_BILL.discount, t.showDiscount],
          [r.service, SAMPLE_BILL.service, t.showService],
          [r.tax, SAMPLE_BILL.tax, t.showTax],
        ];
        return (
          <div key={key} className="rp-sec rp-totals">
            {rows
              .filter(
                ([, value, visible]) =>
                  visible && (t.showZeroRows || value > 0),
              )
              .map(([label, value]) => (
                <div key={label} className="rp-total-row">
                  <span>{label}</span>
                  <b>{fmt(value, cur)}</b>
                </div>
              ))}
            <div className={`rp-grand tot-${t.totalStyle}`}>
              <span>{r.total}</span>
              <b>{fmt(SAMPLE_BILL.total, cur)}</b>
            </div>
          </div>
        );
      }
      case "extra_bottom":
        if (!t.extraFooterBlocks.some((b) => b.text)) return null;
        return (
          <div key={key} className="rp-sec rp-blocks">
            {t.extraFooterBlocks
              .filter((b) => b.text)
              .map((b) => (
                <div
                  key={b.id}
                  className={`rp-block aln-${b.align} sz-${b.size} ${b.bold ? "is-bold" : ""}`}
                >
                  {b.text}
                </div>
              ))}
          </div>
        );
      case "footer":
        if (!t.footerText && !t.showQrHint && !t.showCutMark) return null;
        return (
          <footer key={key} className="rp-footer">
            {t.footerText && <div>{t.footerText}</div>}
            {t.showQrHint && t.qrHintText && (
              <small className="rp-qr-hint">{t.qrHintText}</small>
            )}
            {t.showCutMark && <div className="rp-cut">{r.cutLine}</div>}
          </footer>
        );
    }
  }

  return (
    <article className={classes}>
      {t.order.map((section) => renderSection(section))}
    </article>
  );
}
