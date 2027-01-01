import { useState } from "react";
import type { Statement, Employee, Movement } from "@cafe/contracts";
import { t, cash, kinds, methods } from "./ar.js";
export type Action =
  | "department"
  | "pause"
  | "resume"
  | "archive"
  | "profile"
  | "rules"
  | "move"
  | "reverse"
  | "payment"
  | "close";
export type Save = (data: Record<string, unknown>) => void;
function cents(value: string) {
  const [i, f = ""] = value.split(".");
  return Number(i) * 100 + Number(f.padEnd(2, "0"));
}
function Rules({ book }: { book: Statement }) {
  const [r, set] = useState(book.rules),
    [example, change] = useState(6000);
  const [year, month] = book.period.split("-").map(Number);
  const days = new Date(year!, month!, 0).getDate();
  const daily = (example * 100) / (r.basis || days);
  return (
    <>
      <p>{t.ruleInfo}</p>
      <label>
        {t.basis}
        <select
          value={r.basis ? "fixed" : "actual"}
          onChange={(e) =>
            set({ ...r, basis: e.target.value === "actual" ? 0 : 30 })
          }
        >
          <option value="actual">{t.actual}</option>
          <option value="fixed">{t.fixed}</option>
        </select>
      </label>
      {r.basis !== 0 && (
        <label>
          {t.count}
          <select
            value={r.basis}
            onChange={(e) => set({ ...r, basis: +e.target.value })}
          >
            {Array.from({ length: 12 }, (_, i) => (
              <option key={i}>{20 + i}</option>
            ))}
          </select>
        </label>
      )}
      <input type="hidden" name="basis" value={r.basis} />
      <label>
        {t.hours}
        <input
          type="number"
          name="hours"
          required
          min="1"
          max="24"
          value={r.hours || ""}
          onChange={(e) => set({ ...r, hours: +e.target.value })}
        />
      </label>
      <label>
        {t.premium} (%)
        <input
          name="premium"
          type="number"
          min="100"
          max="500"
          required
          value={r.premium || ""}
          onChange={(e) => set({ ...r, premium: +e.target.value })}
        />
      </label>
      <label className="hr-check">
        <input type="checkbox" name="cap" defaultChecked={r.cap} />
        {t.cap}
      </label>
      <div className="hr-example">
        <label>
          {t.example}
          <input
            type="number"
            min="1"
            max="9999999"
            value={example || ""}
            onChange={(e) => change(+e.target.value)}
          />
        </label>
        {r.hours > 0 && (
          <p>
            {t.daily} <b>{cash(Math.round(daily))}</b> · {t.hour}{" "}
            <b>{cash(Math.round(daily / r.hours))}</b> · {t.extra}{" "}
            <b>{cash(Math.round((daily * r.premium) / (r.hours * 100)))}</b>
          </p>
        )}
        <small>{t.formula}</small>
      </div>
    </>
  );
}
export function Editor({
  book,
  person,
  action,
  target,
  save,
  cancel,
}: {
  book: Statement;
  person: Employee | undefined;
  action: Action;
  target: Movement | undefined;
  save: Save;
  cancel: () => void;
}) {
  const [type, change] = useState("bonus");
  const label =
    type === "late"
      ? t.minutes
      : type === "absence"
        ? kinds.absence
        : type === "overtime"
          ? t.overtime
          : t.amount;
  const start = book.period + "-01";
  const current = book.today.startsWith(book.period);
  const last = new Date(
    Date.UTC(Number(start.slice(0, 4)), Number(start.slice(5, 7)), 0),
  )
    .toISOString()
    .slice(0, 10);
  const min = person && person.start > start ? person.start : start;
  const max = person?.end && person.end < last ? person.end : last;
  const date =
    current && book.today >= min && book.today <= max ? book.today : min;
  return (
    <form
      className="hr-form"
      onSubmit={(e) => {
        e.preventDefault();
        const input = new FormData(e.currentTarget);
        const value = (key: string) => String(input.get(key) ?? "");
        const fields: Record<string, unknown> = {};
        input.forEach((v, k) => (fields[k] = v));
        if (action === "profile") fields.salary = cents(value("salary"));
        if (action === "move")
          fields.units =
            label === t.amount ? cents(value("units")) : Number(value("units"));
        if (action === "rules") {
          for (const k of ["basis", "hours", "premium"])
            fields[k] = Number(value(k));
          fields.cap = input.has("cap");
        }
        save({
          ...fields,
          action,
          employee: person?.id ?? "",
          target: target?.id,
        });
      }}
    >
      <h2>
        {
          {
            department: t.addDept,
            pause: t.pause,
            resume: t.resume,
            archive: t.archive,
            profile: person ? t.edit : t.new,
            move: t.move,
            rules: t.settings,
            reverse: t.reverse,
            payment: t.pay,
            close: t.close,
          }[action]
        }
      </h2>
      <small>
        {person?.name ?? book.branch} · {book.period}
      </small>
      {action === "department" && (
        <>
          <label>
            {t.deptName}
            <input required name="department" maxLength={60} />
          </label>
          <div className="hr-tools">
            {book.departments.map((name) => (
              <span className="hr-tag" key={name}>
                {name}
              </span>
            ))}
          </div>
        </>
      )}
      {(action === "pause" || action === "resume" || action === "archive") && (
        <>
          <p>
            {action === "pause"
              ? t.pausedHint
              : action === "archive"
                ? t.archiveHint
                : t.resumeHint}
          </p>
          <label>
            {t.effectiveDate}
            <input
              name="date"
              type="date"
              required
              min={person?.since && person.since > start ? person.since : start}
              max={book.asOf}
              defaultValue={book.asOf}
            />
          </label>
        </>
      )}
      {action === "profile" && (
        <>
          <label>
            {t.name}
            <input
              name="name"
              required
              maxLength={90}
              defaultValue={person?.name}
            />
          </label>
          <label>
            {person ? t.code : t.autoCode}
            <input readOnly value={person?.code ?? book.nextCode} dir="ltr" />
          </label>
          <label>
            {t.job}
            <input
              name="job"
              required
              maxLength={64}
              defaultValue={person?.job}
            />
          </label>
          <label>
            {t.department}
            <select
              name="department"
              required
              defaultValue={person?.department ?? ""}
            >
              <option disabled value="">
                {t.pick}
              </option>
              {book.departments.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t.phone}
            <input
              name="phone"
              type="tel"
              maxLength={28}
              defaultValue={person?.phone}
            />
          </label>
          <label>
            {t.salary} ({t.egp})
            <input
              name="salary"
              required
              type="number"
              step=".01"
              min=".01"
              max="9999999.99"
              defaultValue={person && person.salary / 100}
            />
          </label>
          <label>
            {t.start}
            <input
              type="date"
              required
              name="start"
              max={last}
              defaultValue={person?.start ?? start}
            />
          </label>
          <label>
            {t.end}
            <input
              type="date"
              name="end"
              min={start}
              defaultValue={person?.end}
            />
          </label>
          <p>
            {t.until} {t.noLogin}
          </p>
        </>
      )}
      {action === "move" && (
        <>
          <label>
            {t.type}
            <select
              name="type"
              value={type}
              onChange={(e) => change(e.target.value)}
            >
              {Object.entries(kinds).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t.date}
            <input
              type="date"
              name="date"
              min={min}
              max={max}
              required
              defaultValue={date}
            />
          </label>
          <label>
            {label}
            <input
              key={label}
              name="units"
              type="number"
              step={label === t.amount ? ".01" : "1"}
              min={label === t.amount ? ".01" : "1"}
              max={label === t.amount ? "9999999.99" : "44640"}
              required
            />
          </label>
          <label>
            {t.notes}
            <input name="note" maxLength={150} />
          </label>
        </>
      )}
      {action === "rules" && <Rules book={book} />}
      {action === "reverse" && target && (
        <>
          <p>
            {t.reasonHelp} · {kinds[target.type]} · {cash(target.amount)}
          </p>
          <label>
            {t.reason}
            <input required maxLength={150} name="reason" />
          </label>
        </>
      )}
      {action === "payment" && person && (
        <>
          <p>{t.payInfo}</p>
          <h2>
            {cash(person.net)} {t.egp}
          </h2>
          <label>
            {t.method}
            <select name="method">
              {Object.entries(methods).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t.note}
            <input name="note" maxLength={120} />
          </label>
        </>
      )}
      {action === "close" && (
        <>
          <p>{t.closeInfo}</p>
          <h2>
            {book.rows.length} ·{" "}
            {cash(book.rows.reduce((s, v) => s + v.net, 0))} {t.egp}
          </h2>
        </>
      )}
      <div className="hr-tools">
        <button type="submit" className="hr-primary">
          {action === "archive"
            ? t.archive
            : action === "close" ||
                action === "pause" ||
                action === "resume" ||
                action === "payment"
              ? t.confirm
              : t.save}
        </button>
        <button type="button" onClick={cancel}>
          {t.cancel}
        </button>
      </div>
    </form>
  );
}
