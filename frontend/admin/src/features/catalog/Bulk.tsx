import { useState, useRef, useMemo, useEffect } from "react";
import type { BranchMenu } from "@cafe/contracts";
import { Failure, request } from "../tenancy/api.js";
import { usePosition } from "../../app/position.js";
import { decimal, State } from "./fields.js";
import { Editor } from "./Editor.js";
import { m, bulkText as b } from "./ar.js";
import {
  rowDetails,
  storageKey,
  load,
  limit,
  issues,
  indexMenu,
  pasted,
  command,
  row,
  type Draft,
  type Row,
} from "./batch.js";
import "./bulk.css";
import { native, legacyStation, stationDraft } from "./stationDraft.js";

type Props = {
  path: string;
  menu: BranchMenu;
  category: string;
  branch: string;
  denied: () => void;
  close: (count?: number) => void;
};
function Icon({ type }: { type: "copy" | "delete" | "edit" }) {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      stroke="currentColor"
      fill="none"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {type === "copy" ? (
        <>
          <rect x="8" y="8" width="13" height="13" rx="3" />
          <path d="M15 5V4a1 1 0 0 0-1-1H5a2 2 0 0 0-2 2v9a1 1 0 0 0 1 1h1" />
        </>
      ) : (
        <path
          d={
            type === "delete"
              ? "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"
              : "M3 7h10m4 0h4M3 17h4m4 0h10M13 4h4v6h-4zM7 14h4v6H7z"
          }
        />
      )}
    </svg>
  );
}
export default function Bulk({
  path,
  menu,
  category,
  branch,
  denied,
  close,
}: Props) {
  usePosition({ bulk: "true" });
  const key = storageKey(path);
  const [initial] = useState(() =>
    load(key, category || menu.categories[0]?.id || ""),
  );
  const raw = useRef(initial.raw);
  const [writing, write] = useState(false);
  const [draft, set] = useState(initial.draft),
    [storage, warn] = useState<string>(initial.error),
    [message, tell] = useState(""),
    [busy, wait] = useState(false),
    [review, reviewing] = useState(false),
    [undo, removed] = useState<{ index: number; row: Row }>();
  const { rows, pending, expanded } = draft;
  const index = useMemo(() => indexMenu(menu), [menu]);
  const errors = useMemo(() => issues(rows, index), [rows, index]);
  const bad = errors.filter(Boolean).length;
  const frozen = busy || !!pending;
  const locked = storage === b.conflict || storage === b.damaged;
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    function stale(e: StorageEvent) {
      if ((e.key === key || e.key === null) && e.newValue !== raw.current)
        warn(b.conflict);
    }
    function guard(e: BeforeUnloadEvent) {
      if (storage === b.lost || review || writing) e.preventDefault();
    }
    window.addEventListener("storage", stale);
    window.addEventListener("beforeunload", guard);
    return () => {
      window.removeEventListener("storage", stale);
      window.removeEventListener("beforeunload", guard);
    };
  }, [key, storage, review, writing]);
  async function persist(next: Draft | null) {
    try {
      if (localStorage.getItem(key) !== raw.current) {
        warn(b.conflict);
        return false;
      }
      const before = raw.current;
      const value = next ? JSON.stringify(next) : null;
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
      raw.current = value;
      if (native) {
        write(true);
        try {
          await stationDraft(path, "write", before, value);
        } catch (e) {
          if (raw.current === value) {
            if (before) localStorage.setItem(key, before);
            else localStorage.removeItem(key);
            raw.current = before;
            warn(
              e instanceof Error && e.message === "conflict"
                ? b.conflict
                : b.lost,
            );
          }
          return false;
        } finally {
          if (raw.current === value || raw.current === before) write(false);
        }
      }
      if (raw.current === value) warn("");
      return true;
    } catch {
      warn(b.lost);
      return false;
    }
  }
  function change(next: Draft) {
    set(next);
    tell("");
    void persist(next);
  }
  function patch(index: number, values: Partial<Row>) {
    change({
      ...draft,
      rows: rows.map((r, i) => (i === index ? { ...r, ...values } : r)),
    });
  }
  function focus(index: number) {
    requestAnimationFrame(() =>
      document
        .querySelector<HTMLInputElement>(
          ".bulk-row:nth-child(" + (index + 1) + ") .bulk-name",
        )
        ?.focus(),
    );
  }
  function add(n: number) {
    const count = Math.min(limit - rows.length, n);
    change({
      ...draft,
      rows: [
        ...rows,
        ...Array.from({ length: count }, () => row(draft.category)),
      ],
    });
    focus(rows.length);
  }
  function paste(index: number, text: string) {
    const list = pasted(text, menu, rows[index]!.category);
    if (!list?.length) {
      tell(b.pasteError);
      return;
    }
    const next = rows.slice();
    const old = rows[index]!;
    const replace =
      !old.name &&
      !old.price &&
      !old.description &&
      !old.sizes.length &&
      !old.extras.length &&
      !old.image;
    if (next.length + list.length - Number(replace) > limit) {
      tell(b.limit);
      return;
    }
    next.splice(index, Number(replace), ...list);
    change({
      ...draft,
      rows: next,
      expanded: replace && expanded === old.key ? "" : expanded,
    });
  }
  function leave() {
    if ((review || writing || storage === b.lost) && !window.confirm(m.leave))
      return;
    close();
  }
  async function submit() {
    if (busy || review || locked || (!pending && bad)) return;
    const body = command(rows, !!pending);
    if (new TextEncoder().encode(JSON.stringify(body)).length > 262144) {
      tell(b.tooLarge);
      return;
    }
    const token = pending || crypto.randomUUID();
    const attempt = { ...draft, pending: token };
    wait(true);
    if (!(await persist(attempt))) {
      wait(false);
      return;
    }
    set(attempt);
    tell("");
    try {
      await request(path, body, token);
      if (!(await persist(null))) {
        tell(b.savedElsewhere);
        return;
      }
      if (alive.current) close(rows.length);
    } catch (e) {
      if (e instanceof Failure) {
        if (e.status === 401 || e.status === 403) {
          if (alive.current) denied();
          return;
        }
        if ([400, 404, 409, 413].includes(e.status)) {
          const clean = { rows, category: draft.category, expanded };
          change(clean);
          tell(b.refresh);
          return;
        }
      }
      tell(b.uncertain);
    } finally {
      wait(false);
    }
  }
  const selected = rows.findIndex((r) => r.key === expanded);
  const current = rows[selected];
  if (current && !pending) {
    function finish(next: Row[]) {
      reviewing(false);
      change({ rows: next, category: draft.category, expanded: "" });
      focus(selected);
    }
    return (
      <section className="batch-editor">
        <div className="batch-editor-summary">
          <strong>
            {b.title} / {branch} · {selected + 1} / {rows.length}
          </strong>
          <small role={storage ? "alert" : "status"}>
            {storage ||
              (review
                ? b.uploadHint
                : writing
                  ? b.writing
                  : legacyStation
                    ? b.oldStation
                    : b.local)}
          </small>
        </div>
        <Editor
          key={current.key}
          batch={{
            seed: rowDetails(current),
            price: current.price,
            resume: draft.editor,
            number: selected + 1,
            remember: (editor) => change({ ...draft, editor }),
            review: reviewing,
          }}
          initial={{ copy: false }}
          categories={menu.categories}
          destinations={[]}
          category={current.category}
          current={branch}
          sourceId={menu.branch}
          photoPath={path + "/photos"}
          denied={denied}
          blocked={locked}
          cancel={() => finish(rows)}
          save={(item) => {
            if (item.kind !== "product") return;
            const next = rows.slice();
            next[selected] = {
              ...item.details,
              key: current.key,
              category: item.category,
              price: decimal(item.details.price),
            };
            finish(next);
          }}
        />
      </section>
    );
  }
  const options = menu.categories.map((c) => (
    <option key={c.id} value={c.id}>
      {c.name}
    </option>
  ));
  return (
    <section className="bulk" aria-label={b.title}>
      <div className="bulk-banner">
        <div>
          <small>
            {m.menu} / {branch}
          </small>
          <h2>{b.title}</h2>
          <p>{b.intro}</p>
        </div>
        <button disabled={busy} onClick={leave}>
          {b.close} ←
        </button>
      </div>
      <div className="bulk-summary">
        <strong>
          {b.rows}{" "}
          <bdi dir="ltr">
            {rows.length} / {limit}
          </bdi>
        </strong>
        <span>
          {pending ? "—" : rows.length - bad} {b.ready}
        </span>
        <span>
          {pending ? "—" : bad} {b.review}
        </span>
        <small aria-live="polite">
          {!storage &&
            (writing
              ? b.writing
              : legacyStation
                ? b.oldStation
                : raw.current
                  ? "✓ " + b.local
                  : b.start)}
        </small>
      </div>
      {storage && (
        <p role="alert">
          {storage}{" "}
          {storage === b.damaged && (
            <button
              onClick={async () => {
                if (window.confirm(b.sure) && (await persist(null))) close();
              }}
            >
              {b.discard}
            </button>
          )}
          {storage === b.lost && (
            <button onClick={() => persist(draft)}>{m.retry}</button>
          )}
        </p>
      )}
      <fieldset disabled={frozen || locked}>
        <div className="bulk-tools">
          <label>
            {b.section}
            <select
              value={draft.category}
              onChange={(e) => change({ ...draft, category: e.target.value })}
            >
              {options}
            </select>
          </label>
          <button
            onClick={() => {
              if (window.confirm(b.duplicateConfirm))
                change({
                  ...draft,
                  rows: rows.map((r) => ({ ...r, category: draft.category })),
                });
            }}
          >
            {b.apply}
          </button>
          <small>{b.hint}</small>
        </div>
        <div className="bulk-head">
          <span>#</span>
          <span>{m.name}</span>
          <span>{b.price}</span>
          <span>{m.category}</span>
          <span>{m.station}</span>
          <span>{m.availability}</span>
          <span>{b.details}</span>
        </div>
        <div className="bulk-list">
          {rows.map((r, i) => {
            const open = expanded === r.key,
              error = pending ? "" : errors[i];
            return (
              <div className="bulk-row" key={r.key}>
                <div className="bulk-line">
                  <b>{String(i + 1).padStart(2, "0")}</b>
                  <label>
                    <span>{m.name}</span>
                    <input
                      className="bulk-name"
                      placeholder={b.nameHint}
                      maxLength={100}
                      value={r.name}
                      onChange={(e) => patch(i, { name: e.target.value })}
                      onPaste={(e) => {
                        const text = e.clipboardData.getData("text");
                        if (/[\t\n\r]/.test(text)) {
                          e.preventDefault();
                          paste(i, text);
                        }
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter")
                          e.currentTarget
                            .closest(".bulk-line")
                            ?.querySelector<HTMLInputElement>(".bulk-price")
                            ?.focus();
                      }}
                    />
                  </label>
                  <label>
                    <span>{b.price}</span>
                    <input
                      className="bulk-price"
                      dir="ltr"
                      inputMode="decimal"
                      placeholder="0.00"
                      maxLength={16}
                      value={r.price}
                      onChange={(e) => patch(i, { price: e.target.value })}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          if (i + 1 < rows.length) focus(i + 1);
                          else if (rows.length < limit) add(1);
                        }
                      }}
                    />
                  </label>
                  <label>
                    <span>{m.category}</span>
                    <select
                      value={r.category}
                      onChange={(e) => patch(i, { category: e.target.value })}
                    >
                      {!index.ids.has(r.category) && (
                        <option value={r.category}>{b.badCategory}</option>
                      )}
                      {options}
                    </select>
                  </label>
                  <label>
                    <span>{m.station}</span>
                    <select
                      value={r.station}
                      onChange={(e) =>
                        patch(i, {
                          station:
                            e.target.value === "kitchen" ? "kitchen" : "bar",
                        })
                      }
                    >
                      <option value="bar">{m.bar}</option>
                      <option value="kitchen">{m.kitchen}</option>
                    </select>
                  </label>
                  <label>
                    <span>{m.availability}</span>
                    <State
                      value={r.state}
                      change={(state) => patch(i, { state })}
                    />
                  </label>
                  <div className="bulk-actions">
                    <button
                      title={b.custom}
                      aria-label={b.custom}
                      className="bulk-custom"
                      disabled={review}
                      onClick={() => {
                        change({ ...draft, expanded: r.key });
                        window.scrollTo(0, 0);
                      }}
                    >
                      <Icon type="edit" />
                      {b.custom}
                      {r.image && <i />}
                    </button>
                    <button
                      title={b.duplicateRow}
                      aria-label={b.duplicateRow}
                      disabled={rows.length >= limit || review}
                      onClick={() => {
                        const next = rows.slice();
                        next.splice(i + 1, 0, {
                          ...r,
                          key: crypto.randomUUID(),
                          name: "",
                        });
                        change({ ...draft, rows: next });
                        focus(i + 1);
                      }}
                    >
                      <Icon type="copy" />
                    </button>
                    <button
                      title={b.delete}
                      aria-label={b.delete}
                      disabled={review}
                      onClick={() => {
                        removed({ index: i, row: r });
                        change({
                          ...draft,
                          expanded: open ? "" : expanded,
                          rows:
                            rows.length === 1
                              ? [row(draft.category)]
                              : rows.filter((v) => v !== r),
                        });
                      }}
                    >
                      <Icon type="delete" />
                    </button>
                  </div>
                </div>
                {error && (r.name || r.price || error === b.badCategory) && (
                  <small className="bulk-error">{error}</small>
                )}
                {(r.sizes.length > 0 || r.extras.length > 0) && (
                  <button
                    className="bulk-choices"
                    onClick={() => change({ ...draft, expanded: r.key })}
                  >
                    {m.sizes} · {r.sizes.length}　{m.extras} · {r.extras.length}
                    　{m.groups} · {r.groups?.length ?? 0}
                  </button>
                )}
              </div>
            );
          })}
        </div>
        <div className="bulk-tools">
          <button disabled={rows.length >= limit} onClick={() => add(1)}>
            ＋ {b.more}
          </button>
          <button disabled={rows.length > limit - 5} onClick={() => add(5)}>
            ＋ {b.five}
          </button>
          {undo && (
            <button
              disabled={rows.length >= limit}
              onClick={() => {
                const next = rows.slice();
                if (
                  rows.length === 1 &&
                  !rows[0]!.name &&
                  !rows[0]!.price &&
                  !rows[0]!.description &&
                  !rows[0]!.sizes.length &&
                  !rows[0]!.extras.length &&
                  !rows[0]!.image
                )
                  next.splice(0, 1, undo.row);
                else next.splice(undo.index, 0, undo.row);
                removed(undefined);
                change({ ...draft, rows: next });
              }}
            >
              {b.restore}
            </button>
          )}
          <button
            className="bulk-clear"
            disabled={review}
            onClick={async () => {
              if (window.confirm(b.sure) && (await persist(null))) close();
            }}
          >
            {b.discard}
          </button>
        </div>
      </fieldset>
      <div className="bulk-bottom">
        <div aria-live="polite">
          {message ||
            (review
              ? b.checkImage
              : pending && !busy
                ? b.uncertain
                : bad
                  ? b.incomplete
                  : b.publish)}
        </div>
        <button
          className="primary"
          disabled={locked || busy || review || (!pending && !!bad)}
          onClick={() => void submit()}
        >
          {busy ? b.saving : pending ? b.retry : b.save + " · " + rows.length}
        </button>
      </div>
    </section>
  );
}
