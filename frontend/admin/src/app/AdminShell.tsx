import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ManagementGrant, PlaceSetup } from "@cafe/contracts";
import { f } from "../features/floor/ar.js";
import { m } from "../features/catalog/ar.js";
import { r as receiptText } from "../features/printing/ar.js";
import {
  webText as web,
  ar as t,
  stationName,
  teamText as group,
} from "./ar.js";
import "./admin-shell.css";
import { Hybrid } from "./Hybrid.js";
import { Backups } from "./Backups.js";

export type AdminPage =
  | "overview"
  | "branches"
  | "catalog"
  | "floor"
  | "receipt"
  | "team"
  | "supplies"
  | "campaigns"
  | "partners"
  | "payroll";

type Props = {
  page: AdminPage;
  place: PlaceSetup;
  grants: ManagementGrant[];
  scope: string;
  branchId?: string | undefined;
  frozen: boolean;
  onNavigate: (next: AdminPage) => void;
  onScopeChange: (id: string) => void;
  onBranchChange: (id: string) => void;
  onCreateBranch: () => void;
  onOperations: (() => void) | null;
  onLogout: () => void;
  children: ReactNode;
};

const NAV_ICONS: Record<AdminPage, ReactNode> = {
  overview: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M3 3h7v8H3zM14 3h7v5h-7zM3 15h7v6H3zM14 12h7v9h-7z" />
    </svg>
  ),
  branches: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 10h16V5H4zM6 10v10h12V10m-8 10v-6h4v6" />
    </svg>
  ),
  catalog: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 6h16M4 12h16M4 18h10" />
    </svg>
  ),
  floor: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <rect x="3" y="4" width="7" height="7" rx="1.5" />
      <rect x="14" y="4" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="6" rx="1.5" />
      <rect x="14" y="14" width="7" height="6" rx="1.5" />
    </svg>
  ),
  receipt: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 3h14v18l-4-2-3 2-3-2-4 2zM9 8h6m-6 4h6" />
    </svg>
  ),
  supplies: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="m3 7 9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5v4" />
    </svg>
  ),
  campaigns: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M3 9h5l11-5v16L8 15H3zM8 9v6l2 6H6l-2-6m17-5v4" />
    </svg>
  ),
  partners: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M3 20V9m6 11V4m6 16v-6m6 6H2M14 5h7v6m0-6-8 8" />
    </svg>
  ),
  payroll: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M5 3h14v18l-3-2-4 2-4-2-3 2zM9 8h6M9 12h3m3 0h.1" />
    </svg>
  ),
  team: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20a6.5 6.5 0 0 1 13 0" />
      <circle cx="17.5" cy="9" r="2.5" />
      <path d="M18 14a4.5 4.5 0 0 1 3.5 4.4V20" />
    </svg>
  ),
};

const financePages = ["partners", "supplies", "campaigns"] as const;
export type FinancePage = (typeof financePages)[number];
export function isFinance(page: AdminPage): page is FinancePage {
  return financePages.some((id) => id === page);
}

