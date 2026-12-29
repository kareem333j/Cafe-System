import { useEffect, useRef, useState } from "react";
import type {
  MenuItem,
  ReleaseCommand,
  ReleaseReview,
  ReleaseReceipt,
} from "@cafe/contracts";
import { Failure, request } from "../tenancy/api.js";
import { ReleaseImpact } from "./ReleaseImpact.js";
import { m } from "./ar.js";
import { decimal, Picture } from "./fields.js";

type Props = {
  branch: string;
  id: string;
  path: string;
  denied: () => void;
  back: () => void;
};
type Pending = { body: ReleaseCommand; key: string };
function fields(item: MenuItem, category: string | undefined) {
  const d = item.details;
  return {
    category: [item.category, category],
    name: d.name,
    price: d.price,
    sizes: d.sizes.map((s) => [s.name, s.price]),
    groups: d.groups ?? [],
    conflicts: d.conflicts ?? [],
    extras: d.extras.map((o) => [
      o.name,
      o.price,
      o.limit,
      o.available,
      o.group,
      o.allergens,
    ]),
    description: d.description,
    allergens: d.allergens,
    photo: d.image,
    notes: d.notes,
    station: d.station,
  };
}
function comparison(data: ReleaseReview) {
  const before = new Map(data.current?.items.map((i) => [i.id, i])),
    after = new Map(data.candidate.items.map((i) => [i.id, i]));
  const oldCats = new Map(data.current?.categories.map((c) => [c.id, c.name])),
    newCats = new Map(data.candidate.categories.map((c) => [c.id, c.name]));
  const sections = [...new Set([...oldCats.keys(), ...newCats.keys()])]
    .filter((k) => oldCats.get(k) !== newCats.get(k))
    .map((k) => [oldCats.get(k) ?? m.missing, newCats.get(k) ?? m.missing]);
  const rows = [...new Set([...before.keys(), ...after.keys()])].map((id) => {
    const left = before.get(id),
      right = after.get(id);
    const prev = left ? oldCats.get(left.category) : undefined,
      next = right ? newCats.get(right.category) : undefined;
    const original = left && fields(left, prev),
      proposed = right && fields(right, next);
    const changes =
      original && proposed
        ? (Object.keys(original) as (keyof typeof original)[])
            .filter(
              (k) =>
                JSON.stringify(original[k]) !== JSON.stringify(proposed[k]),
            )
            .map((k) => m[k])
        : [];
    const kind = !left
      ? "additions"
      : !right
        ? "removed"
        : changes.length
          ? "changes"
          : "same";
    return { id, left, right, prev, next, kind, changes };
  });
  return { sections, rows };
}
function Product({
  item,
  category,
  path,
}: {
  item: MenuItem | undefined;
  category: string | undefined;
  path: string;
}) {
  if (!item) return <p className="absent">{m.missing}</p>;
  const d = item.details;
  return (
    <div className="edition-item">
      <Picture key={d.image} path={path + "/photos"} item={d} />
      <div>
        <p>
          {category} · {m[d.state]}
        </p>
        <h2>{d.name}</h2>
        {d.description && <p>{d.description}</p>}
        <b>
          {m.plainPrice} · {decimal(d.price)} {m.money}
        </b>
        {d.sizes.map((s) => (
          <p key={s.name}>
            {m.size} · {s.name} · {decimal(s.price)} {m.money}
          </p>
        ))}
        {d.conflicts?.map(([a, b], i) => (
          <p key={i}>
            {m.incompatible} · {a} + {b}
          </p>
        ))}
        {d.groups?.map((g) => (
          <p key={g.name}>
            {g.name} · {m.groupRange} {g.minimum} {m.upTo} {g.maximum} ·{" "}
            {m.freeCount} {g.free} · {m.priority} · {g.members.join("، ")}
          </p>
        ))}
        {d.extras.map((o) => (
          <p key={o.name}>
            {o.group ? m[o.group] : m.extra} · {o.name} · {decimal(o.price)}{" "}
            {m.money} · {m.limit} {o.limit} ·{" "}
            {o.available ? m.available : m.unavailable}
            {o.allergens && " · " + m.milkStatement + " · " + o.allergens}
          </p>
        ))}
        {d.allergens && (
          <p>
            {m.allergens} · {d.allergens}
          </p>
        )}
        <p>
          {m[d.station]} · {d.notes ? m.withNotes : m.withoutNotes}
        </p>
      </div>
    </div>
  );
}
export function Releases({ branch, id, path, denied, back }: Props) {
  const [data, set] = useState<ReleaseReview>(),
    [source, select] = useState(""),
    [busy, wait] = useState(true),
    [message, tell] = useState(""),
    [pending, retry] = useState<Pending>(),
    [accepted, accept] = useState(false),
    [all, show] = useState(false),
    [stale, block] = useState(false);
  const lock = useRef(false);
  async function load(target: string, attempt?: Pending) {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    tell("");
    accept(false);
    block(false);
    let done = 0;
    try {
      if (attempt) {
        const result = await request<ReleaseReceipt>(
          path + "/releases",
          attempt.body,
          attempt.key,
        );
        done = result.version;
        retry(undefined);
        target = "";
      }
      select(target);
      set(undefined);
      show(false);
      const response = await request<ReleaseReview>(
        path + "/releases" + (target ? "/" + target : ""),
      );
      if (
        response.candidate.branch !== id ||
        (response.current && response.current.branch !== id)
      ) {
        denied();
        return;
      }
      set(response);
      if (done) tell(m.releaseSuccess + " " + done);
    } catch (e) {
      const status = e instanceof Failure ? e.status : 0;
      if (status === 401 || status === 403) {
        denied();
        return;
      }
      if (done) {
        tell(m.releaseSuccess + " " + done + " · " + m.reloadReview);
      } else if (status === 409 || status === 400 || status === 404) {
        block(true);
        retry(undefined);
        tell(status === 409 ? m.stale : m.reviewIssue);
      } else {
        retry(attempt);
        tell(m.offline);
      }
    } finally {
      wait(false);
      lock.current = false;
    }
  }
  useEffect(() => {
    void load("");
  }, []);
  useEffect(() => {
    if (!pending && !busy) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [pending, busy]);
  function commit() {
    if (
      !data ||
      !accepted ||
      stale ||
      pending ||
      !data.changed ||
      !data.candidate.items.length
    )
      return;
    const base = { version: data.version, revision: data.revision };
    const body: ReleaseCommand = source
      ? { ...base, kind: "restore", source }
      : { ...base, kind: "publish", source: null };
    void load(source, { body, key: crypto.randomUUID() });
  }
  const diff = data ? comparison(data) : null;
  const frozen = busy || !!pending;
  return (
    <div className="layout catalog releases">
      <aside>
        <div className="mark">{m.history}</div>
        <p>{branch}</p>
        <small dir="ltr">{id}</small>
        <button disabled={frozen} onClick={back}>
          {m.reviewBack}
        </button>
        <button
          disabled={frozen}
          className={!source ? "selected" : ""}
          onClick={() => void load("")}
        >
          {m.draft}
        </button>
        {data?.history.map((h) => (
          <button
            disabled={frozen}
            key={h.id}
            className={h.id === source ? "selected" : ""}
            onClick={() => void load(h.id)}
          >
            <span>
              {m.edition} {h.version}{" "}
              {h.version === data.version && "· " + m.active}
              <br />
              <small>{new Date(h.created_at).toLocaleString("ar-EG")}</small>
              {h.restored_from && (
                <small>
                  {" "}
                  · {m.sourceVersion} {h.restored_from}
                </small>
              )}
            </span>
          </button>
        ))}
      </aside>
      <main>
        <header>
          <div>
            <h1>
              {m.releases} · {branch}
            </h1>
            <p>{m.releaseNote}</p>
          </div>
          {data && (
            <b>{data.version ? m.active + " " + data.version : m.noLive}</b>
          )}
        </header>
        <div role="status">
          {busy ? m.busy : message}
          {!busy && pending && (
            <button onClick={() => void load(source, pending)}>
              {m.retry}
            </button>
          )}
          {!frozen && (stale || !data) && (
            <button onClick={() => void load(source)}>{m.reloadReview}</button>
          )}
        </div>
        {data && diff && (
          <fieldset disabled={frozen || stale}>
            <ReleaseImpact data={data} branch={branch} path={path} />
            <section className="report">
              <div className="line">
                <h2>
                  {source
                    ? m.sourceVersion +
                      " " +
                      data.history.find((h) => h.id === source)?.version
                    : m.draft}
                </h2>
                <button onClick={() => show(!all)}>
                  {all ? m.differences : m.allItems}
                </button>
              </div>
              <div className="counts">
                {(["additions", "changes", "removed"] as const).map((k) => (
                  <span key={k}>
                    {m[k]}{" "}
                    <strong>
                      {diff.rows.filter((r) => r.kind === k).length}
                    </strong>
                  </span>
                ))}
                <span>
                  {m.categoryDiff} <strong>{diff.sections.length}</strong>
                </span>
              </div>
              {diff.sections.map(([a, b], i) => (
                <p key={i}>
                  {m.category} · {a} ← {b}
                </p>
              ))}
              {!data.candidate.items.length ? (
                <p>{m.emptyDraft}</p>
              ) : (
                !data.changed && <p>{m.unchanged}</p>
              )}
            </section>
            {diff.rows
              .filter((r) => all || r.kind !== "same")
              .map((r) => (
                <article key={r.id} className="compare-release">
                  <div>
                    <h3>{m.before}</h3>
                    <Product item={r.left} category={r.prev} path={path} />
                  </div>
                  <div>
                    <h3>{source ? m.restorePreview : m.after}</h3>
                    {r.changes.length > 0 && (
                      <p className="changed-fields">
                        {m.modified} · {r.changes.join("، ")}
                      </p>
                    )}
                    <Product item={r.right} category={r.next} path={path} />
                  </div>
                </article>
              ))}
            {data.changed && data.candidate.items.length > 0 && (
              <section className="line approval">
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={accepted}
                    onChange={(e) => accept(e.target.checked)}
                  />
                  {m.confirmRelease}
                </label>
                <button
                  className="primary"
                  disabled={!accepted}
                  onClick={commit}
                >
                  {source ? m.restore : m.publish}
                </button>
              </section>
            )}
          </fieldset>
        )}
      </main>
    </div>
  );
}
