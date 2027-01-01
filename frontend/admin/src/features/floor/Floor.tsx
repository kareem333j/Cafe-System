import { last, usePosition } from "../../app/position.js";
import { ar as labels } from "../../app/ar.js";
import { m } from "../catalog/ar.js";
import { useEffect, useRef, useState } from "react";
import type { FloorPlan, FloorChange, FloorCommand } from "@cafe/contracts";
import { request, Failure } from "../tenancy/api.js";
import { f } from "./ar.js";
type Props = {
  scope: string;
  branch: string;
  title: string;
  tenant: string;
  back: (next?: "overview" | "catalog") => void;
  logout: () => void;
  denied: () => void;
};
type Attempt = { body: FloorCommand; key: string };
export function Floor({
  scope,
  branch,
  title,
  tenant,
  back,
  logout,
  denied,
}: Props) {
  const path = scope + "/floor/" + branch;
  const [plan, set] = useState<FloorPlan>(),
    [pending, retry] = useState<Attempt>(),
    [busy, wait] = useState(true),
    [msg, tell] = useState(""),
    [area, choose] = useState(""),
    [name, rename] = useState(""),
    [filter, pick] = useState(""),
    [failed, fail] = useState(false),
    [epoch, tick] = useState(0);
  const lock = useRef(false);
  async function load(attempt?: Attempt) {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    tell("");
    let saved = false;
    try {
      if (attempt) {
        await request(path, attempt.body, attempt.key);
        saved = true;
        retry(undefined);
        tell(f.saved);
        if (attempt.body.kind === "area") {
          rename("");
          choose("");
        }
      }
      const result = await request<FloorPlan>(path);
      if (result.branch !== branch) {
        denied();
        return;
      }
      if (!plan && last.areaId)
        pick(result.areas.find((a) => a.id === last.areaId)?.name ?? "");
      set(result);
      fail(false);
      tick((n) => n + 1);
    } catch (e) {
      const status = e instanceof Failure ? e.status : 0;
      if (status === 403 || status === 401) {
        denied();
        return;
      }
      if (status === 409 || status === 400) {
        retry(undefined);
        tell(status === 409 ? f.conflict : f.invalid);
      } else {
        if (!saved) retry(attempt);
        else set(undefined);
        tell(saved ? f.saved + " · " + f.refresh : f.offline);
      }
    } finally {
      lock.current = false;
      wait(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  function save(change: FloorChange) {
    if (plan)
      void load({
        body: { ...change, version: plan.version },
        key: crypto.randomUUID(),
      });
  }
  const frozen = busy || !!pending;
  usePosition({ areaId: plan?.areas.find((a) => a.name === filter)?.id ?? "" });
  const tables = plan?.tables.filter((t) => !filter || t.area === filter) ?? [];
  function label(id: string | null, heading: string) {
    const code = plan?.codes.find((c) => c.table === id);
    const url = code?.token ? location.origin + "/menu/#" + code.token : "";
    return (
      <div className={"sticker " + (url ? "valid" : "")}>
        <div className="paper">
          <b>
            {tenant} · {title}
          </b>
          <h2>{heading}</h2>
          {url && code ? (
            <>
              <img
                width="182"
                height="182"
                alt={heading}
                src={"/api/v1/management/" + path + "/" + code.id + "/"}
                onError={() => fail(true)}
              />
              <p>{f.scan}</p>
              <a href={url} target="_blank" rel="noreferrer">
                {f.open}
              </a>
              <small dir="ltr">{url}</small>
            </>
          ) : (
            <p>{f.revoked}</p>
          )}
        </div>
        <div className="actions">
          {code ? (
            <>
              {(["replace", "revoke"] as const).map((kind) => (
                <button
                  key={kind}
                  onClick={() => {
                    if (confirm(f.confirm)) save({ kind, code: code.id });
                  }}
                >
                  {f[kind]}
                </button>
              ))}
            </>
          ) : (
            <button onClick={() => save({ kind: "issue", table: id })}>
              {f.issue}
            </button>
          )}
        </div>
      </div>
    );
  }
  function print() {
    const images = Array.from(
      document.querySelectorAll<HTMLImageElement>(".paper img"),
    );
    if (!images.length || images.some((i) => !i.complete || !i.naturalWidth)) {
      tell(f.loadingPrint);
      return;
    }
    window.print();
  }
  return (
    <div className="layout floor">
      <aside>
        <div className="mark">{tenant}</div>
        <p>{title}</p>
        <button disabled={frozen} onClick={() => back("overview")}>
          {labels.overview}
        </button>
        <button disabled={frozen} onClick={() => back()}>
          {f.settings}
        </button>
        <button disabled={frozen} onClick={() => back("catalog")}>
          {m.menu}
        </button>
        <strong aria-current="page">{f.title}</strong>
        <h3>{f.modes}</h3>
        {(["fixed", "shared"] as const).map((mode) => (
          <button
            key={mode}
            disabled={frozen || !plan}
            aria-pressed={mode === plan?.mode}
            className={mode === plan?.mode ? "selected" : ""}
            onClick={() => {
              if (mode !== plan?.mode && confirm(f.switchMode))
                save({ kind: "mode", mode });
            }}
          >
            {f[mode]}
          </button>
        ))}
        <button className="exit" disabled={busy} onClick={logout}>
          {f.logout}
        </button>
      </aside>
      <main>
        <div className="adm-mode-strip screen-only">
          <span>{f.modes}:</span>
          {(["fixed", "shared"] as const).map((mode) => (
            <button
              key={mode}
              type="button"
              disabled={frozen || !plan}
              aria-pressed={mode === plan?.mode}
              className={mode === plan?.mode ? "selected" : ""}
              onClick={() => {
                if (mode !== plan?.mode && confirm(f.switchMode))
                  save({ kind: "mode", mode });
              }}
            >
              {f[mode]}
            </button>
          ))}
        </div>
        <header>
          <div>
            <h1>
              {f.title} · {title}
            </h1>
            <p>{plan?.mode === "shared" ? f.sharedHelp : f.fixedHelp}</p>
          </div>
          <div className="actions">
            <button disabled={frozen} onClick={() => void load()}>
              {f.refresh}
            </button>
            <button
              className="primary"
              disabled={frozen || !plan?.codes.length || failed}
              onClick={print}
            >
              {f.print}
            </button>
          </div>
        </header>
        {["localhost", "127.0.0.1"].includes(location.hostname) && (
          <p className="warning">{f.local}</p>
        )}
        <div role="status">
          {busy ? f.loading : failed ? f.failed : msg}
          {pending && !busy && (
            <button onClick={() => void load(pending)}>{f.retry}</button>
          )}
        </div>
        {plan && (
          <fieldset disabled={frozen}>
            <div className="grid floor-tools">
              <section>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    save({ kind: "area", name });
                  }}
                >
                  <label>
                    {f.areaName}
                    <input
                      name="areaName"
                      required
                      maxLength={60}
                      value={name}
                      onChange={(e) => rename(e.target.value)}
                    />
                  </label>
                  <button>{f.addArea}</button>
                </form>
              </section>
              <section>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const data = new FormData(e.currentTarget);
                    save({
                      kind: "batch",
                      area: String(data.get("area")),
                      start: Number(data.get("start")),
                      count: Number(data.get("count")),
                    });
                  }}
                >
                  <label>
                    {f.area}
                    <select
                      name="area"
                      required
                      value={area || plan.areas.at(-1)?.id || ""}
                      onChange={(e) => choose(e.target.value)}
                    >
                      {plan.areas.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="pair">
                    <label>
                      {f.start}
                      <input
                        key={plan.tables.length}
                        type="number"
                        required
                        name="start"
                        min={1}
                        max={9999}
                        defaultValue={(plan.tables.at(-1)?.number ?? 0) + 1}
                      />
                    </label>
                    <label>
                      {f.count}
                      <input
                        required
                        type="number"
                        name="count"
                        min={1}
                        max={100}
                        defaultValue={1}
                      />
                    </label>
                  </div>
                  <p>{f.batch}</p>
                  <button className="primary" disabled={!plan.areas.length}>
                    {f.add}
                  </button>
                </form>
              </section>
            </div>
            <div className="line floor-filter">
              <b>
                {f.total} · {tables.length}
              </b>
              <nav aria-label={f.area}>
                <button
                  type="button"
                  aria-pressed={!filter}
                  onClick={() => pick("")}
                >
                  {f.all}
                </button>
                {plan.areas.map((a) => (
                  <button
                    type="button"
                    key={a.id}
                    aria-pressed={filter === a.name}
                    onClick={() => pick(a.name)}
                  >
                    {a.name}
                  </button>
                ))}
              </nav>
            </div>
            {!tables.length && <p className="empty">{f.none}</p>}
            <div className="stickers" key={epoch}>
              {plan.mode === "shared" && label(null, f.shared)}
              {tables.map((t) => (
                <article key={t.id}>
                  <strong className={t.busy ? "occupied" : "free"}>
                    {t.busy ? f.busy : f.available}
                  </strong>
                  {plan.mode === "fixed" ? (
                    label(t.id, t.area + " · " + f.table + " " + t.number)
                  ) : (
                    <h2>
                      {t.area} · {f.table} {t.number}
                    </h2>
                  )}
                </article>
              ))}
            </div>
          </fieldset>
        )}
      </main>
    </div>
  );
}
