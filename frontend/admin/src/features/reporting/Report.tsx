import { useState } from "react";
import { createPortal } from "react-dom";
import type { FinanceBook } from "@cafe/contracts";
import type { Sheet } from "./Expenses.js";
import { money, person, t, expenses } from "./ar.js";
const metrics = ["sales", ...expenses, "net"] as const;
export function Summary({
  sheet,
  book,
  scope = "",
}: {
  sheet: Sheet;
  book: FinanceBook;
  scope?: string;
}) {
  const selected = sheet.people.find((p) => p.id === scope);
  return (
    <>
      <div className="fn-metrics">
        {metrics.map((k) => (
          <div key={k} data-kind={k}>
            <small>{t[k]}</small>
            <strong dir="ltr">{money(sheet.totals[k])}</strong>
          </div>
        ))}
      </div>
      <div className="fn-scroll">
        <table>
          <thead>
            <tr>
              <th>{t.owner}</th>
              {metrics.map((k) => (
                <th key={k}>{t[k]}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sheet.people
              .filter((p) => !scope || p.id === scope || !p.id)
              .map((p) => (
                <tr key={p.id}>
                  <th>{person(book, p.id)}</th>
                  {metrics.map((k) => (
                    <td key={k} data-label={t[k]}>
                      <bdi>{money(p[k])}</bdi>
                    </td>
                  ))}
                </tr>
              ))}
          </tbody>
          <tfoot>
            <tr>
              <th>{t.total}</th>
              {metrics.map((k) => (
                <td key={k} data-label={t[k]}>
                  <bdi>{money(sheet.totals[k])}</bdi>
                </td>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
      {scope && !selected && <p>{t.sharedHint}</p>}
    </>
  );
}
export function Report({
  company,
  book,
  sheet,
  close,
  print,
}: {
  company: string;
  book: FinanceBook;
  sheet: Sheet;
  close: () => void;
  print: () => void;
}) {
  const [scope, choose] = useState(""),
    [details, toggle] = useState(true),
    [wide, turn] = useState(false);
  const selected = sheet.people.find((p) => scope && p.id === scope);
  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t.preview}
      className="fn fn-preview"
      dir="rtl"
    >
      <div className="fn-controls fn-row">
        <button onClick={close}>{t.back}</button>
        <select
          aria-label={t.scope}
          value={scope}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">{t.all}</option>
          {book.partners.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.username}
            </option>
          ))}
        </select>
        <label>
          <input
            type="checkbox"
            checked={details}
            onChange={(e) => toggle(e.target.checked)}
          />
          {t.include}
        </label>
        <button onClick={() => turn(!wide)}>
          {wide ? t.landscape : t.portrait}
        </button>
        <button className="fn-primary" onClick={print}>
          {t.print}
        </button>
      </div>
      <div className="fn-paper" data-wide={wide}>
        <style>
          {wide
            ? "@page{size:A4 landscape;margin:12mm}"
            : "@page{size:A4 portrait;margin:12mm}"}
        </style>
        <div className="fn-bar">
          <div>
            <small>
              {company} · {book.branch} · {book.period}
            </small>
            <h2>
              {t.printTitle} · {scope ? person(book, scope) : t.all}
            </h2>
          </div>
          <b>{t.unit}</b>
        </div>
        <Summary book={book} sheet={sheet} scope={scope} />
        <p>{t.noteNet}</p>
        <p>{t.noteShared}</p>
        <h3>
          {t.sales} ·{" "}
          {scope && book.sales.mode !== "shared"
            ? money(selected?.sales ?? 0) + " " + t.of + " "
            : ""}
          {money(sheet.totals.sales)} · {t[book.sales.mode]}
        </h3>
        {details && (
          <table>
            <thead>
              <tr>
                <th>{t.day}</th>
                <th>{t.owner}</th>
                <th>{t.count}</th>
                <th>{t.sales}</th>
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: book.days }, (_, i) => {
                const owner = book.sales.owners[i]!,
                  daily = book.daily.find((d) => d.number === i + 1);
                return scope && owner && scope !== owner ? null : (
                  <tr key={i}>
                    <td>
                      {book.period}-{String(i + 1).padStart(2, "0")}
                    </td>
                    <td>{person(book, owner)}</td>
                    <td>{daily?.count ?? 0}</td>
                    <td>{money(daily?.total ?? 0)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {expenses.map((k) => {
          const rows = sheet.entries.filter(
              (r) =>
                !r.void &&
                r.kind === k &&
                (!scope || !r.owner || scope === r.owner),
            ),
            common =
              k === "ad" || k === "renewal" || book.costs.mode === "shared";
          return (
            <section key={k}>
              <h3>
                {t[k]} ·{" "}
                {scope && !common
                  ? money(selected?.[k] ?? 0) + " " + t.of + " "
                  : ""}
                {money(sheet.totals[k])} {common ? "· " + t.common : ""}
              </h3>
              {details &&
                (rows.length ? (
                  <table>
                    <thead>
                      <tr>
                        <th>{t.date}</th>
                        <th>{t.detail}</th>
                        <th>{t.owner}</th>
                        <th>{t.amount}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={r.id}>
                          <td>{r.day}</td>
                          <td>
                            {[
                              r.substitute ? t.replaced : "",
                              r.name,
                              r.quantity,
                              r.supplier,
                              r.note,
                              r.expiry ? t.expiry + " " + r.expiry : "",
                              r.kind === "loss" && r.replacement
                                ? t.replacement + " " + money(r.replacement)
                                : "",
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </td>
                          <td>{person(book, r.owner)}</td>
                          <td>{money(r.amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p>{t.empty}</p>
                ))}
            </section>
          );
        })}
      </div>
    </div>,
    document.body,
  );
}
