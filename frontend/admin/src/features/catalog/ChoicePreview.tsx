import { useEffect, useRef, useState } from "react";
import {
  estimateUnit,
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
    optional = d.extras.filter((o) => !o.group);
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
        {price === undefined
          ? sugar.length
            ? m.sugarPrompt
            : m.unavailable
          : decimal(price) + " " + m.money}
      </output>
    </>
  );
}
