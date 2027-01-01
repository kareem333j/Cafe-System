import { Upload } from "./Upload.js";
import type {
  Destination,
  ItemDetails,
  MenuItem,
  MenuCategory,
  MenuCommand,
} from "@cafe/contracts";
import { useState, useRef, useLayoutEffect, useMemo } from "react";
import { amount, decimal, Picture, State } from "./fields.js";
import { m, bulkText as b } from "./ar.js";
export type Editing = { item?: MenuItem; copy: boolean };
export type EditorDraft = {
  details: ItemDetails;
  price: string;
  section: string;
  sizes: { name: string; price: string }[];
  extras: (Omit<ItemDetails["extras"][number], "price"> & {
    price: string;
    slot: number;
  })[];
  groups: (Omit<NonNullable<ItemDetails["groups"]>[number], "members"> & {
    members: number[];
  })[];
  pairs: number[][];
};
type Props = {
  batch?: {
    review: (value: boolean) => void;
    seed: ItemDetails;
    price: string;
    resume: EditorDraft | undefined;
    remember: (value: EditorDraft) => void;
    number: number;
  };
  photoPath: string;
  denied: () => void;
  initial: Editing;
  categories: MenuCategory[];
  destinations: Destination[];
  category: string;
  current: string;
  sourceId: string;
  blocked: boolean;
  cancel: () => void;
  save: (command: MenuCommand, destination?: Destination) => void;
};
const empty: ItemDetails = {
  name: "",
  price: 0,
  state: "available",
  sizes: [],
  extras: [],
  description: "",
  station: "bar",
  image: "",
  notes: true,
};
export function Editor({
  batch,
  photoPath,
  denied,
  initial: { item, copy },
  categories,
  destinations,
  category,
  current,
  sourceId,
  blocked,
  cancel,
  save,
}: Props) {
  const [reviewing, review] = useState(false);
  const start = batch?.seed ?? item?.details ?? empty;
  const resume = batch?.resume;
  const [details, set] = useState(resume?.details ?? start),
    [price, setPrice] = useState(
      resume?.price ?? batch?.price ?? (item ? decimal(start.price) : ""),
    ),
    [section, setSection] = useState(
      resume?.section || item?.category || category || categories[0]?.id || "",
    ),
    [destination, to] = useState(""),
    [error, fail] = useState("");
  const [sizes, resize] = useState(
      resume?.sizes ??
        start.sizes.map((s) => ({ ...s, price: decimal(s.price) })),
    ),
    [extras, modify] = useState(
      resume?.extras ??
        start.extras.map((o, slot) => ({
          ...o,
          slot,
          price: decimal(o.price),
        })),
    );
  const nextSlot = useRef(Math.max(-1, ...extras.map((o) => o.slot)) + 1);
  const [groups, setGroups] = useState(
    () =>
      resume?.groups ??
      (start.groups ?? []).map((g) => ({
        ...g,
        members: g.members.map((n) =>
          start.extras.findIndex((o) => o.name === n),
        ),
      })),
  );
  const [pairs, setPairs] = useState<number[][]>(
    () =>
      resume?.pairs ??
      (start.conflicts ?? []).map((pair) =>
        pair.map((name) => start.extras.findIndex((o) => o.name === name)),
      ),
  );
  const state = useMemo(
    () => ({ details, section, price, sizes, extras, groups, pairs }),
    [details, section, price, sizes, extras, groups, pairs],
  );
  const previous = useRef(state);
  useLayoutEffect(() => {
    if (batch && state !== previous.current) {
      previous.current = state;
      batch.remember(state);
    }
  }, [state, batch]);
  const ordinary = extras.filter((o) => !o.group);
  const sugar = extras.filter((o) => o.group === "sugar");
  function sugarChoice(name: string) {
    return {
      name,
      price: "0",
      slot: nextSlot.current++,
      group: "sugar" as const,
      limit: 1,
      available: true,
    };
  }
  const patch = (p: Partial<ItemDetails>) => set({ ...details, ...p });
  function submit() {
    if (reviewing) return;
    const conflicts: [string, string][] = [];
    for (const pair of pairs) {
      const left = extras.find((o) => o.slot === pair[0])?.name.trim();
      const right = extras.find((o) => o.slot === pair[1])?.name.trim();
      if (
        !left ||
        !right ||
        left === right ||
        conflicts.some((p) => p.includes(left) && p.includes(right))
      ) {
        fail(m.conflictError);
        return;
      }
      conflicts.push([left, right]);
    }
    if (
      extras.some((o) => o.group === "milk") &&
      new Set(extras.map((o) => o.name.trim().toLowerCase())).size !==
        extras.length
    ) {
      fail(m.milkError);
      return;
    }
    if (
      sugar.length &&
      (!sugar.some((o) => o.available) ||
        new Set(extras.map((o) => o.name.trim().toLowerCase())).size !==
          extras.length)
    ) {
      fail(m.sugarError);
      return;
    }
    if (
      groups.some(
        (g) =>
          !g.name.trim() ||
          !g.members.length ||
          g.minimum > g.maximum ||
          g.free > g.maximum ||
          ordinary.reduce(
            (sum, o) =>
              sum + (o.available && g.members.includes(o.slot) ? o.limit : 0),
            0,
          ) < g.minimum,
      ) ||
      new Set(groups.map((g) => g.name.trim().toLowerCase())).size !==
        groups.length
    ) {
      fail(m.groupError);
      return;
    }
    try {
      const data = {
        ...details,
        ...(conflicts.length || start.conflicts ? { conflicts } : {}),
        price: amount(price),
        sizes: sizes.map((s) => ({ ...s, price: amount(s.price) })),
        extras: extras.map((o) => ({
          name: o.name,
          limit: o.limit,
          available: o.available,
          ...(o.group ? { group: o.group } : {}),
          price: amount(o.price),
        })),
        ...(groups.length || start.groups
          ? {
              groups: groups.map((g) => ({
                ...g,
                members: g.members.map(
                  (id) =>
                    ordinary.find((o) => o.slot === id)?.name.trim() ?? "",
                ),
              })),
            }
          : {}),
      };
      if (copy && item) {
        const target = destinations.find((d) => d.branch_id === destination);
        if (!target) {
          fail(m.targetError);
          return;
        }
        save(
          {
            kind: "copy",
            id: item.id,
            version: item.version,
            source: sourceId,
            changes: JSON.stringify(data) === JSON.stringify(start) ? {} : data,
          },
          target,
        );
      } else if (item)
        save({
          kind: "product",
          id: item.id,
          version: item.version,
          category: section,
          details: data,
        });
      else save({ kind: "product", category: section, details: data });
    } catch {
      fail(m.invalid);
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <fieldset disabled={blocked}>
        <div className="editor-top">
          <h2>
            {batch
              ? b.row + " " + batch.number + " · " + (details.name || m.add)
              : copy
                ? m.copy
                : item
                  ? m.change
                  : m.add}
          </h2>
          <button
            type="button"
            onClick={() => {
              if (
                !batch ||
                (!resume && !reviewing) ||
                window.confirm(b.cancelRow)
              )
                cancel();
            }}
          >
            {m.cancel}
          </button>
        </div>
        {copy && (
          <div className="note">
            <b>
              {m.copyFrom} {current}
            </b>
            <p>{m.independent}</p>
            <label>
              {m.destination}
              <select
                required
                name="destination"
                value={destination}
                onChange={(e) => to(e.target.value)}
              >
                <option value="">{m.choose}</option>
                {destinations.map((d) => (
                  <option key={d.branch_id} value={d.branch_id}>
                    {d.name} · {d.branch_id}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
        <div className="grid">
          <section>
            <h3>{m.examples}</h3>
            <label>
              {m.name}
              <input
                name="product"
                required
                maxLength={100}
                value={details.name}
                onChange={(e) => patch({ name: e.target.value })}
              />
            </label>
            <label>
              {m.category}
              <select
                disabled={copy}
                value={section}
                onChange={(e) => setSection(e.target.value)}
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <div className="pair">
              <label>
                {m.price}
                <input
                  required
                  name="price"
                  inputMode="decimal"
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                />
              </label>
              <label>
                {m.availability}
                <State
                  value={details.state}
                  change={(state) => patch({ state })}
                />
              </label>
            </div>
            <label>
              {m.description}
              <input
                name="description"
                maxLength={500}
                value={details.description}
                onChange={(e) => patch({ description: e.target.value })}
              />
            </label>
            <label>
              {m.station}
              <select
                value={details.station}
                onChange={(e) =>
                  patch({
                    station: e.target.value === "bar" ? "bar" : "kitchen",
                  })
                }
              >
                <option value="bar">{m.bar}</option>
                <option value="kitchen">{m.kitchen}</option>
              </select>
            </label>
            <label className="tick">
              <input
                type="checkbox"
                checked={details.notes}
                onChange={(e) => patch({ notes: e.target.checked })}
              />
              {m.notes}
            </label>
            <label>
              {m.images}
              <select
                name="image"
                disabled={reviewing}
                value={details.image}
                onChange={(e) => patch({ image: e.target.value })}
              >
                <option value="">{m.none}</option>
                {details.image.includes(":") && (
                  <option value={details.image}>{m.selectedPhoto}</option>
                )}
                {(
                  ["latte", "cappuccino", "cheesecake", "croissant"] as const
                ).map((k) => (
                  <option key={k} value={k}>
                    {m[k]}
                  </option>
                ))}
              </select>
            </label>
            {!copy && (
              <Upload
                path={photoPath}
                initial={start.image}
                value={details.image}
                change={(image) => patch({ image })}
                review={(v) => {
                  review(v);
                  batch?.review(v);
                }}
                denied={denied}
              />
            )}
            {details.image && !reviewing && (
              <div className="samples">
                {[96, 160, 320].map((w) => (
                  <Picture
                    path={photoPath}
                    key={details.image + w}
                    item={details}
                    width={w}
                  />
                ))}
              </div>
            )}
          </section>
          <section>
            <h3>{m.sizes}</h3>
            <p>{m.unit}</p>
            {sizes.map((s, i) => (
              <div className="choices" key={i}>
                <label>
                  {m.size}
                  <input
                    name="size"
                    required
                    maxLength={70}
                    value={s.name}
                    onChange={(e) =>
                      resize(
                        sizes.map((v, j) =>
                          i === j ? { ...v, name: e.target.value } : v,
                        ),
                      )
                    }
                  />
                </label>
                <label>
                  {m.newPrice}
                  <input
                    name="sizePrice"
                    inputMode="decimal"
                    required
                    value={s.price}
                    onChange={(e) =>
                      resize(
                        sizes.map((v, j) =>
                          i === j ? { ...v, price: e.target.value } : v,
                        ),
                      )
                    }
                  />
                </label>
                <button
                  type="button"
                  onClick={() => resize(sizes.filter((_, j) => i !== j))}
                >
                  {m.remove}
                </button>
              </div>
            ))}
            <button
              type="button"
              className="plus"
              disabled={sizes.length >= 60}
              onClick={() => resize([...sizes, { name: "", price: "" }])}
            >
              ＋ {m.addSize}
            </button>
            <div className="sugar-editor">
              <h3>{m.sugar}</h3>
              <p>{m.sugarHelp}</p>
              {!sugar.length ? (
                <button
                  type="button"
                  className="plus"
                  disabled={extras.length > 57}
                  onClick={() =>
                    modify([...extras, ...m.sugarDefaults.map(sugarChoice)])
                  }
                >
                  {m.enableSugar}
                </button>
              ) : (
                <>
                  {extras.map((o, i) => {
                    if (o.group !== "sugar") return null;
                    const change = (value: Partial<typeof o>) =>
                      modify(
                        extras.map((v, j) =>
                          j === i ? { ...v, ...value } : v,
                        ),
                      );
                    return (
                      <div className="choices" key={i}>
                        <label>
                          {m.sugarLabel}
                          <input
                            name="sugarChoice"
                            required
                            maxLength={70}
                            value={o.name}
                            onChange={(e) => change({ name: e.target.value })}
                          />
                        </label>
                        <label className="tick">
                          <input
                            type="checkbox"
                            checked={o.available}
                            onChange={(e) =>
                              change({ available: e.target.checked })
                            }
                          />
                          {m.available}
                        </label>
                        <button
                          type="button"
                          onClick={() =>
                            modify(extras.filter((_, j) => j !== i))
                          }
                        >
                          {m.remove}
                        </button>
                      </div>
                    );
                  })}
                  <button
                    type="button"
                    disabled={extras.length >= 60}
                    onClick={() => modify([...extras, sugarChoice("")])}
                  >
                    {m.addSugar}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      modify(extras.filter((o) => o.group !== "sugar"))
                    }
                  >
                    {m.disableSugar}
                  </button>
                </>
              )}
            </div>
            <div className="sugar-editor">
              <h3>{m.milk}</h3>
              <p>{m.milkHelp}</p>

              {extras.map((o, i) => {
                if (o.group !== "milk") return null;
                const update = (p: Partial<typeof o>) =>
                  modify(extras.map((v, j) => (i === j ? { ...v, ...p } : v)));
                return (
                  <div className="choices" key={i}>
                    <label>
                      {m.milk}
                      <input
                        name="milkName"
                        required
                        maxLength={70}
                        value={o.name}
                        onChange={(e) => update({ name: e.target.value })}
                      />
                    </label>
                    <label>
                      {m.milkPrice}
                      <input
                        name="milkPrice"
                        inputMode="decimal"
                        required
                        value={o.price}
                        onChange={(e) => update({ price: e.target.value })}
                      />
                    </label>
                    <label className="tick">
                      <input
                        type="checkbox"
                        checked={o.available}
                        onChange={(e) =>
                          update({ available: e.target.checked })
                        }
                      />
                      {m.available}
                    </label>
                    <button
                      type="button"
                      onClick={() => modify(extras.filter((_, j) => i !== j))}
                    >
                      {m.remove}
                    </button>
                  </div>
                );
              })}
              <button
                type="button"
                disabled={extras.length >= 60}
                onClick={() =>
                  modify([
                    ...extras,
                    {
                      name: "",
                      slot: nextSlot.current++,
                      group: "milk",
                      price: "",
                      limit: 1,
                      available: true,
                    },
                  ])
                }
              >
                {m.addMilk}
              </button>
            </div>
          </section>
          <section>
            <h3>{m.extras}</h3>
            {extras.map((o, i) => {
              if (o.group) return null;
              const update = (p: Partial<typeof o>) =>
                modify(extras.map((v, j) => (i === j ? { ...v, ...p } : v)));
              return (
                <div className="choices" key={i}>
                  <label>
                    {m.extra}
                    <input
                      name="extra"
                      required
                      maxLength={70}
                      value={o.name}
                      onChange={(e) => update({ name: e.target.value })}
                    />
                  </label>
                  <label>
                    {m.newPrice}
                    <input
                      name="extraPrice"
                      inputMode="decimal"
                      required
                      value={o.price}
                      onChange={(e) => update({ price: e.target.value })}
                    />
                  </label>
                  <label>
                    {m.limit}
                    <input
                      type="number"
                      required
                      min="1"
                      max="99"
                      value={o.limit || ""}
                      onChange={(e) =>
                        update({ limit: Number(e.target.value) })
                      }
                    />
                  </label>
                  <label className="tick">
                    <input
                      type="checkbox"
                      checked={o.available}
                      onChange={(e) => update({ available: e.target.checked })}
                    />
                    {m.available}
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      modify(extras.filter((_, j) => i !== j));
                      setGroups(
                        groups.map((g) => ({
                          ...g,
                          members: g.members.filter((id) => id !== o.slot),
                        })),
                      );
                    }}
                  >
                    {m.remove}
                  </button>
                </div>
              );
            })}
            <button
              type="button"
              className="plus"
              disabled={extras.length >= 60}
              onClick={() =>
                modify([
                  ...extras,
                  {
                    slot: nextSlot.current++,
                    name: "",
                    price: "0",
                    limit: 1,
                    available: true,
                  },
                ])
              }
            >
              ＋ {m.addExtra}
            </button>
          </section>
          <section>
            <h3>{m.groups}</h3>
            {groups.map((g, i) => {
              const patchGroup = (part: Partial<typeof g>) =>
                setGroups(
                  groups.map((v, j) => (i === j ? { ...v, ...part } : v)),
                );
              return (
                <section className="sugar-editor" key={i}>
                  <label>
                    {m.groupName}
                    <input
                      name="groupName"
                      required
                      maxLength={70}
                      value={g.name}
                      onChange={(e) => patchGroup({ name: e.target.value })}
                    />
                  </label>
                  <div className="choices">
                    {(["minimum", "maximum", "free"] as const).map((k) => (
                      <label key={k}>
                        {k === "free" ? m.freeCount : m[k]}
                        <input
                          type="number"
                          name={k}
                          required
                          min={k === "maximum" ? 1 : 0}
                          max={99}
                          value={Number.isNaN(g[k]) ? "" : g[k]}
                          onChange={(e) =>
                            patchGroup({ [k]: e.target.valueAsNumber })
                          }
                        />
                      </label>
                    ))}
                  </div>
                  <p>{m.groupHelp}</p>
                  {ordinary.map((o) => (
                    <label className="tick" key={o.slot}>
                      <input
                        type="checkbox"
                        name="groupMember"
                        checked={g.members.includes(o.slot)}
                        disabled={
                          !o.name.trim() ||
                          groups.some(
                            (v) => v !== g && v.members.includes(o.slot),
                          )
                        }
                        onChange={(e) =>
                          patchGroup({
                            members: e.target.checked
                              ? [...g.members, o.slot]
                              : g.members.filter((id) => id !== o.slot),
                          })
                        }
                      />
                      {o.name || m.extra}
                    </label>
                  ))}
                  <p>
                    {m.priority} ·{" "}
                    {g.members
                      .map((id) => ordinary.find((o) => o.slot === id)?.name)
                      .join("، ")}
                  </p>
                  <button
                    type="button"
                    onClick={() => setGroups(groups.filter((_, j) => j !== i))}
                  >
                    {m.removeGroup}
                  </button>
                </section>
              );
            })}
            <button
              type="button"
              className="plus"
              disabled={ordinary.length <= groups.length}
              onClick={() =>
                setGroups([
                  ...groups,
                  { name: "", minimum: 0, maximum: 1, free: 0, members: [] },
                ])
              }
            >
              {m.addGroup}
            </button>
            <h3>{m.conflicts}</h3>
            <p>{m.conflictHelp}</p>
            {pairs.map((pair, i) => (
              <div className="choices conflict-editor" key={i}>
                {pair.map((id, k) => (
                  <label key={k}>
                    {k ? m.conflictSecond : m.conflictFirst}
                    <select
                      required
                      name={k ? "conflictRight" : "conflictLeft"}
                      value={extras.some((o) => o.slot === id) ? id : ""}
                      onChange={(e) =>
                        setPairs(
                          pairs.map((p, j) =>
                            i !== j
                              ? p
                              : p.map((n, index) =>
                                  index === k ? Number(e.target.value) : n,
                                ),
                          ),
                        )
                      }
                    >
                      <option value="" disabled>
                        —
                      </option>
                      {extras.map((o) => (
                        <option
                          key={o.slot}
                          value={o.slot}
                          disabled={!o.name.trim() || pair[1 - k] === o.slot}
                        >
                          {o.name}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
                <button
                  type="button"
                  onClick={() => setPairs(pairs.filter((_, j) => j !== i))}
                >
                  {m.remove}
                </button>
              </div>
            ))}
            <button
              type="button"
              className="plus"
              disabled={extras.length < 2}
              onClick={() => setPairs([...pairs, [-1, -1]])}
            >
              {m.addConflict}
            </button>
          </section>
        </div>
        {error && (
          <p role="alert" className="bad">
            {error}
          </p>
        )}
        <button disabled={reviewing} className="primary store">
          {batch ? b.applyRow : copy ? m.confirmCopy : m.save}
        </button>
      </fieldset>
    </form>
  );
}
