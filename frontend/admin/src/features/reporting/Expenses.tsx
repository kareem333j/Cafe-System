import { useState } from "react";
import type { Expense, FinanceBook, breakdown } from "@cafe/contracts";
import { money, person, t } from "./ar.js";
import { amount } from "../catalog/fields.js";
import type { Save } from "./Partners.js";
export type Sheet = ReturnType<typeof breakdown>;
export function Expenses({
  book,
  kind,
  sheet,
  save,
}: {
  book: FinanceBook;
  kind: Expense;
  sheet: Sheet;
  save: Save;
}) {
  const [query, search] = useState(""),
    [limit, show] = useState(25),
    [invalid, warn] = useState(false),
    [filter, select] = useState("");
  const dated = kind === "purchase" || kind === "loss",
    first = book.period + "-01",
    last = book.period + "-" + book.days;
  const rows = sheet.entries.filter(
    (r) =>
      r.kind === kind &&
      (!filter || r.owner === filter) &&
      [r.name, r.note, r.supplier, r.day]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const total = rows.reduce((sum, r) => (r.void ? sum : sum + r.amount), 0);
  return (
    <div className="fn-columns">
      <section className="fn-card">
        <h3>{t.newEntry[kind]}</h3>
        <form
          className="fn-stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const form = e.currentTarget,
              data = Object.fromEntries(new FormData(form));
            let price = 0,
              replacement = 0;
            try {
              price = amount(String(data.amount));
              if (!price) throw Error();
              if (data.replacement)
                replacement = amount(String(data.replacement));
            } catch {
              warn(true);
              return;
            }
            warn(false);
            if (
              await save({ ...data, action: kind, amount: price, replacement })
            )
              form.reset();
          }}
        >
          <label>
            {dated ? t.item : t.title}
            <input name="name" required maxLength={120} />
          </label>
          <div className="fn-fields">
            <label>
              {t.date}
              <input
                name="day"
                type="date"
                required
                min={first}
                max={last < book.today ? last : book.today}
                defaultValue={
                  book.today.startsWith(book.period) ? book.today : first
                }
              />
            </label>
            <label>
              {t.amount}
              <input
                dir="ltr"
                inputMode="decimal"
                name="amount"
                required
                placeholder="0.00"
              />
            </label>
          </div>
          {dated && (
            <label>
              {t.quantity}
              <input name="quantity" maxLength={60} />
            </label>
          )}
          <label>
            {t.supplier}
            <input name="supplier" maxLength={100} />
          </label>
          {kind === "purchase" && (
            <label>
              {t.expiry} · {t.optional}
              <input type="date" name="expiry" min={first} />
            </label>
          )}
          {kind === "loss" && (
            <>
              <label>
                {t.replacement} · {t.optional}
                <input
                  dir="ltr"
                  name="replacement"
                  inputMode="decimal"
                  placeholder="0.00"
                />
              </label>
              <small>{t.replaceHelp}</small>
            </>
          )}
          <label>
            {t.note}
            <input name="note" maxLength={500} />
          </label>
          {invalid && <p role="alert">{t.amountError}</p>}
          <button className="fn-primary" disabled={first > book.today}>
            {t.append}
          </button>
        </form>
      </section>
      <section className="fn-card">
        <div className="fn-row">
          <h3>
            {t[kind]} · {money(total)} {t.currency}
          </h3>
          <em>{dated ? t[book.costs.mode] : t.common}</em>
        </div>
        <div className="fn-fields">
          <input
            type="search"
            aria-label={t.search}
            placeholder={t.search}
            value={query}
            onChange={(e) => search(e.target.value)}
          />
          {dated && book.costs.mode !== "shared" && (
            <select
              aria-label={t.filter}
              value={filter}
              onChange={(e) => select(e.target.value)}
            >
              <option value="">{t.all}</option>
              {book.partners.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          )}
        </div>
        {rows.slice(0, limit).map((r) => (
          <article className="fn-entry" key={r.id}>
            <div>
              <strong>
                {r.substitute ? t.replaced + " · " : ""}
                {r.name}
              </strong>
              <small>
                {[r.day, person(book, r.owner), r.quantity, r.supplier]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
              {r.note && <p>{r.note}</p>}
              {r.expiry && (
                <small>
                  {t.expiry} {r.expiry}{" "}
                  {r.expiry < book.today
                    ? t.expired
                    : Date.parse(r.expiry) - Date.parse(book.today) <= 604800000
                      ? t.soon
                      : ""}
                </small>
              )}
              {r.kind === "loss" && !!r.replacement && (
                <small>
                  {t.replacement} · {money(r.replacement)}
                </small>
              )}
              {r.void && (
                <small>
                  {t.cancelled} · {r.void}
                </small>
              )}
            </div>
            <div>
              {r.void ? <del>{money(r.amount)}</del> : <b>{money(r.amount)}</b>}
              {!r.void && !r.substitute && (
                <button
                  className="fn-void"
                  onClick={() => {
                    const reason = window.prompt(t.reason)?.trim();
                    if (reason) void save({ action: "void", id: r.id, reason });
                  }}
                >
                  {t.void}
                </button>
              )}
            </div>
          </article>
        ))}
        {!rows.length && <p>{t.empty}</p>}
        {rows.length > limit && (
          <button onClick={() => show(limit + 25)}>{t.more}</button>
        )}
      </section>
    </div>
  );
}
