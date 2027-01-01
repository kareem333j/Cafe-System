import { last, usePosition } from "./position.js";
import { useState, useEffect, useRef, type FormEvent } from "react";
import { request, Failure } from "../features/tenancy/api.js";
import { ar as t, teamText as a } from "./ar.js";
type Flag = keyof typeof a.permissions;
type Member = {
  id: number;
  version: number;
  username: string;
  archived: boolean;
  editable: boolean;
  flags: Record<Flag, boolean>;
};
function role(name: string) {
  return {
    active: true,
    can_receive_orders: name === "cashier",
    can_collect: name === "cashier",
    can_create_orders: name === "cashier",
    can_search_history: name === "cashier",
    can_prepare_bar: name === "bar" || name === "cashier",
    can_prepare_kitchen: name === "kitchen" || name === "cashier",
    can_handoff: name === "handoff" || name === "cashier",
  };
}
export function Team({
  path,
  branch,
  exit,
}: {
  path: string;
  branch: string;
  exit: () => void;
}) {
  const [filter, filterBy] = useState(""),
    [bin, showBin] = useState(last.bin === "true");

  const [rows, set] = useState<Member[]>([]),
    [selected, choose] = useState<Member>(),
    [flags, change] = useState(role("")),
    [busy, wait] = useState(true),
    [message, tell] = useState("");
  usePosition({ bin: String(bin), member: String(selected?.id ?? "") });
  const restore = useRef(last.member);
  const form = useRef<HTMLFormElement>(null),
    attempt = useRef(crypto.randomUUID());
  function pick(member?: Member) {
    attempt.current = crypto.randomUUID();
    choose(member);
    change(member?.flags ?? role(""));
    form.current?.reset();
    tell("");
  }
  async function load() {
    wait(true);
    try {
      const { members } = await request<{ members: Member[] }>(path);
      set(members);
      if (restore.current) {
        const member = members.find(
          (m) => String(m.id) === restore.current && !m.archived,
        );
        restore.current = undefined;
        if (member) pick(member);
      }
    } catch {
      set([]);
      tell(a.changed);
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    void load();
  }, [path]);
  async function archive(member: Member) {
    if (
      busy ||
      (!member.archived && !window.confirm(member.username + " · " + a.confirm))
    )
      return;
    wait(true);
    try {
      await request(
        path,
        { id: member.id, version: member.version, archived: !member.archived },
        crypto.randomUUID(),
      );
      pick();
      tell(a.saved);
      await load();
    } catch {
      tell(a.changed);
    } finally {
      wait(false);
    }
  }
  const visible = rows.filter(
    (r) =>
      r.archived === bin &&
      r.username.toLowerCase().includes(filter.trim().toLowerCase()),
  );
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const data = new FormData(e.currentTarget);
    const body = selected
      ? {
          id: selected.id,
          version: selected.version,
          flags,
          ...(selected.editable
            ? {
                username: data.get("username"),
                ...(data.get("password")
                  ? { password: data.get("password") }
                  : {}),
              }
            : {}),
        }
      : {
          username: data.get("username"),
          password: data.get("password"),
          flags,
        };
    wait(true);
    tell("");
    try {
      await request(path, body, attempt.current);
      pick();
      tell(a.saved);
      await load();
    } catch (err) {
      tell(err instanceof Failure && err.status === 422 ? a.bad : a.changed);
    } finally {
      wait(false);
    }
  }
  return (
    <main className="team">
      <header>
        <div>
          <h1>{a.title}</h1>
          <p>{branch}</p>
        </div>
        <button disabled={busy} onClick={exit}>
          {a.cancel}
        </button>
      </header>
      <div className="team-grid">
        <section>
          <div className="line">
            <h2>
              {a.staff} · {visible.length}
            </h2>
            <button
              disabled={busy}
              onClick={() => {
                pick();
                void load();
              }}
            >
              {a.refresh}
            </button>
          </div>
          <div className="roles">
            {[false, true].map((b) => (
              <button
                key={String(b)}
                disabled={busy}
                aria-pressed={b === bin}
                onClick={() => {
                  pick();
                  showBin(b);
                  filterBy("");
                }}
              >
                {b ? a.bin : a.all}
              </button>
            ))}
          </div>
          <input
            type="search"
            aria-label={a.search}
            placeholder={a.search}
            value={filter}
            onChange={(e) => filterBy(e.target.value)}
          />
          {!busy && !visible.length && <p>{rows.length ? a.none : a.empty}</p>}
          {visible.map((r) => (
            <div className="line" key={r.id}>
              <div>
                <strong>{r.username}</strong>
                <p>{r.flags.active ? a.live : a.off}</p>
              </div>
              <div className="roles">
                {!bin && (
                  <button disabled={busy} onClick={() => pick(r)}>
                    {a.edit}
                  </button>
                )}
                <button
                  className={bin ? "" : "remove-member"}
                  disabled={busy}
                  onClick={() => void archive(r)}
                >
                  {bin ? a.restore : a.erase}
                </button>
              </div>
            </div>
          ))}
          <button disabled={busy} onClick={() => pick()}>
            ＋ {a.add}
          </button>
        </section>
        <form
          ref={form}
          onSubmit={save}
          onChange={() => {
            attempt.current = crypto.randomUUID();
          }}
        >
          <fieldset key={selected?.id ?? "new"} disabled={busy}>
            <h2>{selected?.username ?? a.add}</h2>
            {selected && !selected.editable && <p>{a.protected}</p>}
            {(!selected || selected.editable) && (
              <>
                <p>{a.hint}</p>
                <label>
                  {t.username}
                  <input
                    name="username"
                    defaultValue={selected?.username ?? ""}
                    required
                    maxLength={150}
                    autoComplete="off"
                  />
                </label>
                <label>
                  {selected ? a.reset : t.password}
                  <input
                    type="password"
                    name="password"
                    autoComplete="new-password"
                    minLength={8}
                    placeholder={selected ? a.keep : undefined}
                    required={!selected}
                    maxLength={128}
                  />
                </label>
              </>
            )}
            <h3>{a.role}</h3>
            <div className="roles">
              {(["cashier", "bar", "kitchen", "handoff"] as const).map((k) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => {
                    change(role(k));
                    attempt.current = crypto.randomUUID();
                  }}
                >
                  {a[k]}
                </button>
              ))}
            </div>
            <div className="permission-grid">
              {(Object.keys(a.permissions) as Flag[]).map((k) => (
                <label key={k} className="team-check">
                  <input
                    type="checkbox"
                    checked={flags[k]}
                    onChange={(e) =>
                      change({
                        ...flags,
                        [k]: e.target.checked,
                        ...([
                          "can_collect",
                          "can_create_orders",
                          "can_search_history",
                        ].includes(k) && e.target.checked
                          ? { can_receive_orders: true }
                          : k === "can_receive_orders" && !e.target.checked
                            ? {
                                can_collect: false,
                                can_create_orders: false,
                                can_search_history: false,
                              }
                            : {}),
                      })
                    }
                  />
                  {a.permissions[k]}
                </label>
              ))}
            </div>
            <button className="primary">{selected ? a.update : a.add}</button>
          </fieldset>
          <p role="status">{busy ? t.loading : message}</p>
        </form>
      </div>
    </main>
  );
}
