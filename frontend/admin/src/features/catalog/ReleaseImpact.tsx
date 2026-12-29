import { useState } from "react";
import type { MenuItem, ReleaseReview } from "@cafe/contracts";
import { m } from "./ar.js";
import { decimal, Picture } from "./fields.js";

function prices(item?: MenuItem) {
  const entries = new Map<string, number>();
  if (!item) return entries;
  const d = item.details;
  entries.set(m.plainPrice, d.price);
  for (const s of d.sizes) entries.set(m.size + " · " + s.name, s.price);
  for (const o of d.extras) entries.set(m.extra + " · " + o.name, o.price);
  return entries;
}
function money(value?: number) {
  return value === undefined ? m.missing : decimal(value) + " " + m.money;
}
function differences({ current, candidate }: ReleaseReview) {
  const old = new Map(current?.items.map((i) => [i.id, i]));
  const next = new Map(candidate.items.map((i) => [i.id, i]));
  return [...new Set([...old.keys(), ...next.keys()])].flatMap((id) => {
    const left = old.get(id),
      right = next.get(id);
    const before = prices(left),
      after = prices(right);
    return [...new Set([...before.keys(), ...after.keys()])]
      .filter((k) => before.get(k) !== after.get(k))
      .map((key) => ({
        id,
        key,
        name: right?.details.name ?? left?.details.name,
        previous: before.get(key),
        price: after.get(key),
        state: right?.details.state,
      }));
  });
}
const modes = ["priceChanges", "stockReview", "phonePreview"] as const;
type Mode = (typeof modes)[number];
export function ReleaseImpact({
  data,
  branch,
  path,
}: {
  data: ReleaseReview;
  branch: string;
  path: string;
}) {
  const [mode, select] = useState<Mode>("priceChanges");
  const changes = differences(data);
  const items = data.candidate.items;
  const visible = items.filter((i) => i.details.state !== "hidden");
  return (
    <section className="release-impact">
      <div className="impact-controls">
        {modes.map((k) => (
          <button
            key={k}
            type="button"
            aria-pressed={mode === k}
            onClick={() => select(k)}
          >
            {m[k]}
          </button>
        ))}
      </div>
      <div className="impact-body">
        <h2>
          {m.impactTitle} · {branch}
        </h2>
        <p>
          {mode === "priceChanges"
            ? m.impactHelp
            : mode === "stockReview"
              ? m.liveHelp
              : m.phoneHelp}
        </p>
        {mode === "priceChanges" &&
          (changes.length ? (
            <table aria-label={m.priceChanges}>
              <thead>
                <tr>
                  <th>{m.impactItem}</th>
                  <th>{m.before}</th>
                  <th>{m.after}</th>
                  <th>{m.stockReview}</th>
                </tr>
              </thead>
              <tbody>
                {changes.map((r) => (
                  <tr key={r.id + ":" + r.key}>
                    <th scope="row">
                      {r.name}
                      <small>{r.key}</small>
                    </th>
                    <td>{money(r.previous)}</td>
                    <td>
                      <b>{money(r.price)}</b>
                    </td>
                    <td>{r.state ? m[r.state] : m.missing}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p>{m.noPriceChanges}</p>
          ))}
        {mode === "stockReview" &&
          (items.length ? (
            <table aria-label={m.stockReview}>
              <thead>
                <tr>
                  <th>{m.impactItem}</th>
                  <th>{m.stockReview}</th>
                  <th>{m.unavailableOptions}</th>
                </tr>
              </thead>
              <tbody>
                {items.map(({ id, details: d }) => (
                  <tr key={id}>
                    <th scope="row">{d.name}</th>
                    <td>{m[d.state]}</td>
                    <td>
                      {d.extras
                        .filter((o) => !o.available)
                        .map((o) => o.name)
                        .join("، ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p>{m.noProducts}</p>
          ))}
        {mode === "phonePreview" && (
          <div className="release-phone">
            {!visible.length && <p>{m.noProducts}</p>}
            {data.candidate.categories.map((c) => {
              const group = visible.filter((i) => i.category === c.id);
              if (!group.length) return null;
              return (
                <section key={c.id}>
                  <h3>{c.name}</h3>
                  {group.map(({ id, details: d }) => (
                    <div key={id} className="impact-card">
                      <Picture item={d} path={path + "/photos"} />
                      <div>
                        <strong>{d.name}</strong>
                        <p>
                          {d.sizes.length
                            ? d.sizes
                                .map((s) => s.name + " " + money(s.price))
                                .join(" / ")
                            : money(d.price)}
                        </p>
                        {d.state !== "available" && <b>{m[d.state]}</b>}
                      </div>
                    </div>
                  ))}
                </section>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
