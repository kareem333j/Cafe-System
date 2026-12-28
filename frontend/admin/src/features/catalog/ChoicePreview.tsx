import { useEffect, useRef, useState } from "react";
import {
  estimateUnit,
  choiceConflict,
  groupUsage,
  selectMilk,
  choiceAllergens,
  selectSugar,
  type MenuItem,
} from "@cafe/contracts";
import { Picture, decimal } from "./fields.js";
import { m } from "./ar.js";

export function ChoicePreview({
  item,
  path,
}: {
  item: MenuItem;
  path: string;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (open) modal.current?.showModal();
  }, [open]);
  if (!item.orderable) return null;
  return (
    <>
      <button
        className="inspect"
        type="button"
        onClick={() => {
          setOpen(true);
        }}
      >
        {m.previewChoices}
      </button>
      <dialog
        className="choice-preview"
        ref={modal}
        aria-label={item.details.name}
        onClose={() => setOpen(false)}
      >
        {open && (
          <Choices
            item={item}
            path={path}
            close={() => modal.current?.close()}
          />
        )}
      </dialog>
    </>
  );
}
function Choices({
  item,
  path,
  close,
}: {
  item: MenuItem;
  path: string;
  close: () => void;
}) {
  const d = item.details;
  const [size, select] = useState(d.sizes[0]?.name ?? "");
  const [extras, setExtras] = useState<Record<string, number>>({});
  const sugar = d.extras.filter((o) => o.group === "sugar"),
    milk = d.extras.filter((o) => o.group === "milk"),
    optional = d.extras.filter(
      (o) => !o.group && !d.groups?.some((g) => g.members.includes(o.name)),
    );
  const groups = (d.groups ?? []).map((group) => ({
    group,
    ...groupUsage(group, d.extras, extras),
  }));
  const clash = choiceConflict(d, extras);
  const missing = groups.find((s) => s.count < s.group.minimum);
  const price = estimateUnit(item, { id: item.id, size, extras, quantity: 1 });
  function change(name: string, n: number) {
    const next = { ...extras, [name]: n };
    if (!n) delete next[name];
    setExtras(next);
  }
  return (
    <>
      <div className="choice-scroll">
        <header>
          <h2>{d.name}</h2>
          <button type="button" onClick={close}>
            {m.cancel}
          </button>
        </header>
        {d.description && <p>{d.description}</p>}
        {!milk.length && d.allergens && (
          <p>
            {m.allergens} · {d.allergens}
          </p>
        )}
        <Picture path={path} item={d} width={320} />
        {!!d.sizes.length && (
          <fieldset className="preview-sizes">
            <legend>{m.size}</legend>
            {d.sizes.map((s) => (
              <label key={s.name}>
                <input
                  type="radio"
                  name="previewSize"
                  checked={size === s.name}
                  onChange={() => select(s.name)}
                />
                {s.name} · {decimal(s.price)} {m.money}
              </label>
            ))}
          </fieldset>
        )}
        {!!sugar.length && (
          <fieldset className="preview-sizes">
            <legend>
              {m.sugar} · {m.free}
            </legend>
            {sugar.map((o) => (
              <label key={o.name}>
                <input
                  type="radio"
                  name="previewSugar"
                  disabled={!o.available}
                  checked={Object.hasOwn(extras, o.name)}
                  onChange={() => setExtras(selectSugar(extras, sugar, o.name))}
                />
                {o.name}
                {!o.available && " · " + m.unavailable}
              </label>
            ))}
          </fieldset>
        )}
        {!!milk.length && (
          <fieldset className="preview-sizes">
            <legend>{m.milk}</legend>
            {[{ name: "", price: 0, available: true }, ...milk].map((o) => (
              <label key={o.name}>
                <input
                  type="radio"
                  name="previewMilk"
                  disabled={!o.available}
                  checked={
                    o.name
                      ? Object.hasOwn(extras, o.name)
                      : !milk.some((v) => Object.hasOwn(extras, v.name))
                  }
                  onChange={() => setExtras(selectMilk(extras, milk, o.name))}
                />
                {o.name || m.originalMilk}
                {!o.available ? (
                  <span>{m.unavailable}</span>
                ) : o.price ? (
                  <span>
                    <bdi dir="ltr">+{decimal(o.price)}</bdi> {m.money}
                  </span>
                ) : null}
              </label>
            ))}
            <p aria-live="polite">
              {m.allergens} · {choiceAllergens(d, extras)}
            </p>
          </fieldset>
        )}
        {groups.map(({ group, count, remaining, rows }) => (
          <fieldset key={group.name}>
            <legend>
              {group.name} · {m.groupRange} {group.minimum} {m.upTo}{" "}
              {group.maximum}
            </legend>
            {group.free > 0 && (
              <small>
                {m.priority} · {m.freeCount} {group.free}
              </small>
            )}
            <p aria-live="polite">
              {m.selectedUnits} {count} / {group.maximum} · {m.remainingFree}{" "}
              {remaining}
            </p>
            {rows.map(({ choice, quantity, free, charge }) => (
              <label key={choice.name}>
                <span>
                  {choice.name}
                  <br />
                  <small>
                    {!choice.available ? (
                      m.unavailable
                    ) : (
                      <>
                        {group.free > 0 && m.afterFree + " · "}
                        {decimal(choice.price)} {m.money}
                        {quantity > 0 &&
                          (quantity === free ? (
                            " · " + m.free
                          ) : (
                            <>
                              <br />
                              {free > 0 && free + " " + m.free + " · "}
                              {m.extraTotal} {decimal(charge)} {m.money}
                            </>
                          ))}
                      </>
                    )}
                  </small>
                </span>
                {choice.available && (
                  <select
                    aria-label={choice.name}
                    value={quantity}
                    onChange={(e) =>
                      change(choice.name, Number(e.target.value))
                    }
                  >
                    {Array.from(
                      {
                        length:
                          Math.min(
                            choice.limit,
                            group.maximum - count + quantity,
                          ) + 1,
                      },
                      (_, n) => (
                        <option key={n} value={n}>
                          {n}
                        </option>
                      ),
                    )}
                  </select>
                )}
              </label>
            ))}
          </fieldset>
        ))}
        {!!optional.length && (
          <fieldset>
            <legend>{m.extras}</legend>
            {optional.map((o) => {
              const count = Object.hasOwn(extras, o.name)
                ? (extras[o.name] ?? 0)
                : 0;
              return (
                <label key={o.name}>
                  <span>{o.name}</span>
                  <span>
                    {!o.available
                      ? m.unavailable
                      : o.price
                        ? decimal(o.price) + " " + m.money
                        : m.free}
                  </span>
                  {o.available &&
                    (o.limit === 1 ? (
                      <input
                        type="checkbox"
                        checked={!!count}
                        onChange={(e) =>
                          change(o.name, e.target.checked ? 1 : 0)
                        }
                      />
                    ) : (
                      <select
                        value={count}
                        onChange={(e) => change(o.name, Number(e.target.value))}
                      >
                        {Array.from({ length: o.limit + 1 }, (_, n) => (
                          <option key={n} value={n}>
                            {n}
                          </option>
                        ))}
                      </select>
                    ))}
                </label>
              );
            })}
          </fieldset>
        )}
        <p>{d.notes ? m.notesOn : m.notesOff}</p>
        <p>{m.previewOnly}</p>
      </div>
      <output>
        {m.estimate} ·{" "}
        {clash
          ? m.incompatible + " · " + clash.join(" + ") + " · " + m.resolve
          : price === undefined
            ? sugar.length && !sugar.some((o) => Object.hasOwn(extras, o.name))
              ? m.sugarPrompt
              : missing
                ? m.missingGroup + " " + missing.group.name
                : m.unavailable
            : decimal(price) + " " + m.money}
      </output>
    </>
  );
}
