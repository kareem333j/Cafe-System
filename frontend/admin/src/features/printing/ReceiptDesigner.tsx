import { last, usePosition } from "../../app/position.js";
import { useEffect, useRef, useState } from "react";
import type {
  ReceiptBlockAlign,
  ReceiptSection,
  ReceiptSettingsPayload,
  ReceiptTemplate,
  ReceiptTextBlock,
  ReceiptTextSize,
} from "@cafe/contracts";
import { Failure, request } from "../tenancy/api.js";
import { r } from "./ar.js";
import { applyPreset, DEFAULT_TEMPLATE, type PresetKey } from "./presets.js";
import { ReceiptPaper } from "./ReceiptPaper.js";
import "./receipt.css";

type Props = {
  grantId: string;
  branchId: string;
  branchName: string;
  tenantName: string;
  back: () => void;
  denied: () => void;
};

type Tab = "identity" | "blocks" | "items" | "layout";

const SECTION_LABELS: Record<ReceiptSection, string> = {
  logo: r.secLogo,
  brand: r.secBrand,
  info: r.secInfo,
  extra_top: r.secExtraTop,
  status: r.secStatus,
  meta: r.secMeta,
  items: r.secItems,
  totals: r.secTotals,
  extra_bottom: r.secExtraBottom,
  footer: r.secFooter,
};

function csrf() {
  return document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "";
}