export function AdminShell({
  page,
  place,
  grants,
  scope,
  branchId,
  frozen,
  onNavigate,
  onScopeChange,
  onBranchChange,
  onCreateBranch,
  onOperations,
  onLogout,
  children,
}: Props) {
  const hasBranch = Boolean(branchId);
  const counts = new Map<string, number>();
  for (const b of place.branches)
    counts.set(b.name, (counts.get(b.name) ?? 0) + 1);
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const lastSection = useRef<FinancePage>("partners");
  useEffect(() => {
    if (isFinance(page)) lastSection.current = page;
    menu.current?.hidePopover();
  }, [page, branchId, scope]);
  function position() {
    const panel = menu.current,
      anchor = trigger.current;
    if (!panel || !anchor || !panel.matches(":popover-open")) return;
    const rect = anchor.getBoundingClientRect();
    panel.style.left =
      Math.max(
        8,
        Math.min(
          rect.right - panel.offsetWidth,
          innerWidth - panel.offsetWidth - 8,
        ),
      ) + "px";
    const bottom =
      anchor.closest("header")?.getBoundingClientRect().bottom ?? rect.bottom;
    panel.style.top = bottom + 6 + "px";
    panel.style.maxHeight = Math.max(60, innerHeight - bottom - 14) + "px";
  }
  useEffect(() => {
    window.addEventListener("resize", position);
    return () => window.removeEventListener("resize", position);
  }, []);
  const items: { id: AdminPage; label: string; disabled: boolean }[] = [
    {
      id: "overview",
      label: t.overview,
      disabled: frozen || !place.branches.length,
    },
    { id: "branches", label: t.openBranch, disabled: frozen },
    { id: "catalog", label: m.menu, disabled: frozen || !hasBranch },
    { id: "floor", label: f.title, disabled: frozen || !hasBranch },
    { id: "receipt", label: receiptText.nav, disabled: frozen || !hasBranch },
    ...(place.owner
      ? [
          {
            id: "team" as AdminPage,
            label: group.title,
            disabled: frozen || !hasBranch,
          },
          {
            id: "partners" as AdminPage,
            label: group.finance,
            disabled: frozen || !hasBranch,
          },
          {
            id: "payroll" as AdminPage,
            label: group.payroll,
            disabled: frozen || !hasBranch,
          },
        ]
      : []),
  ];

  const shortcuts = items.flatMap((item) =>
    item.id === "partners"
      ? financePages.map((id) => ({ ...item, id, label: group[id] }))
      : [item],
  );
  const online = document.documentElement.dataset.owner === "true";
  const quick = useRef<HTMLDialogElement>(null);
  const [query, filter] = useState("");
  useEffect(() => {
    if (!online) return;
    function keys(e: KeyboardEvent) {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        quick.current?.showModal();
      }
    }
    document.addEventListener("keydown", keys);
    return () => document.removeEventListener("keydown", keys);
  }, [online]);
  return (
    <div
      className="adm-shell"
      data-owner={place.owner}
      data-grant={scope}
      data-station-scope={scope + "/" + (branchId ?? "")}
      data-station-branch={place.branches.find((b) => b.id === branchId)?.name}
    >
      <header className="adm-topbar screen-only">
        <div className="adm-topbar-start">
          {!("cafeNavigation" in window) && (
            <div className="adm-brand">
              <span className="adm-brand-mark" aria-hidden="true">
                {stationName ? (
                  <img width="34" height="34" src="/station-logo.png" alt="" />
                ) : (
                  <svg viewBox="0 0 28 28">
                    <path d="M5 11h14v7a6 6 0 0 1-6 6h-2a6 6 0 0 1-6-6v-7z" />
                    <path d="M19 12.5h2.5a3 3 0 0 1 0 6H19" />
                    <path d="M9.5 7.5c0-1.4 1.2-2 1.2-3.5" />
                    <path d="M14.5 7.5c0-1.4 1.2-2 1.2-3.5" />
                  </svg>
                )}
              </span>
              <span className="adm-brand-text">
                <strong>{stationName || place.name || t.brand}</strong>
                <small>{place.owner ? t.owner : t.manager}</small>
              </span>
            </div>
          )}
          <nav className="adm-dock" aria-label={t.title}>
            {items.map((item) => (
              <button
                key={item.id}
                ref={item.id === "partners" ? trigger : undefined}
                popoverTarget={
                  item.id === "partners" ? "finance-pages" : undefined
                }
                data-page={item.id}
                title={item.label}
                aria-label={item.label}
                type="button"
                aria-current={
                  page === item.id ||
                  (item.id === "partners" && isFinance(page))
                    ? "page"
                    : undefined
                }
                disabled={item.disabled}
                onClick={(e) => {
                  if (item.id !== "partners") {
                    onNavigate(item.id);
                    return;
                  }
                  // The Windows host replays its history with button.click().
                  if (!e.nativeEvent.isTrusted && "cafeNavigation" in window) {
                    e.preventDefault();
                    onNavigate(lastSection.current);
                  }
                }}
              >
                {NAV_ICONS[item.id]}
                <span>{item.label}</span>
                {item.id === "partners" && (
                  <i className="finance-arrow" aria-hidden="true" />
                )}
              </button>
            ))}
          </nav>
          {place.owner && (
            <div
              id="finance-pages"
              ref={menu}
              popover="auto"
              className="finance-pages"
              role="group"
              aria-label={group.finance}
              onToggle={(e) => {
                if (e.currentTarget.matches(":popover-open")) {
                  position();
                  const target =
                    e.currentTarget.querySelector<HTMLButtonElement>(
                      "button[aria-current]",
                    ) ?? e.currentTarget.querySelector("button");
                  target?.focus({ preventScroll: true });
                }
              }}
              onKeyDown={(e) => {
                if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key))
                  return;
                e.preventDefault();
                const all = Array.from(
                  e.currentTarget.querySelectorAll("button"),
                );
                const i = all.findIndex((b) => b === document.activeElement);
                all[
                  e.key === "Home"
                    ? 0
                    : e.key === "End"
                      ? all.length - 1
                      : (i + (e.key === "ArrowUp" ? -1 : 1) + all.length) %
                        all.length
                ]?.focus();
              }}
            >
              {financePages.map((id) => (
                <button
                  type="button"
                  key={id}
                  disabled={frozen || !hasBranch}
                  aria-current={page === id ? "page" : undefined}
                  onClick={() => {
                    menu.current?.hidePopover();
                    trigger.current?.focus({ preventScroll: true });
                    onNavigate(id);
                  }}
                >
                  {NAV_ICONS[id]}
                  {group[id]}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="adm-topbar-end">
          {online && (
            <button
              className="adm-logout fast-key"
              title={web.quick + " · Ctrl K"}
              aria-label={web.quick}
              onClick={() => quick.current?.showModal()}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="10" cy="10" r="7" />
                <path d="m15 15 6 6" />
              </svg>
              <kbd>Ctrl K</kbd>
            </button>
          )}
          {grants.length > 1 && (
            <select
              className="adm-select"
              aria-label={t.scope}
              disabled={frozen}
              value={scope}
              onChange={(e) => onScopeChange(e.target.value)}
            >
              {grants.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name} · {g.owner ? t.owner : t.manager}
                </option>
              ))}
            </select>
          )}

          <select
            className="adm-select adm-branch-select"
            aria-label={t.branches}
            disabled={frozen}
            value={branchId ?? "__new__"}
            onChange={(e) => {
              if (e.target.value === "__new__") onCreateBranch();
              else onBranchChange(e.target.value);
            }}
          >
            {place.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
                {(counts.get(b.name) ?? 0) > 1 ? ` · ${b.id?.slice(0, 6)}` : ""}
              </option>
            ))}
            {place.owner &&
              (place.plan !== "standard" || place.branches.length === 0) && (
                <option value="__new__">＋ {t.create}</option>
              )}
          </select>

          {onOperations && (
            <button
              type="button"
              className="adm-logout adm-operations"
              disabled={frozen}
              onClick={onOperations}
            >
              {t.operations}
            </button>
          )}
          <button
            type="button"
            className="adm-logout"
            disabled={frozen}
            onClick={onLogout}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M9 4H4v16h5m-1-8h13m-5-5 5 5-5 5" />
            </svg>
            <span>{t.logout}</span>
          </button>
        </div>
      </header>

      {online && (
        <dialog
          ref={quick}
          className="fast-pages"
          aria-label={web.quick}
          onClose={() => filter("")}
        >
          <form method="dialog">
            <input
              type="search"
              aria-label={web.quick}
              placeholder={web.quick}
              value={query}
              onChange={(e) => filter(e.target.value)}
            />
            {shortcuts
              .filter((i) => i.label.includes(query.trim()))
              .map((i) => (
                <button
                  key={i.id}
                  disabled={i.disabled}
                  onClick={() => onNavigate(i.id)}
                >
                  {NAV_ICONS[i.id]}
                  {i.label}
                </button>
              ))}
            <button>{web.close}</button>
          </form>
        </dialog>
      )}
      {place.owner && !online && (
        <Hybrid grant={scope} key={"hybrid" + scope} />
      )}
      {place.owner && <Backups grant={scope} key={scope} />}
      <div className="adm-content" data-page={page}>
        {children}
      </div>
    </div>
  );
}
