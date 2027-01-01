import { useState } from "react";
import type { FinanceBook, Policy, Slot } from "@cafe/contracts";
import { person, t } from "./ar.js";
export type Save = (payload: object) => Promise<boolean>;
export function Partners({ book, save }: { book: FinanceBook; save: Save }) {
  const [account, setAccount] = useState<"partner" | "password">(),
    [error, warn] = useState(""),
    [target, setTarget] = useState<"sales" | "costs">("sales");
  return (
    <div className="fn-columns">
      <section className="fn-card">
        <h3>
          {t.account} · {book.partners.length}
        </h3>
        {book.partners.map((p, i) => (
          <div className="fn-person" key={p.id}>
            <b>{i + 1}</b>
            <div>
              <strong>{p.name}</strong>
              <small dir="ltr">@{p.username}</small>
            </div>
            {p.id === book.selfId && <em>{t.me}</em>}
          </div>
        ))}
        <p>{t.full}</p>
        <div className="fn-row">
          <button
            className="fn-primary"
            onClick={() => {
              setAccount("partner");
              warn("");
            }}
          >
            {t.add}
          </button>
          <button
            onClick={() => {
              setAccount("password");
              warn("");
            }}
          >
            {t.password}
          </button>
        </div>
        {account && (
          <form
            className="fn-stack"
            key={account}
            onSubmit={async (e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              if (data.get("password") !== data.get("confirm"))
                return warn(t.mismatch);
              data.delete("confirm");
              warn("");
              if (await save({ action: account, ...Object.fromEntries(data) }))
                setAccount(undefined);
            }}
          >
            {account === "partner" && (
              <>
                <label>
                  {t.name}
                  <input required name="name" maxLength={100} />
                </label>
                <label>
                  {t.username}
                  <input
                    required
                    name="username"
                    autoComplete="off"
                    maxLength={150}
                  />
                </label>
              </>
            )}
            <label>
              {t.newPass}
              <input
                type="password"
                name="password"
                autoComplete="new-password"
                minLength={8}
                required
                maxLength={128}
              />
            </label>
            <label>
              {t.confirm}
              <input
                type="password"
                name="confirm"
                autoComplete="new-password"
                minLength={8}
                required
                maxLength={128}
              />
            </label>
            <label>
              {t.current}
              <input
                type="password"
                name="current"
                autoComplete="current-password"
                required
                maxLength={128}
              />
            </label>
            {error && <p role="alert">{error}</p>}
            <div className="fn-row">
              <button className="fn-primary">{t.save}</button>
              <button type="button" onClick={() => setAccount(undefined)}>
                {t.cancel}
              </button>
            </div>
          </form>
        )}
      </section>
      <section className="fn-card">
        <h3>{t.plan}</h3>
        <label>
          {t.target}
          <select
            value={target}
            onChange={(e) =>
              setTarget(e.target.value === "costs" ? "costs" : "sales")
            }
          >
            <option value="sales">{t.sales}</option>
            <option value="costs">{t.costs}</option>
          </select>
        </label>
        <Planner
          key={
            target +
            JSON.stringify([book[target], book.partners.map((p) => p.id)])
          }
          book={book}
          target={target}
          save={save}
        />
      </section>
    </div>
  );
}
function Planner({
  book,
  target,
  save,
}: {
  book: FinanceBook;
  target: "sales" | "costs";
  save: Save;
}) {
  const current = book[target],
    [mode, change] = useState<Policy["mode"]>(current.mode),
    [slots, set] = useState<Slot[]>(
      current.mode === "rotation"
        ? current.slots
        : book.partners.map((p) => ({ id: p.id, days: 7 })),
    ),
    [single, choose] = useState(current.slots[0]?.id ?? book.partners[0]!.id),
    [apply, ask] = useState("");
  const next = book.partners.find((p) => !slots.some((s) => s.id === p.id));
  const plan =
    mode === "single"
      ? [{ id: single, days: 1 }]
      : mode === "shared"
        ? []
        : slots;
  const cycle = plan.flatMap((s) =>
    Array<string>(Math.max(0, Math.min(31, Math.floor(s.days) || 0))).fill(
      s.id,
    ),
  );
  return (
    <form
      className="fn-stack"
      onSubmit={(e) => {
        e.preventDefault();
        void save({
          action: "plan",
          mode,
          slots: plan,
          target: target === "sales" && apply === "yes" ? "both" : target,
        });
      }}
    >
      <div className="fn-row">
        {(["single", "shared", "rotation"] as const).map((m) => (
          <button
            key={m}
            type="button"
            aria-pressed={mode === m}
            onClick={() => {
              change(m);
              ask("");
            }}
          >
            {t[m]}
          </button>
        ))}
      </div>
      {mode === "single" && (
        <label>
          {t.choose}
          <select value={single} onChange={(e) => choose(e.target.value)}>
            {book.partners.map((p) => (
              <option value={p.id} key={p.id}>
                {p.name} · {p.username}
              </option>
            ))}
          </select>
        </label>
      )}
      {mode === "rotation" && (
        <>
          {slots.map((slot, i) => (
            <div className="fn-slot" key={slot.id}>
              <strong>
                {i + 1} · {person(book, slot.id)}
              </strong>
              <label>
                {t.days}
                <input
                  type="number"
                  required
                  min={1}
                  max={31}
                  value={slot.days || ""}
                  onChange={(e) =>
                    set(
                      slots.map((s) =>
                        s === slot ? { ...s, days: Number(e.target.value) } : s,
                      ),
                    )
                  }
                />
              </label>
              <button
                type="button"
                aria-label={t.earlier}
                disabled={!i}
                onClick={() => {
                  const a = slots.slice();
                  a.splice(i, 1);
                  a.splice(i - 1, 0, slot);
                  set(a);
                }}
              >
                ↑
              </button>
              <button
                type="button"
                aria-label={t.remove}
                disabled={slots.length < 2}
                onClick={() => set(slots.filter((s) => s !== slot))}
              >
                ×
              </button>
            </div>
          ))}
          {next && (
            <select
              aria-label={t.another}
              value=""
              onChange={(e) => set([...slots, { id: e.target.value, days: 7 }])}
            >
              <option value="" disabled>
                {t.another}
              </option>
              {book.partners
                .filter((p) => !slots.some((s) => s.id === p.id))
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
            </select>
          )}
          <strong>{t.calendar}</strong>
          <div className="fn-calendar">
            {Array.from({ length: book.days }, (_, i) => {
              const id = cycle[i % cycle.length] ?? "";
              return (
                <span
                  key={i}
                  title={person(book, id)}
                  data-tone={slots.findIndex((s) => s.id === id) % 4}
                >
                  {i + 1}
                  <small>{person(book, id)}</small>
                </span>
              );
            })}
          </div>
        </>
      )}
      <p>
        {t.planHelp}{" "}
        {current.until && t.until + " " + current.until.slice(0, 7)}
      </p>
      {target === "sales" && (
        <label>
          {t.apply}
          <select value={apply} required onChange={(e) => ask(e.target.value)}>
            <option value="">—</option>
            <option value="yes">{t.yes}</option>
            <option value="no">{t.no}</option>
          </select>
        </label>
      )}
      <button className="fn-primary">{t.planSave}</button>
    </form>
  );
}
