import { ChoicePreview } from "./ChoicePreview.js";
import { ar as labels } from "../../app/ar.js";
import { f } from "../floor/ar.js";
import { Releases } from "./Releases.js";
import type {
  BranchMenu,
  MenuCommand,
  Destination,
  PlaceSetup,
} from "@cafe/contracts";
import { useEffect, useState, useRef } from "react";
import { Failure, request } from "../tenancy/api.js";
import { Editor, type Editing } from "./Editor.js";
import { decimal, Picture, State } from "./fields.js";
import { m } from "./ar.js";
type Props = {
  place: PlaceSetup;
  initial: string;
  scope: string;
  back: (id: string, next?: "overview" | "floor") => void;
  denied: () => void;
  logout: () => void;
};
type Attempt = {
  body: MenuCommand;
  target?: Destination | undefined;
  key: string;
};
export function Catalog(props: Props) {
  const [id, open] = useState(props.initial);
  return <Workspace {...props} key={id} id={id} open={open} />;
}
function Workspace({
  place,
  id,
  scope,
  open,
  back,
  denied,
  logout,
}: Props & { id: string; open: (id: string) => void }) {
  const branch = place.branches.find((b) => b.id === id)!;
  const [releases, setReleases] = useState(false);
  const [code, enter] = useState(""),
    [menu, setMenu] = useState<BranchMenu>(),
    [preview, view] = useState(false),
    [category, pick] = useState(""),
    [search, filter] = useState(""),
    [editing, edit] = useState<Editing>(),
    [message, tell] = useState(""),
    [busy, wait] = useState(true),
    [pending, retry] = useState<Attempt>(),
    [name, rename] = useState("");
  const lock = useRef(false);
  const path = (d?: Destination) =>
    (d?.grant ?? scope) + "/catalog/" + (d?.branch_id ?? id);
  async function run(customer: boolean, attempt?: Attempt) {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    tell("");
    let saved = false;
    try {
      if (attempt) {
        await request(path(attempt.target), attempt.body, attempt.key);
        saved = true;
        retry(undefined);
        edit(undefined);
        rename("");
        tell(attempt.target ? m.copied + " " + attempt.target.name : m.saved);
      }
      view(customer);
      setMenu(undefined);
      const data = await request<BranchMenu>(
        path(),
        undefined,
        undefined,
        customer,
      );
      if (data.branch !== id) {
        denied();
        return;
      }
      setMenu(data);
      if (!data.categories.some((c) => c.id === category)) pick("");
    } catch (e) {
      const status = e instanceof Failure ? e.status : 0;
      if (status === 403 || status === 401) {
        denied();
        return;
      }
      if (status === 409 || status === 404 || status === 400) {
        retry(undefined);
        tell(status === 400 ? m.invalid : m.incompatible);
      } else {
        if (!saved) retry(attempt);
        tell(saved ? m.saved + " · " + m.reload : m.offline);
      }
    } finally {
      wait(false);
      lock.current = false;
    }
  }
  useEffect(() => {
    void run(false);
  }, []);
  useEffect(() => {
    if (!editing && !pending && !name) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [editing, pending, name]);
  function save(body: MenuCommand, target?: Destination) {
    void run(false, { body, target, key: crypto.randomUUID() });
  }
  const blocked = busy || !!pending;
  const leave = () => !(editing || name) || window.confirm(m.leave);
  if (releases)
    return (
      <Releases
        branch={branch.name}
        id={id}
        path={path()}
        denied={denied}
        back={() => {
          setReleases(false);
          void run(false);
        }}
      />
    );
  const destinations = place.owner
    ? place.branches.flatMap((b) =>
        b.id && b.id !== id
          ? [{ branch_id: b.id, name: b.name, grant: scope }]
          : [],
      )
    : (menu?.destinations ?? []);
  const selected = menu?.categories.find((c) => c.id === category);
  const items =
    menu?.items.filter(
      (i) =>
        (!category || category === i.category) &&
        i.details.name.toLowerCase().includes(search.trim().toLowerCase()),
    ) ?? [];
  return (
    <div className="layout catalog">
      <aside>
        <div className="mark">{place.name}</div>
        <p>{m.menu}</p>
        <button
          disabled={blocked}
          onClick={() => {
            if (leave()) back(id, "overview");
          }}
        >
          {labels.overview}
        </button>
        <button
          disabled={blocked}
          onClick={() => {
            if (leave()) back(id);
          }}
        >
          {m.settings}
        </button>
        <strong aria-current="page">{m.menu}</strong>
        <button
          disabled={blocked}
          onClick={() => {
            if (leave()) back(id, "floor");
          }}
        >
          {f.title}
        </button>
        <label>
          {m.current}
          <select
            disabled={blocked}
            value={id}
            onChange={(e) => {
              if (leave()) open(e.target.value);
            }}
          >
            {place.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} · {b.id?.slice(0, 6)}
              </option>
            ))}
          </select>
        </label>
        <details>
          <summary>{m.addId}</summary>
          <small dir="ltr">{id}</small>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const b = place.branches.find(
                (b) => b.id === code.trim().toLowerCase(),
              );
              if (!b?.id) tell(m.idError);
              else if (leave()) open(b.id);
            }}
          >
            <label>
              {m.addId}
              <input
                dir="ltr"
                required
                value={code}
                onChange={(e) => enter(e.target.value)}
              />
            </label>
            <button disabled={blocked}>{m.open}</button>
          </form>
        </details>
        <button
          className="exit"
          disabled={busy}
          onClick={() => {
            if (leave()) logout();
          }}
        >
          {m.logout}
        </button>
      </aside>
      <main>
        <header>
          <div>
            <h1>
              {preview ? m.preview : m.menu} · {branch.name}
            </h1>
            <p>{m.local}</p>
            {!preview && <p>{m.draftLabel}</p>}
          </div>
          {!editing && (
            <div className="actions">
              {!preview && (
                <button
                  disabled={blocked || !!name || !menu}
                  onClick={() => setReleases(true)}
                >
                  {m.releases}
                </button>
              )}
              <button
                disabled={blocked}
                onClick={() => {
                  if (leave()) {
                    rename("");
                    filter("");
                    pick("");
                    void run(!preview);
                  }
                }}
              >
                {preview ? m.back : m.preview}
              </button>
              {!preview && (
                <button
                  className="primary"
                  disabled={blocked || !menu?.categories.length}
                  onClick={() => {
                    tell("");
                    edit({ copy: false });
                  }}
                >
                  ＋ {m.add}
                </button>
              )}
            </div>
          )}
        </header>
        <div role="status">
          {busy ? m.busy : message}
          {!busy && pending && (
            <button onClick={() => void run(false, pending)}>{m.retry}</button>
          )}
          {!blocked && (!menu || message === m.incompatible) && (
            <button
              onClick={() => {
                if (leave()) {
                  edit(undefined);
                  rename("");
                  void run(preview);
                }
              }}
            >
              {m.reload}
            </button>
          )}
        </div>
        {menu &&
          (editing ? (
            <Editor
              photoPath={path() + "/photos"}
              denied={denied}
              initial={editing}
              categories={menu.categories}
              destinations={destinations}
              category={category}
              current={branch.name}
              sourceId={id}
              blocked={blocked}
              cancel={() => {
                edit(undefined);
                tell("");
              }}
              save={save}
            />
          ) : (
            <fieldset disabled={blocked}>
              <section className="filters">
                <div className="actions">
                  <button
                    className={!category ? "selected" : ""}
                    onClick={() => pick("")}
                  >
                    {m.all}
                  </button>
                  {menu.categories.map((c) => (
                    <button
                      className={category === c.id ? "selected" : ""}
                      key={c.id}
                      onClick={() => pick(c.id)}
                    >
                      {c.name}
                    </button>
                  ))}
                </div>
                <input
                  type="search"
                  aria-label={m.filter}
                  placeholder={m.filter}
                  value={search}
                  onChange={(e) => filter(e.target.value)}
                />
                {!preview && (
                  <form
                    className="actions"
                    onSubmit={(e) => {
                      e.preventDefault();
                      save({ kind: "category", name });
                    }}
                  >
                    <input
                      required
                      name="category"
                      maxLength={100}
                      placeholder={m.noCategory}
                      aria-label={m.noCategory}
                      value={name}
                      onChange={(e) => rename(e.target.value)}
                    />
                    <button>{m.newCategory}</button>
                    {selected && (
                      <button
                        type="button"
                        disabled={!name.trim()}
                        onClick={() =>
                          save({
                            kind: "category",
                            name,
                            id: selected.id,
                            version: selected.version,
                          })
                        }
                      >
                        {m.rename}
                      </button>
                    )}
                  </form>
                )}
              </section>
              {!items.length && (
                <p className="empty">
                  {!preview && !menu.categories.length ? m.first : m.noProducts}
                </p>
              )}
              {!!items.length && (
                <div className="columns">
                  <span>{m.name}</span>
                  <span>{m.category}</span>
                  <span>{m.prices}</span>
                  <span>{m.station}</span>
                  <span>{m.availability}</span>
                  <span>{preview ? m.previewChoices : m.edit}</span>
                </div>
              )}
              {items.map((item) => {
                const d = item.details;
                return (
                  <article key={item.id} className="product">
                    <Picture key={d.image} path={path() + "/photos"} item={d} />
                    <div className="info">
                      <p>
                        {
                          menu.categories.find((c) => c.id === item.category)
                            ?.name
                        }
                      </p>
                      <h2>{d.name}</h2>
                      <span>{m[d.station]}</span>
                      {d.description && <p>{d.description}</p>}
                      {d.allergens && (
                        <p>
                          {m.allergens} · {d.allergens}
                        </p>
                      )}
                      <strong>
                        {d.sizes.length
                          ? d.sizes
                              .map((s) => s.name + " " + decimal(s.price))
                              .join(" / ")
                          : decimal(d.price)}{" "}
                        {m.money}
                      </strong>
                      {d.conflicts?.map(([a, b], i) => (
                        <p key={i}>
                          {m.incompatible} · {a} + {b}
                        </p>
                      ))}
                      {d.groups?.map((g) => (
                        <p key={g.name}>
                          {g.name} · {m.groupRange} {g.minimum} {m.upTo}{" "}
                          {g.maximum} · {m.freeCount} {g.free} · {m.priority} ·{" "}
                          {g.members.join("، ")}
                        </p>
                      ))}
                      {d.extras.map((o) => (
                        <p key={o.name}>
                          {o.group ? m[o.group] + " · " : ""}
                          {o.name} ·{" "}
                          {o.available
                            ? decimal(o.price) + " " + m.money
                            : m.unavailable}
                          {o.allergens &&
                            " · " + m.milkStatement + " · " + o.allergens}
                        </p>
                      ))}
                    </div>
                    {preview ? (
                      <>
                        <b className={"state " + d.state}>{m[d.state]}</b>
                        <ChoicePreview item={item} path={path() + "/photos"} />
                      </>
                    ) : (
                      <div className="actions">
                        <State
                          value={d.state}
                          change={(state) =>
                            save({
                              kind: "state",
                              id: item.id,
                              version: item.version,
                              state,
                            })
                          }
                        />
                        <button
                          onClick={() => {
                            tell("");
                            edit({ item, copy: false });
                          }}
                        >
                          {m.edit}
                        </button>
                        <button
                          disabled={!destinations.length}
                          title={destinations.length ? m.copy : m.empty}
                          onClick={() => {
                            tell("");
                            edit({ item, copy: true });
                          }}
                        >
                          {m.copy}
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}
            </fieldset>
          ))}
      </main>
    </div>
  );
}
