import { useState, useRef, useLayoutEffect } from "react";
import type { Employee, Statement, Paper } from "@cafe/contracts";
import { t, kinds, cash, methods } from "./ar.js";
import type { Save } from "./Editor.js";
const paperSizes = {
  A4: [210, 297],
  A5: [148, 210],
  Letter: [216, 279],
  Legal: [216, 356],
} as const;
type Format = keyof typeof paperSizes;
async function logo(file: File) {
  if (
    file.size > 4194304 ||
    !["image/png", "image/jpeg", "image/webp"].includes(file.type)
  )
    throw Error();
  const source = await createImageBitmap(file);
  try {
    const canvas = document.createElement("canvas");
    const scale = Math.min(320 / source.width, 140 / source.height);
    canvas.width = Math.max(16, Math.round(source.width * scale));
    canvas.height = Math.max(16, Math.round(source.height * scale));
    canvas
      .getContext("2d")!
      .drawImage(source, 0, 0, source.width * scale, source.height * scale);
    return canvas.toDataURL("image/webp", 0.94).split(",")[1]!;
  } finally {
    source.close();
  }
}
export default function Print({
  book,
  doPrint,
  company,
  person,
  rows,
  save,
  back,
}: {
  book: Statement;
  doPrint: () => Promise<void>;
  company: string;
  person: Employee | undefined;
  rows: Employee[];
  save: Save;
  back: () => void;
}) {
  const [design, set] = useState<Paper>(
    book.template ?? {
      company,
      title: t.slip,
      report: t.report,
      signature: t.sign,
      footer: t.thanks,
      color: "#125e50",
      layout: "band",
      size: 13,
      logo: "",
      hidden: ["salary", "department"],
    },
  );
  const [orientation, rotate] = useState(design.orientation ?? "portrait"),
    [format, paper] = useState<Format>(design.format ?? "A4"),
    [mono, toggle] = useState(design.mono ?? false),
    [bg, tint] = useState(design.bg ?? "#ffffff"),
    [error, fail] = useState(false),
    [busy, loading] = useState(false),
    [scale, fit] = useState(1);
  const [x, y] = paperSizes[format],
    wide = orientation === "landscape",
    width = wide ? y : x,
    height = wide ? x : y;
  const frame = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = frame.current!;
    const ro = new ResizeObserver(() =>
      fit(
        Math.min(
          1,
          Math.max(0.15, (el.clientWidth - 22) / ((width * 96) / 25.4)),
        ),
      ),
    );
    ro.observe(el);
    return () => ro.disconnect();
  }, [width]);
  const color = mono ? "#1d1d1d" : design.color;
  const labels = {
    department: t.department,
    days: t.days,
    salary: t.salary,
    base: t.base,
    adds: t.plus,
    deductions: t.minus,
    net: t.net,
    status: t.status,
  };
  const hidden = design.hidden ?? [];
  const visible = (key: string) => !hidden.includes(key);
  const keys = (
    ["salary", "base", "adds", "deductions", "net"] as const
  ).filter(visible);
  const paid = person && book.paid[person.id];
  const value = (key: (typeof keys)[number]) =>
    cash(rows.reduce((s, p) => s + p[key], 0));
  return (
    <div className="hr-studio">
      <div className="hr-prefs">
        <div className="hr-tools">
          <button onClick={back}>{t.back}</button>
          <strong>{t.preview}</strong>
        </div>
        <button
          className="hr-primary"
          disabled={busy}
          onClick={() => void doPrint()}
        >
          {t.printNow}
        </button>
        <small>{t.printHint}</small>
        <div className="hr-grid">
          <label>
            {t.paper}
            <select
              value={format}
              onChange={(e) => paper(e.target.value as Format)}
            >
              {Object.keys(paperSizes).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
          <label>
            {t.direction}
            <select
              value={orientation}
              onChange={(e) => rotate(e.target.value)}
            >
              <option value="portrait">{t.portrait}</option>
              <option value="landscape">{t.landscape}</option>
            </select>
          </label>
          <label>
            {t.paperColor}
            <select value={bg} onChange={(e) => tint(e.target.value)}>
              <option value="#ffffff">{t.white}</option>
              <option value="#fff9eb">{t.cream}</option>
              <option value="#f0f7ff">{t.blue}</option>
            </select>
          </label>
          <label>
            {t.size}
            <input
              type="range"
              min="10"
              max="18"
              value={design.size}
              onChange={(e) => set({ ...design, size: +e.target.value })}
            />
          </label>
        </div>
        <label className="hr-check">
          <input
            type="checkbox"
            checked={mono}
            onChange={() => toggle(!mono)}
          />
          {t.mono}
        </label>
        <details>
          <summary>{t.columns}</summary>
          {Object.entries(labels)
            .filter(([k]) => k !== "net")
            .map(([k, label]) => (
              <label className="hr-check" key={k}>
                <input
                  type="checkbox"
                  checked={visible(k)}
                  onChange={() =>
                    set({
                      ...design,
                      hidden: visible(k)
                        ? [...hidden, k]
                        : hidden.filter((v) => v !== k),
                    })
                  }
                />
                {label}
              </label>
            ))}
        </details>
        <strong>{t.template}</strong>
        <label>
          {t.layout}
          <select
            value={design.layout}
            onChange={(e) => set({ ...design, layout: e.target.value })}
          >
            {(["band", "classic", "minimal"] as const).map((k) => (
              <option key={k} value={k}>
                {t[k]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t.color}
          <input
            type="color"
            value={design.color}
            onChange={(e) => set({ ...design, color: e.target.value })}
          />
        </label>
        <label>
          {t.logo}
          <input
            type="file"
            disabled={busy}
            accept="image/jpeg,image/webp,image/png"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              loading(true);
              fail(false);
              void logo(file)
                .then((v) => set((old) => ({ ...old, logo: v })))
                .catch(() => fail(true))
                .finally(() => loading(false));
            }}
          />
        </label>
        {error && <small role="alert">{t.imgFail}</small>}
        {design.logo && (
          <button onClick={() => set({ ...design, logo: "" })}>
            {t.remove}
          </button>
        )}
        {(["company", "title", "report", "footer", "signature"] as const).map(
          (k) => (
            <label key={k}>
              {k === "title" ? t.slip : t[k]}
              <input
                maxLength={k === "footer" ? 240 : k === "signature" ? 80 : 90}
                value={design[k]}
                onChange={(e) => set({ ...design, [k]: e.target.value })}
              />
            </label>
          ),
        )}
        {book.closed ? (
          <small>{t.closedPaper}</small>
        ) : (
          <button
            disabled={busy}
            onClick={() =>
              save({
                ...design,
                format,
                orientation,
                bg,
                mono,
                action: "template",
              })
            }
          >
            {t.savePaper}
          </button>
        )}
      </div>
      <div ref={frame} className="hr-preview">
        <style>
          {"@page { size: " + format + " " + orientation + "; margin: 10mm; }"}
        </style>
        <div
          className={"hr-sheet " + design.layout}
          style={{
            width: width + "mm",
            minHeight: height + "mm",
            zoom: scale,
            fontSize: design.size,
            background: mono ? "white" : bg,
            filter: mono ? "grayscale(1)" : "none",
          }}
        >
          <div
            className="hr-letter"
            style={{
              borderColor: color,
              background:
                design.layout === "band" ? color + "16" : "transparent",
            }}
          >
            {design.logo && (
              <img src={"data:image/webp;base64," + design.logo} alt="" />
            )}
            <div>
              <strong>{design.company}</strong>
              <div>{book.branch}</div>
            </div>
            <b>{person ? design.title : design.report}</b>
          </div>
          <p>
            {book.period} · {book.closed ? t.closed : t.open} · {t.asOf}{" "}
            {book.asOf}
          </p>
          {person ? (
            <>
              <h2>{person.name}</h2>
              <p>
                {person.code} · {person.department} · {person.job} · {t.start}{" "}
                {person.start}
              </p>
              <p>
                {t.salary} {cash(person.salary)} · {t.daily}{" "}
                {cash(person.daily)} · {t.days} {person.days}
              </p>
              <table>
                <thead>
                  <tr>
                    <th>{t.date}</th>
                    <th>{t.notes}</th>
                    <th>{t.gross}</th>
                    <th>{t.minus}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>{book.period}</td>
                    <td>{t.base}</td>
                    <td>{cash(person.base)}</td>
                    <td>—</td>
                  </tr>
                  {person.items
                    .filter((i) => i.applied)
                    .map((i) => (
                      <tr key={i.id}>
                        <td>{i.date}</td>
                        <td>
                          {kinds[i.type]}{" "}
                          {["overtime", "late", "absence"].includes(i.type) &&
                            "× " + i.units}{" "}
                          {i.note}
                        </td>
                        <td>{i.credit ? cash(i.amount) : "—"}</td>
                        <td>{!i.credit ? cash(i.amount) : "—"}</td>
                      </tr>
                    ))}
                  <tr>
                    <th colSpan={2}>{t.total}</th>
                    <th>{cash(person.base + person.adds)}</th>
                    <th>{cash(person.deductions)}</th>
                  </tr>
                </tbody>
              </table>
              {paid && (
                <p>
                  {t.paid} · {paid.date} · {methods[paid.method]} · {paid.note}
                </p>
              )}
            </>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>{t.name}</th>
                  {visible("department") && <th>{t.department}</th>}
                  {visible("days") && <th>{t.days}</th>}
                  {keys.map((k) => (
                    <th key={k}>{labels[k]}</th>
                  ))}
                  {visible("status") && <th>{t.status}</th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id}>
                    <td>
                      {p.name}
                      <br />
                      {p.code}
                    </td>
                    {visible("department") && <td>{p.department}</td>}
                    {visible("days") && <td>{p.days}</td>}
                    {keys.map((k) => (
                      <td key={k}>{cash(p[k])}</td>
                    ))}
                    {visible("status") && (
                      <td>
                        {book.paid[p.id]
                          ? t.paid
                          : book.closed
                            ? t.unpaid
                            : t.open}
                      </td>
                    )}
                  </tr>
                ))}
                <tr>
                  <th
                    colSpan={
                      1 +
                      Number(visible("department")) +
                      Number(visible("days"))
                    }
                  >
                    {t.total} ({rows.length})
                  </th>
                  {keys.map((k) => (
                    <th key={k}>{value(k)}</th>
                  ))}
                  {visible("status") && <td />}
                </tr>
              </tbody>
            </table>
          )}
          <div className="hr-final" style={{ borderColor: color }}>
            {t.net}{" "}
            <b>
              {person ? cash(person.net) : value("net")} {t.egp}
            </b>
          </div>
          <p>{design.footer}</p>
          <p className="hr-sign">{design.signature}</p>
        </div>
      </div>
    </div>
  );
}
