import { last, usePosition } from "../../app/position.js";
import { useState, useEffect, useRef, lazy, Suspense } from "react";
import type { Employee, Statement, Movement } from "@cafe/contracts";
import { request, Failure } from "../tenancy/api.js";
import { Editor, type Action } from "./Editor.js";
import { t, cash, kinds, methods } from "./ar.js";
import "./payroll.css";
const Print = lazy(() => import("./Print.js"));
function failure(e: unknown) {
  return e instanceof Failure
    ? e.status === 409
      ? t.conflict
      : e.status === 422
        ? t.invalid
        : t.denied
    : t.fail;
}
function EmployeeSummary({
  person,
  period,
}: {
  person: Employee;
  period: string;
}) {
  const identity = [
    [t.code, person.code],
    [t.job, person.job],
    [t.department, person.department],
    [t.phone, person.phone],
    [t.start, person.start],
    [
      t.lastDay,
      person.end || (person.status === "archive" ? t.notSet : t.continues),
    ],
  ] as const;
  const pay = [
    [t.salary, cash(person.salary)],
    [t.daily, cash(person.daily)],
    [t.days, person.days],
    [t.base, cash(person.base)],
  ] as const;
  return (
    <div className="hr-summary">
      <section className="hr-panel">
        <h2>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="5" width="18" height="15" rx="3" />
            <circle cx="9" cy="11" r="2" />
            <path d="M6 16q3-4 6 0m3-6h3m-3 4h2" />
          </svg>
          {t.employment}
        </h2>
        <dl>
          {identity.map(([key, value]) => (
            <div key={key}>
              <dt>{key}</dt>
              <dd className={!value ? "hr-muted" : undefined}>
                <bdi
                  dir={
                    key === t.phone ||
                    key === t.start ||
                    key === t.code ||
                    (key === t.lastDay && person.end)
                      ? "ltr"
                      : "auto"
                  }
                >
                  {value || t.notSet}
                </bdi>
              </dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="hr-panel hr-pay">
        <h2>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="5" y="2" width="14" height="20" rx="3" />
            <path d="M9 7h6M9 12h.1m3 0h.1m3 0h.1M9 16h.1m3 0h.1m3 0h.1" />
          </svg>
          {t.calculation}
          <bdi dir="ltr">{period}</bdi>
        </h2>
        <dl>
          {pay.map(([key, value]) => (
            <div key={key}>
              <dt>{key}</dt>
              <dd>
                <bdi dir="ltr">{value}</bdi>
                {key !== t.days && <span>{t.egp}</span>}
              </dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
export default function Payroll({
  path,
  company,
}: {
  path: string;
  company: string;
}) {
  const [book, set] = useState<Statement>(),
    [period, select] = useState(
      last.period && /^\d{4}-(0[1-9]|1[0-2])$/.test(last.period)
        ? last.period
        : "current",
    ),
    [tick, refresh] = useState(0),
    [busy, lock] = useState(false),
    [error, fail] = useState(""),
    [query, search] = useState(""),
    [status, selectStatus] = useState(""),
    [department, filter] = useState(""),
    [id, choose] = useState(""),
    [action, edit] = useState<Action>(),
    [target, mark] = useState<Movement>(),
    [print, preview] = useState(false),
    [requestedPage, show] = useState(1),
    [notice, say] = useState("");
  usePosition({
    period,
    employee: id,
    roster: status,
    rosterPage: String(requestedPage),
    print: String(print),
  });
  const initial = useRef(true);
  const modal = useRef<HTMLDialogElement>(null),
    pending = useRef({ value: "", key: "" });
  useEffect(() => {
    let live = true;
    lock(true);
    fail("");
    set(undefined);
    choose("");
    preview(false);
    edit(undefined);
    say("");
    filter("");
    selectStatus("");
    search("");
    show(1);
    void request<Statement>(path + "/" + period)
      .then((v) => {
        if (!live) return;
        set(v);
        if (initial.current) {
          initial.current = false;
          const people = [...v.rows, ...v.paused];
          if (last.employee && people.some((p) => p.id === last.employee))
            choose(last.employee);
          if (
            last.roster &&
            [
              "pause",
              "archive",
              "active",
              "negative",
              ...(v.closed ? ["paid", "unpaid"] : []),
            ].includes(last.roster)
          )
            selectStatus(last.roster);
          const n = Number(last.rosterPage);
          if (Number.isSafeInteger(n) && n > 0) show(n);
          if (last.print === "true" && v.rows.length) preview(true);
        }
      })
      .catch((e) => {
        if (live) fail(failure(e));
      })
      .finally(() => {
        if (live) lock(false);
      });
    return () => {
      live = false;
    };
  }, [path, period, tick]);
  useEffect(() => {
    if (action) modal.current?.showModal();
  }, [action]);
  useEffect(() => {
    if (!book || book.closed || action || print) return;
    const midnight = Date.parse(book.rollover);
    function check() {
      if (
        document.visibilityState === "visible" &&
        !busy &&
        Date.now() >= midnight
      )
        refresh((v) => v + 1);
    }
    const timer = window.setTimeout(
      check,
      Math.max(3000, midnight - Date.now() + 1500),
    );
    document.addEventListener("visibilitychange", check);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [book, action, busy, print]);
  function cancel() {
    modal.current?.close();
    edit(undefined);
    mark(undefined);
    fail("");
  }
  async function save(data: Record<string, unknown>) {
    if (!book || busy) return;
    const body = { ...data, revision: book.revision },
      value = JSON.stringify(body);
    if (value !== pending.current.value)
      pending.current = { value, key: crypto.randomUUID() };
    lock(true);
    fail("");
    say("");
    try {
      const next = await request<Statement>(
        path + "/" + book.period,
        body,
        pending.current.key,
      );
      set(next);
      cancel();
      say(t.entered);
      pending.current = { value: "", key: "" };
      if (data.action === "archive") {
        choose("");
        selectStatus("");
        show(1);
      }
      if (data.action === "resume" || data.action === "pause") {
        selectStatus("");
        show(1);
      }
      if (data.action === "profile") {
        search("");
        filter("");
        selectStatus("");
        show(1);
        choose(
          String(
            data.employee ||
              next.rows.find((p) => p.code === book.nextCode)?.id ||
              "",
          ),
        );
      }
    } catch (e) {
      fail(failure(e));
    } finally {
      lock(false);
    }
  }
  const retry = (
    <button onClick={() => refresh((t) => t + 1)}>{t.refresh}</button>
  );
  if (!book)
    return (
      <div className="hr">
        {error ? (
          <p role="alert">
            {error} {retry}
          </p>
        ) : (
          t.working
        )}
      </div>
    );
  const roster = [...book.rows, ...book.paused];
  const person = roster.find((p) => p.id === id);
  const rows = (status === "pause" ? roster : book.rows).filter(
    (p) =>
      (!status ||
        (status === "pause" || status === "archive"
          ? p.status === status
          : status === "active"
            ? !p.status || p.status === "active"
            : status === "negative"
              ? p.net < 0
              : status === "paid"
                ? !!book.paid[p.id]
                : !book.paid[p.id] && p.net > 0)) &&
      (!department || p.department === department) &&
      [p.name, p.phone, p.code, p.job]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const page = Math.min(
    requestedPage,
    Math.max(1, Math.ceil(rows.length / 40)),
  );
  const current = person ? [person] : rows;
  const due = current.reduce((n, p) => n + p.net, 0),
    adds = current.reduce((n, p) => n + p.adds, 0),
    minus = current.reduce((n, p) => n + p.deductions, 0),
    paid = current.reduce((n, p) => n + (book.paid[p.id]?.amount ?? 0), 0);
  const end = new Date(
    Date.UTC(Number(book.period.slice(0, 4)), Number(book.period.slice(5)), 0),
  )
    .toISOString()
    .slice(0, 10);
  const groups = new Map<string, number>();
  for (const p of current) {
    const name = p.department || t.unnamed;
    groups.set(name, (groups.get(name) ?? 0) + p.net);
  }
  const payment = person && book.paid[person.id];
  const feedback = (
    <>
      {error && (
        <div role="alert">
          {error} {!action && retry}
        </div>
      )}
      {busy && <p>{t.working}</p>}
      {notice && !busy && <small role="status">{notice}</small>}
    </>
  );
  const button = (p: Employee) => (
    <button onClick={() => choose(p.id)}>
      {t.details}
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M20 12H4m7-7-7 7 7 7" />
      </svg>
    </button>
  );
  return (
    <div className="hr" aria-busy={busy}>
      {!action && feedback}
      {print ? (
        <Suspense fallback={t.working}>
          <Print
            book={book}
            doPrint={async () => {
              if (busy) return;
              lock(true);
              fail("");
              try {
                const fresh = await request<Statement>(
                  path + "/" + book.period,
                );
                if (
                  fresh.revision !== book.revision ||
                  fresh.asOf !== book.asOf
                )
                  fail(t.conflict);
                else window.print();
              } catch (e) {
                fail(failure(e));
              } finally {
                lock(false);
              }
            }}
            person={person}
            rows={rows}
            company={book.company || company}
            save={save}
            back={() => preview(false)}
          />
        </Suspense>
      ) : (
        <>
          <div className="hr-head">
            <div>
              <small>
                {book.branch} / {t.sub}
              </small>
              <h1>{person?.name ?? t.title}</h1>
              <span>
                {book.closed ? t.closed : t.open} · {t.asOf}{" "}
                <bdi>{book.asOf}</bdi> · {t.egp}
              </span>
            </div>
            <div className="hr-tools">
              {person ? (
                <button onClick={() => choose("")}>→ {t.back}</button>
              ) : (
                <>
                  <input
                    aria-label={t.month}
                    type="month"
                    value={book.period}
                    min="2000-01"
                    max={book.today.slice(0, 7)}
                    onChange={(e) => {
                      if (e.target.value) select(e.target.value);
                    }}
                  />
                  {retry}
                </>
              )}
              {!book.closed && person?.status !== "archive" && (
                <>
                  {!person && (
                    <button onClick={() => edit("department")}>
                      {t.departments} · {book.departments.length}
                    </button>
                  )}
                  <button onClick={() => edit(person ? "profile" : "rules")}>
                    {person ? t.edit : t.settings}
                  </button>
                  {person && (
                    <>
                      <button
                        onClick={() =>
                          edit(person.status === "pause" ? "resume" : "pause")
                        }
                      >
                        {person.status === "pause" ? t.resume : t.pause}
                      </button>
                      <button
                        className="hr-danger"
                        onClick={() => edit("archive")}
                      >
                        {t.archive}
                      </button>
                    </>
                  )}
                  {person?.status !== "pause" && (
                    <button
                      className="hr-primary"
                      disabled={!person && !book.departments.length}
                      onClick={() => edit(person ? "move" : "profile")}
                    >
                      ＋ {person ? t.move : t.new}
                    </button>
                  )}
                </>
              )}
              {book.closed && person && !payment && person.net > 0 && (
                <button className="hr-primary" onClick={() => edit("payment")}>
                  {t.pay}
                </button>
              )}
              <button disabled={!current.length} onClick={() => preview(true)}>
                {person ? t.slip : t.design}
              </button>
            </div>
          </div>
          {!book.closed && !book.departments.length && (
            <div className="hr-banner">
              {t.firstDept}
              <button onClick={() => edit("department")}>＋ {t.addDept}</button>
            </div>
          )}
          {person?.breaks?.length ? (
            <div className="hr-banner">
              <b>{t.stops}</b>
              {person.breaks.map((p, i) => (
                <span key={i}>
                  <bdi>{p.from}</bdi> – <bdi>{p.until || t.ongoing}</bdi>
                </span>
              ))}
            </div>
          ) : null}
          {!book.configured && (
            <div className="hr-banner">
              {t.choose}{" "}
              <button onClick={() => edit("rules")}>{t.newRules}</button>
            </div>
          )}
          <div className={book.closed ? "hr-metrics hr-settled" : "hr-metrics"}>
            {[
              [t.net, due],
              [t.gross, due + minus],
              [t.plus, adds],
              [t.minus, minus],
              [
                t.advance,
                current.reduce(
                  (s, p) =>
                    s +
                    p.items.reduce(
                      (n, i) =>
                        n + (i.type === "advance" && i.applied ? i.amount : 0),
                      0,
                    ),
                  0,
                ),
              ],
              ...(!book.closed
                ? [[t.full, current.reduce((s, p) => s + p.projected, 0)]]
                : []),
              ...(book.closed
                ? [
                    [t.paid, paid],
                    [
                      t.remaining,
                      current.reduce(
                        (s, p) =>
                          s + (book.paid[p.id] ? 0 : Math.max(0, p.net)),
                        0,
                      ),
                    ],
                  ]
                : []),
            ].map(([label, n]) => (
              <div key={label}>
                <span>{label}</span>
                <strong dir="ltr">{cash(Number(n))}</strong>
              </div>
            ))}
          </div>
          {person ? (
            <>
              <EmployeeSummary person={person} period={book.period} />
              {payment && (
                <p className="hr-banner">
                  {t.paid} · {payment.date} · {methods[payment.method]} ·{" "}
                  {payment.note}
                </p>
              )}
              <section className="hr-card">
                <h2>{t.history}</h2>
                {!person.items.length && <p>{t.noItems}</p>}
                {person.items.map((i) => (
                  <div className="hr-line" key={i.id}>
                    <div>
                      <b>{kinds[i.type]}</b> · {i.date}
                      <div>
                        {i.note}{" "}
                        {["absence", "late", "overtime"].includes(i.type) &&
                          " × " + i.units}
                      </div>
                    </div>
                    <strong
                      className={i.credit ? "positive" : "negative"}
                      dir="ltr"
                    >
                      {i.credit ? "+" : "−"}
                      {cash(i.amount)}
                    </strong>
                    {i.void ? (
                      <span>
                        {t.reversed} · {i.void}
                      </span>
                    ) : (
                      <>
                        {!i.applied && <span>{t.future}</span>}
                        {!book.closed && (
                          <button
                            onClick={() => {
                              mark(i);
                              edit("reverse");
                            }}
                          >
                            {t.reverse}
                          </button>
                        )}
                      </>
                    )}
                  </div>
                ))}
              </section>
            </>
          ) : (
            <>
              {!book.closed && roster.some((p) => p.status === "pause") && (
                <div className="hr-banner">
                  <b>
                    {t.pausedList} ·{" "}
                    {roster.filter((p) => p.status === "pause").length}
                  </b>
                  <button
                    onClick={() => {
                      show(1);
                      search("");
                      filter("");
                      selectStatus(status === "pause" ? "" : "pause");
                    }}
                  >
                    {status === "pause" ? t.allStaff : t.pausedList}
                  </button>
                </div>
              )}
              <section className="hr-card">
                <div className="hr-tools">
                  <h2>
                    {t.people} · {rows.length}
                  </h2>
                  <input
                    type="search"
                    placeholder={t.search}
                    aria-label={t.search}
                    value={query}
                    onChange={(e) => {
                      search(e.target.value);
                      show(1);
                    }}
                  />
                  <select
                    aria-label={t.department}
                    value={department}
                    onChange={(e) => {
                      filter(e.target.value);
                      show(1);
                    }}
                  >
                    <option value="">{t.all}</option>
                    {[
                      ...new Set(
                        roster.map((p) => p.department).filter(Boolean),
                      ),
                    ].map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </select>
                  <select
                    aria-label={t.filter}
                    value={status}
                    onChange={(e) => {
                      selectStatus(e.target.value);
                      show(1);
                    }}
                  >
                    <option value="">{t.allStaff}</option>
                    <option value="active">{t.active}</option>
                    <option value="pause">
                      {t.pausedList} (
                      {roster.filter((p) => p.status === "pause").length})
                    </option>
                    <option value="archive">{t.settlements}</option>
                    {book.closed && (
                      <>
                        <option value="paid">{t.paid}</option>
                        <option value="unpaid">{t.unpaid}</option>
                      </>
                    )}
                    <option value="negative">{t.negative}</option>
                  </select>
                </div>
                {!rows.length && (
                  <div className="hr-empty">
                    <h2>{roster.length ? t.none : t.empty}</h2>
                    {roster.length ? (
                      <button
                        onClick={() => {
                          filter("");
                          selectStatus("");
                          search("");
                        }}
                      >
                        {t.clear}
                      </button>
                    ) : (
                      <p>{t.hint}</p>
                    )}
                  </div>
                )}
                {rows.length > 0 && (
                  <div className="hr-row hr-label">
                    {[
                      t.name,
                      t.days,
                      t.base,
                      t.plus,
                      t.minus,
                      t.net,
                      t.employeeAction,
                    ].map((v) => (
                      <span key={v}>{v}</span>
                    ))}
                  </div>
                )}
                {rows.slice((page - 1) * 40, page * 40).map((p) => (
                  <div className="hr-row" key={p.id}>
                    <div>
                      <b>{p.name}</b>{" "}
                      {p.status && p.status !== "active" && (
                        <span className="hr-tag">
                          {p.status === "pause" ? t.paused : t.archived}
                        </span>
                      )}
                      <small>
                        <bdi>{p.code}</bdi> · {p.job}{" "}
                        {book.paid[p.id] && " · " + t.paid}
                      </small>
                    </div>
                    {[
                      p.days,
                      cash(p.base),
                      cash(p.adds),
                      cash(p.deductions),
                      cash(p.net),
                    ].map((v, i) => (
                      <div key={i}>
                        <small>
                          {[t.days, t.base, t.plus, t.minus, t.net][i]}
                        </small>
                        <bdi dir="ltr">{v}</bdi>
                      </div>
                    ))}
                    {button(p)}
                  </div>
                ))}
                {rows.length > 40 && (
                  <div className="hr-tools">
                    <button
                      disabled={page === 1}
                      onClick={() => show(page - 1)}
                    >
                      →
                    </button>
                    {page} / {Math.ceil(rows.length / 40)}
                    <button
                      disabled={page * 40 >= rows.length}
                      onClick={() => show(page + 1)}
                    >
                      ←
                    </button>
                  </div>
                )}
              </section>
              {rows.length > 0 && (
                <section className="hr-card">
                  <h2>{t.depts}</h2>
                  {Array.from(groups, ([name, value]) => (
                    <div className="hr-line" key={name}>
                      <b>{name}</b>
                      <meter
                        min={0}
                        max={Math.max(1, due, value)}
                        value={Math.max(0, value)}
                      />
                      <bdi>{cash(value)}</bdi>
                    </div>
                  ))}
                </section>
              )}
              {!book.closed && book.rows.length > 0 && (
                <div className="hr-banner">
                  <span>{t.closeWhen}</span>
                  <button
                    disabled={
                      book.today < end ||
                      !book.configured ||
                      !!query ||
                      !!status ||
                      !!department
                    }
                    onClick={() => edit("close")}
                  >
                    {t.close}
                  </button>
                </div>
              )}
            </>
          )}
        </>
      )}
      <dialog
        ref={modal}
        onCancel={(e) => {
          e.preventDefault();
          if (!busy) cancel();
        }}
      >
        {action && (
          <fieldset disabled={busy}>
            {feedback}
            <Editor
              action={action}
              person={person}
              book={book}
              target={target}
              save={save}
              cancel={cancel}
            />
          </fieldset>
        )}
      </dialog>
    </div>
  );
}
