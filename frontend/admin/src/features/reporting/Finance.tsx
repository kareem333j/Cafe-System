import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { breakdown, type FinanceBook, type Expense } from "@cafe/contracts";
import { last, usePosition } from "../../app/position.js";
import { Failure, request } from "../tenancy/api.js";
import type { FinancePage } from "../../app/AdminShell.js";
import { t, money } from "./ar.js";
import { Summary, Report } from "./Report.js";
import "./finance.css";
const Partners = lazy(() =>
  import("./Partners.js").then((m) => ({ default: m.Partners })),
);
const Expenses = lazy(() =>
  import("./Expenses.js").then((m) => ({ default: m.Expenses })),
);
const sections: Record<FinancePage, Expense[]> = {
  partners: [],
  supplies: ["purchase", "loss"],
  campaigns: ["ad", "renewal"],
};
function error(e: unknown) {
  if (!(e instanceof Failure)) return t.fail;
  switch (e.status) {
    case 409:
      return t.conflict;
    case 429:
      return t.limit;
    case 422:
      return t.invalid;
    default:
      return t.denied;
  }
}
export default function Finance({
  path,
  company,
  section,
  open,
}: {
  path: string;
  company: string;
  section?: FinancePage;
  open?: (period: string) => void;
}) {
  const compact = !section,
    pages = section ? sections[section] : [];
  const [book, set] = useState<FinanceBook>(),
    [period, month] = useState(last.financeMonth || "current"),
    [tab, select] = useState(
      pages.find((p) => p === last.financePage) ??
        pages[0] ??
        ("partners" as const),
    ),
    [preview, view] = useState(false),
    [busy, wait] = useState(true),
    [message, tell] = useState(""),
    [retry, refresh] = useState(0);
  const pending = useRef<{ body: string; key: string } | undefined>(undefined),
    locked = useRef(false);
  usePosition({ financeMonth: period, financePage: tab });
  useEffect(() => {
    let active = true;
    wait(true);
    tell("");
    void request<FinanceBook>(
      path +
        "/" +
        period +
        (compact || section === "partners" ? "/summary" : ""),
    )
      .then((data) => {
        if (active) set(data);
      })
      .catch((e) => {
        if (active) tell(error(e));
      })
      .finally(() => {
        if (active) wait(false);
      });
    return () => {
      active = false;
    };
  }, [path, period, retry, compact, section]);
  const sheet = useMemo(() => (book ? breakdown(book) : undefined), [book]);
  useEffect(() => {
    if (!preview) return;
    function keys(e: KeyboardEvent) {
      if (e.key === "Escape") view(false);
    }
    document.addEventListener("keydown", keys);
    return () => document.removeEventListener("keydown", keys);
  }, [preview]);
  async function save(data: object) {
    if (!book || locked.current || busy) return false;
    const payload = { ...data, revision: book.revision },
      body = JSON.stringify([book.period, payload], (key, value: unknown) =>
        key === "password" || key === "current" ? undefined : value,
      );
    const key =
      pending.current?.body === body
        ? pending.current.key
        : crypto.randomUUID();
    locked.current = true;
    wait(true);
    tell("");
    try {
      const result = await request<FinanceBook>(
        path + "/" + book.period,
        payload,
        key,
      );
      pending.current = undefined;
      set(result);
      tell(t.ok);
      return true;
    } catch (e) {
      if (!(e instanceof Failure) || e.status >= 500)
        pending.current = { body, key };
      tell(error(e));
      return false;
    } finally {
      locked.current = false;
      wait(false);
    }
  }
  async function showReport() {
    if (!book || locked.current) return;
    locked.current = true;
    wait(true);
    tell("");
    try {
      set(await request<FinanceBook>(path + "/" + book.period));
      view(true);
    } catch (e) {
      tell(error(e));
    } finally {
      locked.current = false;
      wait(false);
    }
  }
  async function print() {
    if (!book || locked.current) return;
    locked.current = true;
    try {
      const next = await request<FinanceBook>(path + "/" + book.period);
      if (JSON.stringify(next) !== JSON.stringify(book)) {
        set(next);
        window.alert(t.changed);
      } else window.print();
    } catch (e) {
      window.alert(error(e));
    } finally {
      locked.current = false;
    }
  }
  const reload = (
    <button disabled={busy} onClick={() => refresh((n) => n + 1)}>
      {t.refresh}
    </button>
  );
  if (!book || !sheet)
    return (
      <section className="fn">
        <p role="status">{message || t.working}</p>
        {!busy && reload}
      </section>
    );
  return (
    <section className="fn" aria-busy={busy}>
      <div className="fn-bar">
        <div>
          <small>
            {book.branch} · {t.unit}
          </small>
          <h2>{section ? t[section] : t.summary}</h2>
        </div>
        <div className="fn-row">
          <input
            aria-label={t.month}
            type="month"
            min="2000-01"
            max={Number(book.today.slice(0, 4)) + 5 + "-12"}
            disabled={busy}
            value={book.period}
            onChange={(e) => {
              if (e.target.value && e.target.validity.valid)
                month(e.target.value);
            }}
          />
          {reload}
          {compact && (
            <button onClick={() => open?.(book.period)}>{t.open}</button>
          )}
          <button
            disabled={busy}
            className="fn-primary"
            onClick={() => void showReport()}
          >
            {t.preview}
          </button>
        </div>
      </div>
      {compact && (
        <>
          <Summary book={book} sheet={sheet} />
          <small>{t.noteNet}</small>
        </>
      )}
      {(!section || section === "partners") && (
        <div className="fn-row fn-caption">
          <span>
            {t.sales} · {t[book.sales.mode]}
          </span>
          <span>
            {t.costs} · {t[book.costs.mode]}
          </span>
          <small>{section ? t.noteOwner : t.noteShared}</small>
        </div>
      )}
      {section === "supplies" && (
        <p className="fn-sub">
          {t.costs} · {t[book.costs.mode]} — {t.noteOwner}
        </p>
      )}
      {section === "campaigns" && <p className="fn-sub">{t.noteShared}</p>}
      {message && (
        <p className="fn-msg" role={message === t.ok ? "status" : "alert"}>
          {message}
        </p>
      )}
      {!compact && (
        <fieldset disabled={busy}>
          {!!pages.length && (
            <div className="fn-row fn-tabs">
              {pages.map((k) => (
                <button
                  key={k}
                  aria-pressed={tab === k}
                  onClick={() => {
                    tell("");
                    select(k);
                  }}
                >
                  <span>{t[k]}</span>
                  <bdi>
                    {money(sheet.totals[k])} {t.currency}
                  </bdi>
                </button>
              ))}
            </div>
          )}
          <Suspense fallback={t.working}>
            {tab === "partners" ? (
              <Partners key={book.period} book={book} save={save} />
            ) : (
              <Expenses
                key={tab + book.period}
                book={book}
                sheet={sheet}
                kind={tab}
                save={save}
              />
            )}
          </Suspense>
        </fieldset>
      )}
      {preview && (
        <Report
          company={company}
          book={book}
          sheet={sheet}
          close={() => view(false)}
          print={() => void print()}
        />
      )}
    </section>
  );
}