export function ReceiptDesigner({
  grantId,
  branchId,
  branchName,
  tenantName,
  back,
  denied,
}: Props) {
  const path = `${grantId}/receipt/${branchId}`;
  const logoEndpoint = `/api/v1/management/${grantId}/receipt/${branchId}/logo/`;

  const [tab, setTab] = useState<Tab>(
    last.tab === "blocks" || last.tab === "items" || last.tab === "layout"
      ? last.tab
      : "identity",
  );
  usePosition({ tab });
  const [template, setTemplate] = useState<ReceiptTemplate>(DEFAULT_TEMPLATE);
  const [version, setVersion] = useState(0);
  const [hasLogo, setHasLogo] = useState(false);
  const [logoTick, setLogoTick] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [isError, setIsError] = useState(false);
  const [previewState, setPreviewState] = useState<"draft" | "unpaid" | "paid">(
    "paid",
  );
  const fileRef = useRef<HTMLInputElement>(null);

  async function load() {
    setLoading(true);
    setMsg("");
    setIsError(false);
    try {
      const data = await request<ReceiptSettingsPayload>(path);
      setTemplate(data.template);
      setVersion(data.version);
      setHasLogo(data.hasLogo);
      setLogoTick((x) => x + 1);
      setDirty(false);
    } catch (e) {
      if (e instanceof Failure && e.status === 403) {
        denied();
        return;
      }
      setIsError(true);
      setMsg(r.loadError);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [grantId, branchId]);

  function patch(changes: Partial<ReceiptTemplate>) {
    setTemplate((prev) => ({ ...prev, ...changes }));
    setDirty(true);
    setMsg("");
    setIsError(false);
  }

  async function save() {
    setSaving(true);
    setMsg("");
    setIsError(false);
    try {
      const result = await request<{
        version: number;
        template: ReceiptTemplate;
      }>(path, { version, template }, crypto.randomUUID());
      setVersion(result.version);
      setTemplate(result.template);
      setDirty(false);
      setMsg(r.saved);
    } catch (e) {
      if (e instanceof Failure && e.status === 403) {
        denied();
        return;
      }
      setIsError(true);
      setMsg(
        e instanceof Failure && e.status === 409 ? r.conflict : r.saveError,
      );
    } finally {
      setSaving(false);
    }
  }

  async function uploadLogo(file: File) {
    setSaving(true);
    setMsg("");
    setIsError(false);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(logoEndpoint, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-CSRFToken": csrf(),
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: form,
      });
      if (res.status === 403) {
        denied();
        return;
      }
      if (!res.ok) throw new Error("upload");
      const data = (await res.json()) as { hasLogo: boolean; version: number };
      setHasLogo(data.hasLogo);
      setVersion(data.version);
      setLogoTick((x) => x + 1);
      setMsg(r.logoUploaded);
    } catch {
      setIsError(true);
      setMsg(r.logoError);
    } finally {
      setSaving(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function removeLogo() {
    setSaving(true);
    setMsg("");
    setIsError(false);
    try {
      const res = await fetch(logoEndpoint, {
        method: "DELETE",
        credentials: "same-origin",
        headers: {
          "X-CSRFToken": csrf(),
          "Idempotency-Key": crypto.randomUUID(),
        },
      });
      if (res.status === 403) {
        denied();
        return;
      }
      if (!res.ok) throw new Error("delete");
      const data = (await res.json()) as { hasLogo: boolean; version: number };
      setHasLogo(data.hasLogo);
      setVersion(data.version);
      setLogoTick((x) => x + 1);
      setMsg(r.logoRemoved);
    } catch {
      setIsError(true);
      setMsg(r.saveError);
    } finally {
      setSaving(false);
    }
  }

  function moveSection(index: number, delta: -1 | 1) {
    const next = [...template.order];
    const target = index + delta;
    if (target < 0 || target >= next.length) return;
    const item = next[index]!;
    next[index] = next[target]!;
    next[target] = item;
    patch({ order: next });
  }

  function renderBlockList(
    field: "extraHeaderBlocks" | "extraFooterBlocks",
    title: string,
    limit: number,
  ) {
    const blocks = template[field];
    const updateBlock = (id: string, changes: Partial<ReceiptTextBlock>) => {
      patch({
        [field]: blocks.map((b) => (b.id === id ? { ...b, ...changes } : b)),
      });
    };
    const moveBlock = (idx: number, delta: -1 | 1) => {
      const next = [...blocks];
      const target = idx + delta;
      if (target < 0 || target >= next.length) return;
      const item = next[idx]!;
      next[idx] = next[target]!;
      next[target] = item;
      patch({ [field]: next });
    };
    const addBlock = () => {
      if (blocks.length >= limit) return;
      patch({
        [field]: [
          ...blocks,
          {
            id: crypto.randomUUID().slice(0, 8),
            text: "",
            align: "center",
            bold: false,
            size: "sm",
          },
        ],
      });
    };
    const removeBlock = (id: string) => {
      patch({ [field]: blocks.filter((b) => b.id !== id) });
    };

    return (
      <section className="rd-card">
        <div className="rd-card-head">
          <h3>{title}</h3>
          <button
            type="button"
            className="rd-mini-btn"
            disabled={blocks.length >= limit}
            onClick={addBlock}
          >
            {r.addBlock}
          </button>
        </div>
        {blocks.length >= limit && <p className="rd-hint">{r.blockLimit}</p>}
        <div className="rd-blocks">
          {blocks.map((b, i) => (
            <div key={b.id} className="rd-block-editor">
              <div className="rd-word-bar">
                <button
                  type="button"
                  aria-pressed={b.bold}
                  className="rd-tool-btn"
                  title={r.bold}
                  onClick={() => updateBlock(b.id, { bold: !b.bold })}
                >
                  <b>B</b>
                </button>
                <div className="rd-seg">
                  {(["sm", "md", "lg"] as ReceiptTextSize[]).map((sz) => (
                    <button
                      type="button"
                      key={sz}
                      aria-pressed={b.size === sz}
                      onClick={() => updateBlock(b.id, { size: sz })}
                    >
                      {sz === "sm" ? "S" : sz === "md" ? "M" : "L"}
                    </button>
                  ))}
                </div>
                <div className="rd-seg">
                  {(["right", "center", "left"] as ReceiptBlockAlign[]).map(
                    (al) => (
                      <button
                        type="button"
                        key={al}
                        aria-pressed={b.align === al}
                        onClick={() => updateBlock(b.id, { align: al })}
                      >
                        {al === "right"
                          ? r.alignRight
                          : al === "center"
                            ? r.alignCenter
                            : r.alignLeft}
                      </button>
                    ),
                  )}
                </div>
                <div className="rd-block-ops">
                  <button
                    type="button"
                    className="rd-tool-btn"
                    aria-label={r.moveUp}
                    disabled={i === 0}
                    onClick={() => moveBlock(i, -1)}
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    className="rd-tool-btn"
                    aria-label={r.moveDown}
                    disabled={i === blocks.length - 1}
                    onClick={() => moveBlock(i, 1)}
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="rd-tool-btn is-danger"
                    aria-label={r.remove}
                    onClick={() => removeBlock(b.id)}
                  >
                    ×
                  </button>
                </div>
              </div>
              <textarea
                rows={2}
                maxLength={200}
                placeholder={r.blockPlaceholder}
                value={b.text}
                onChange={(e) => updateBlock(b.id, { text: e.target.value })}
              />
            </div>
          ))}
        </div>
      </section>
    );
  }

  const logoUrl = hasLogo ? `${logoEndpoint}?v=${logoTick}` : null;

  return (
    <div className="rd-studio">
      <header className="rd-topbar screen-only">
        <div className="rd-topbar-title">
          <button
            type="button"
            className="rd-back-btn"
            onClick={() => {
              if (!dirty || window.confirm(r.unsaved + "؟")) back();
            }}
          >
            → {r.back}
          </button>
          <div>
            <h1>
              {r.title} <span className="rd-branch-chip">{branchName}</span>
            </h1>
            <p>{r.subtitle}</p>
          </div>
        </div>
        <div className="rd-topbar-actions">
          {dirty && <span className="rd-dirty-pill">{r.unsaved}</span>}
          <button
            type="button"
            onClick={() => window.print()}
            disabled={loading}
          >
            {r.testPrint}
          </button>
          <button
            type="button"
            className="primary"
            disabled={loading || saving || !dirty}
            onClick={() => void save()}
          >
            {saving ? r.saving : r.save}
          </button>
        </div>
      </header>

      <div className="rd-preset-bar screen-only">
        <div className="rd-preset-group">
          <span className="rd-bar-label">{r.presets}:</span>
          {(
            [
              ["classic", r.presetClassic],
              ["compact", r.presetCompact],
              ["framed", r.presetFramed],
              ["tax", r.presetTax],
            ] as [PresetKey, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => patch(applyPreset(template, key))}
            >
              {label}
            </button>
          ))}
          <button
            type="button"
            className="rd-ghost"
            onClick={() =>
              patch({ ...DEFAULT_TEMPLATE, address: template.address })
            }
          >
            {r.resetDefault}
          </button>
        </div>
        <div className="rd-preset-group">
          <span className="rd-bar-label">{r.previewState}:</span>
          <div className="rd-seg">
            {(
              [
                ["draft", r.stateDraft],
                ["unpaid", r.stateUnpaid],
                ["paid", r.statePaid],
              ] as const
            ).map(([st, label]) => (
              <button
                key={st}
                type="button"
                aria-pressed={previewState === st}
                onClick={() => setPreviewState(st)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="rd-seg">
            <button
              type="button"
              aria-pressed={template.paper === "80"}
              onClick={() => patch({ paper: "80" })}
            >
              {r.paper80}
            </button>
            <button
              type="button"
              aria-pressed={template.paper === "58"}
              onClick={() => patch({ paper: "58" })}
            >
              {r.paper58}
            </button>
          </div>
        </div>
      </div>

      {msg && (
        <div
          role="status"
          className={`rd-banner screen-only ${isError ? "is-error" : "is-ok"}`}
        >
          <span>{msg}</span>
          {isError && (
            <button type="button" onClick={() => void load()}>
              {r.reload}
            </button>
          )}
        </div>
      )}

      <div className="rd-body">
        <aside className="rd-inspector screen-only">
          <nav className="rd-tabs">
            {(
              [
                ["identity", r.tabIdentity],
                ["blocks", r.tabBlocks],
                ["items", r.tabItems],
                ["layout", r.tabLayout],
              ] as [Tab, string][]
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                aria-pressed={tab === k}
                onClick={() => setTab(k)}
              >
                {label}
              </button>
            ))}
          </nav>

          {loading ? (
            <p className="rd-loading">…</p>
          ) : (
            <div className="rd-tab-content">
              {tab === "identity" && (
                <>
                  <section className="rd-card">
                    <h3>{r.logoSection}</h3>
                    <div className="rd-logo-box">
                      {logoUrl ? (
                        <img
                          src={logoUrl}
                          alt=""
                          className={template.logoMono ? "is-mono" : undefined}
                        />
                      ) : (
                        <span className="rd-no-logo">{r.logoSection}</span>
                      )}
                      <div className="rd-logo-actions">
                        <input
                          ref={fileRef}
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          hidden
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) void uploadLogo(f);
                          }}
                        />
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => fileRef.current?.click()}
                        >
                          {hasLogo ? r.replaceLogo : r.uploadLogo}
                        </button>
                        {hasLogo && (
                          <button
                            type="button"
                            className="is-danger"
                            disabled={saving}
                            onClick={() => void removeLogo()}
                          >
                            {r.removeLogo}
                          </button>
                        )}
                      </div>
                    </div>
                    <p className="rd-hint">{r.logoHint}</p>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.showLogo}
                        onChange={(e) => patch({ showLogo: e.target.checked })}
                      />
                      {r.showLogo}
                    </label>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.logoMono}
                        onChange={(e) => patch({ logoMono: e.target.checked })}
                      />
                      {r.logoMono}
                    </label>
                    <label className="rd-field">
                      {r.logoWidth}: <b>{template.logoWidth}%</b>
                      <input
                        type="range"
                        min={25}
                        max={100}
                        step={5}
                        value={template.logoWidth}
                        onChange={(e) =>
                          patch({ logoWidth: Number(e.target.value) })
                        }
                      />
                    </label>
                    <div className="rd-field-row">
                      <span>{r.logoAlign}</span>
                      <div className="rd-seg">
                        {(
                          ["right", "center", "left"] as ReceiptBlockAlign[]
                        ).map((al) => (
                          <button
                            key={al}
                            type="button"
                            aria-pressed={template.logoAlign === al}
                            onClick={() => patch({ logoAlign: al })}
                          >
                            {al === "right"
                              ? r.alignRight
                              : al === "center"
                                ? r.alignCenter
                                : r.alignLeft}
                          </button>
                        ))}
                      </div>
                    </div>
                  </section>

                  <section className="rd-card">
                    <h3>{r.secBrand}</h3>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.showBrand}
                        onChange={(e) => patch({ showBrand: e.target.checked })}
                      />
                      {r.showBrand}
                    </label>
                    <label className="rd-field">
                      {r.brandText}
                      <input
                        type="text"
                        maxLength={80}
                        placeholder={r.brandTextHint}
                        value={template.brandText}
                        onChange={(e) => patch({ brandText: e.target.value })}
                      />
                    </label>
                    <div className="rd-field-row">
                      <span>{r.brandSize}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["md", r.sizeMd],
                            ["lg", r.sizeLg],
                            ["xl", r.sizeXl],
                          ] as const
                        ).map(([sz, label]) => (
                          <button
                            key={sz}
                            type="button"
                            aria-pressed={template.brandSize === sz}
                            onClick={() => patch({ brandSize: sz })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.brandBold}
                        onChange={(e) => patch({ brandBold: e.target.checked })}
                      />
                      {r.brandBold}
                    </label>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.showBranch}
                        onChange={(e) =>
                          patch({ showBranch: e.target.checked })
                        }
                      />
                      {r.showBranch}
                    </label>
                    <label className="rd-field">
                      {r.subtitleField}
                      <input
                        type="text"
                        maxLength={120}
                        value={template.subtitle}
                        onChange={(e) => patch({ subtitle: e.target.value })}
                      />
                    </label>
                  </section>

                  <section className="rd-card">
                    <h3>{r.secInfo}</h3>
                    <label className="rd-field">
                      {r.address}
                      <input
                        type="text"
                        maxLength={200}
                        value={template.address}
                        onChange={(e) => patch({ address: e.target.value })}
                      />
                    </label>
                    <label className="rd-field">
                      {r.phone}
                      <input
                        type="text"
                        dir="ltr"
                        maxLength={40}
                        value={template.phone}
                        onChange={(e) => patch({ phone: e.target.value })}
                      />
                    </label>
                    <div className="rd-two">
                      <label className="rd-field">
                        {r.taxNumber}
                        <input
                          type="text"
                          dir="ltr"
                          maxLength={40}
                          value={template.taxNumber}
                          onChange={(e) => patch({ taxNumber: e.target.value })}
                        />
                      </label>
                      <label className="rd-field">
                        {r.crNumber}
                        <input
                          type="text"
                          dir="ltr"
                          maxLength={40}
                          value={template.crNumber}
                          onChange={(e) => patch({ crNumber: e.target.value })}
                        />
                      </label>
                    </div>
                  </section>
                </>
              )}

              {tab === "blocks" && (
                <>
                  {renderBlockList("extraHeaderBlocks", r.headerBlocks, 4)}
                  {renderBlockList("extraFooterBlocks", r.footerBlocks, 6)}

                  <section className="rd-card">
                    <h3>{r.secStatus}</h3>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.showStatus}
                        onChange={(e) =>
                          patch({ showStatus: e.target.checked })
                        }
                      />
                      {r.showStatus}
                    </label>
                    <div className="rd-field-row">
                      <span>{r.statusStyle}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["box", r.styleBox],
                            ["solid", r.styleSolid],
                            ["text", r.styleText],
                          ] as const
                        ).map(([st, label]) => (
                          <button
                            key={st}
                            type="button"
                            aria-pressed={template.statusStyle === st}
                            onClick={() => patch({ statusStyle: st })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <label className="rd-field">
                      {r.draftLabel}
                      <input
                        type="text"
                        maxLength={100}
                        value={template.draftLabel}
                        onChange={(e) => patch({ draftLabel: e.target.value })}
                      />
                    </label>
                    <label className="rd-field">
                      {r.unpaidLabel}
                      <input
                        type="text"
                        maxLength={100}
                        value={template.unpaidLabel}
                        onChange={(e) => patch({ unpaidLabel: e.target.value })}
                      />
                    </label>
                    <label className="rd-field">
                      {r.paidLabel}
                      <input
                        type="text"
                        maxLength={100}
                        value={template.paidLabel}
                        onChange={(e) => patch({ paidLabel: e.target.value })}
                      />
                    </label>
                  </section>

                  <section className="rd-card">
                    <h3>{r.secFooter}</h3>
                    <label className="rd-field">
                      {r.footerText}
                      <textarea
                        rows={2}
                        maxLength={220}
                        value={template.footerText}
                        onChange={(e) => patch({ footerText: e.target.value })}
                      />
                    </label>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.showQrHint}
                        onChange={(e) =>
                          patch({ showQrHint: e.target.checked })
                        }
                      />
                      {r.showQrHint}
                    </label>
                    {template.showQrHint && (
                      <label className="rd-field">
                        {r.qrHintText}
                        <input
                          type="text"
                          maxLength={120}
                          value={template.qrHintText}
                          onChange={(e) =>
                            patch({ qrHintText: e.target.value })
                          }
                        />
                      </label>
                    )}
                  </section>
                </>
              )}

              {tab === "items" && (
                <>
                  <section className="rd-card">
                    <h3>{r.secMeta}</h3>
                    {(
                      [
                        ["showOrderRef", r.showOrderRef],
                        ["showDate", r.showDate],
                        ["showCustomer", r.showCustomer],
                        ["showPhone", r.showPhone],
                      ] as const
                    ).map(([k, label]) => (
                      <label key={k} className="rd-check">
                        <input
                          type="checkbox"
                          checked={template[k]}
                          onChange={(e) => patch({ [k]: e.target.checked })}
                        />
                        {label}
                      </label>
                    ))}
                  </section>

                  <section className="rd-card">
                    <h3>{r.secItems}</h3>
                    <div className="rd-field-row">
                      <span>{r.itemsStyle}</span>
                      <div className="rd-seg">
                        <button
                          type="button"
                          aria-pressed={template.itemsStyle === "rows"}
                          onClick={() => patch({ itemsStyle: "rows" })}
                        >
                          {r.itemsRows}
                        </button>
                        <button
                          type="button"
                          aria-pressed={template.itemsStyle === "table"}
                          onClick={() => patch({ itemsStyle: "table" })}
                        >
                          {r.itemsTable}
                        </button>
                      </div>
                    </div>
                    {(
                      [
                        ["showUnitPrice", r.showUnitPrice],
                        ["showExtras", r.showExtras],
                        ["showNotes", r.showNotes],
                        ["itemBold", r.itemBold],
                      ] as const
                    ).map(([k, label]) => (
                      <label key={k} className="rd-check">
                        <input
                          type="checkbox"
                          checked={template[k]}
                          onChange={(e) => patch({ [k]: e.target.checked })}
                        />
                        {label}
                      </label>
                    ))}
                  </section>

                  <section className="rd-card">
                    <h3>{r.secTotals}</h3>
                    {(
                      [
                        ["showSubtotal", r.showSubtotal],
                        ["showDiscount", r.showDiscount],
                        ["showService", r.showService],
                        ["showTax", r.showTax],
                      ] as const
                    ).map(([k, label]) => (
                      <label key={k} className="rd-check">
                        <input
                          type="checkbox"
                          checked={template[k]}
                          onChange={(e) => patch({ [k]: e.target.checked })}
                        />
                        {label}
                      </label>
                    ))}
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={!template.showZeroRows}
                        onChange={(e) =>
                          patch({ showZeroRows: !e.target.checked })
                        }
                      />
                      {r.showZeroRows}
                    </label>
                    <div className="rd-field-row">
                      <span>{r.totalStyle}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["line", r.totalLine],
                            ["box", r.totalBox],
                            ["inverted", r.totalInverted],
                          ] as const
                        ).map(([st, label]) => (
                          <button
                            key={st}
                            type="button"
                            aria-pressed={template.totalStyle === st}
                            onClick={() => patch({ totalStyle: st })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <label className="rd-field">
                      {r.currencyLabel}
                      <input
                        type="text"
                        maxLength={12}
                        value={template.currencyLabel}
                        onChange={(e) =>
                          patch({ currencyLabel: e.target.value })
                        }
                      />
                    </label>
                  </section>
                </>
              )}

              {tab === "layout" && (
                <>
                  <section className="rd-card">
                    <h3>{r.tabLayout}</h3>
                    <div className="rd-field-row">
                      <span>{r.fontSize}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["sm", r.sizeSm],
                            ["md", r.sizeMd],
                            ["lg", r.sizeLg],
                          ] as const
                        ).map(([sz, label]) => (
                          <button
                            key={sz}
                            type="button"
                            aria-pressed={template.fontSize === sz}
                            onClick={() => patch({ fontSize: sz })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="rd-field-row">
                      <span>{r.lineSpacing}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["tight", r.spacingTight],
                            ["normal", r.spacingNormal],
                            ["airy", r.spacingAiry],
                          ] as const
                        ).map(([v, label]) => (
                          <button
                            key={v}
                            type="button"
                            aria-pressed={template.lineSpacing === v}
                            onClick={() => patch({ lineSpacing: v })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="rd-field-row">
                      <span>{r.density}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["compact", r.densityCompact],
                            ["normal", r.densityNormal],
                            ["spacious", r.densitySpacious],
                          ] as const
                        ).map(([v, label]) => (
                          <button
                            key={v}
                            type="button"
                            aria-pressed={template.density === v}
                            onClick={() => patch({ density: v })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="rd-field-row">
                      <span>{r.divider}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["dashed", r.divDashed],
                            ["solid", r.divSolid],
                            ["dotted", r.divDotted],
                            ["none", r.divNone],
                          ] as const
                        ).map(([v, label]) => (
                          <button
                            key={v}
                            type="button"
                            aria-pressed={template.divider === v}
                            onClick={() => patch({ divider: v })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="rd-field-row">
                      <span>{r.borderStyle}</span>
                      <div className="rd-seg">
                        {(
                          [
                            ["none", r.borderNone],
                            ["frame", r.borderFrame],
                            ["top_bottom", r.borderTopBottom],
                          ] as const
                        ).map(([v, label]) => (
                          <button
                            key={v}
                            type="button"
                            aria-pressed={template.borderStyle === v}
                            onClick={() => patch({ borderStyle: v })}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="rd-field-row">
                      <span>{r.align}</span>
                      <div className="rd-seg">
                        <button
                          type="button"
                          aria-pressed={template.align === "center"}
                          onClick={() => patch({ align: "center" })}
                        >
                          {r.alignCenter}
                        </button>
                        <button
                          type="button"
                          aria-pressed={template.align === "right"}
                          onClick={() => patch({ align: "right" })}
                        >
                          {r.alignRight}
                        </button>
                      </div>
                    </div>
                    <label className="rd-check">
                      <input
                        type="checkbox"
                        checked={template.showCutMark}
                        onChange={(e) =>
                          patch({ showCutMark: e.target.checked })
                        }
                      />
                      {r.showCutMark}
                    </label>
                  </section>

                  <section className="rd-card">
                    <h3>{r.orderTitle}</h3>
                    <p className="rd-hint">{r.orderHint}</p>
                    <ol className="rd-order-list">
                      {template.order.map((sec, i) => (
                        <li key={sec}>
                          <span className="rd-order-num">{i + 1}</span>
                          <span className="rd-order-name">
                            {SECTION_LABELS[sec]}
                          </span>
                          <div className="rd-order-ops">
                            <button
                              type="button"
                              aria-label={r.moveUp}
                              disabled={i === 0}
                              onClick={() => moveSection(i, -1)}
                            >
                              ↑
                            </button>
                            <button
                              type="button"
                              aria-label={r.moveDown}
                              disabled={i === template.order.length - 1}
                              onClick={() => moveSection(i, 1)}
                            >
                              ↓
                            </button>
                          </div>
                        </li>
                      ))}
                    </ol>
                  </section>
                </>
              )}
            </div>
          )}
        </aside>

        <main className="rd-canvas">
          <div className="rd-canvas-badge screen-only">
            {r.livePreviewLabel} ·{" "}
            {template.paper === "58" ? r.paper58 : r.paper80}
          </div>
          <div className="rd-desk">
            <ReceiptPaper
              template={template}
              brandName={tenantName}
              branchName={branchName}
              logoUrl={logoUrl}
              previewState={previewState}
            />
          </div>
        </main>
      </div>
    </div>
  );
}
