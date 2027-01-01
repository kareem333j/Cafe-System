import { last, usePosition } from "./position.js";
import { useEffect, useState } from "react";
import { webText as web, salesText as s } from "./ar.js";
import { request } from "../features/tenancy/api.js";
type Report = {
  ratings: { id: string; stars: number; note: string }[];
  day: string;
  total: number;
  pending: number;
  count: number;
  shifts: {
    staff: string;
    opened: string;
    closed: string | null;
    count: number;
    total: number;
  }[];
};
const money = (value: number) =>
  String(BigInt(value) / 100n) +
  "." +
  String(value % 100).padStart(2, "0") +
  " " +
  s.cash;
type Daily = { number: number; total: number; count: number };
type Month = { first: string; days: number; daily: Daily[] };
function Monthly({ path }: { path: string }) {
  const [data, set] = useState<Month>(),
    [failed, fail] = useState(false),
    [opened, open] = useState(last.month === "true");
  usePosition({ month: String(opened) });
  useEffect(() => {
    if (!opened) return;
    let live = true;
    fail(false);
    void request<Month>(path + "/month")
      .then((v) => {
        if (live) set(v);
      })
      .catch(() => {
        if (live) fail(true);
      });
    return () => {
      live = false;
    };
  }, [path, opened]);
  const rows = Array.from(
    { length: data?.days ?? 0 },
    (_, i) =>
      data?.daily.find((d) => d.number === i + 1) ?? {
        number: i + 1,
        total: 0,
        count: 0,
      },
  );
  const sum = (items: Daily[]) =>
    items.reduce((total, r) => total + r.total, 0);
  const total = sum(rows),
    count = rows.reduce((n, r) => n + r.count, 0);
  const weeks = Array.from({ length: Math.ceil(rows.length / 7) }, (_, i) => ({
    start: i * 7 + 1,
    end: Math.min(i * 7 + 7, rows.length),
    value: sum(rows.slice(i * 7, i * 7 + 7)),
  }));
  const peak = Math.max(1, ...weeks.map((v) => v.value));
  function download() {
    if (!data) return;
    const lines = [
      [s.date, s.count, s.gross],
      ...rows.map((r) => [
        data.first.slice(0, 8) + String(r.number).padStart(2, "0"),
        r.count,
        (r.total / 100).toFixed(2),
      ]),
    ];
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob(["\ufeff", lines.map((line) => line.join(",")).join("\r\n")], {
        type: "text/csv;charset=utf-8",
      }),
    );
    link.download = "sales-" + data.first.slice(0, 7) + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 5000);
  }
  return (
    <details
      open={opened}
      className="month-report"
      onToggle={(e) => open(e.currentTarget.open)}
    >
      <summary>{s.month}</summary>
      {data ? (
        <>
          <div className="sales-top">
            <h3>
              {s.period} · {data.first.slice(0, 7)}
            </h3>
            <button onClick={download}>{s.download}</button>
          </div>
          <div className="sales-metrics">
            {[
              [s.total, money(total)],
              [s.count, count],
              [s.average, count ? money(Math.round(total / count)) : "—"],
            ].map(([k, v]) => (
              <div key={k}>
                <p>{k}</p>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          {weeks.map((v) => (
            <div className="week" key={v.start}>
              <b dir="ltr">
                {v.start} – {v.end}
              </b>
              <meter min={0} max={peak} value={v.value} aria-label={s.gross} />
              <strong>{money(v.value)}</strong>
            </div>
          ))}
        </>
      ) : (
        <p>{failed ? s.error : "…"}</p>
      )}
    </details>
  );
}
const isWeb = document.documentElement.dataset.owner === "true";
function CompareSales({ path, report }: { path: string; report: Report }) {
  const [comparison, expand] = useState(last.comparison === "true");
  const [date, choose] = useState(
      last.compareDate && /^\d{4}-\d{2}-\d{2}$/.test(last.compareDate)
        ? last.compareDate
        : "",
    ),
    [other, show] = useState<Report>(),
    [error, failed] = useState(false),
    [retry, again] = useState(0);
  usePosition({ comparison: String(comparison), compareDate: date });
  const prev = new Date(report.day + "T00:00:00Z");
  prev.setUTCDate(prev.getUTCDate() - 1);
  useEffect(() => {
    let live = true;
    show(undefined);
    failed(false);
    if (!date) return;
    void request<Report>(path + "/" + date)
      .then((data) => {
        if (live) show(data);
      })
      .catch(() => {
        if (live) failed(true);
      });
    return () => {
      live = false;
    };
  }, [path, date, retry]);
  const delta = report.total - (other?.total ?? 0);
  return (
    <details
      className="owner-compare"
      open={comparison}
      onToggle={(e) => expand(e.currentTarget.open)}
    >
      <summary>{web.compare}</summary>
      <div className="compare-actions">
        <input
          type="date"
          aria-label={web.comparison}
          value={date}
          onChange={(e) => choose(e.target.value)}
        />
        <button onClick={() => choose(prev.toISOString().slice(0, 10))}>
          {web.previous}
        </button>
      </div>
      {date &&
        (error ? (
          <button onClick={() => again(retry + 1)}>{web.retry}</button>
        ) : other && other.day === date ? (
          <div aria-live="polite">
            {[report, other].map((r, i) => (
              <div className="compare-row" key={i}>
                <time>{r.day}</time>
                <meter
                  aria-label={i ? web.comparison : web.current}
                  value={r.total}
                  min={0}
                  max={Math.max(report.total, other.total, 1)}
                />
                <strong>{money(r.total)}</strong>
                <small>
                  {web.paid} · {r.count}
                </small>
              </div>
            ))}
            <p>
              {web.versus}{" "}
              <bdi>
                {delta < 0 ? "−" : delta > 0 ? "+" : ""}
                {money(Math.abs(delta))}
              </bdi>
            </p>
          </div>
        ) : (
          <p>…</p>
        ))}
    </details>
  );
}
export function Sales({
  path,
  name,
  zone,
}: {
  path: string;
  name: string;
  zone: string;
}) {
  const [day, select] = useState(
      last.day && /^\d{4}-\d{2}-\d{2}$/.test(last.day) ? last.day : "",
    ),
    [report, set] = useState<Report>(),
    [failure, fail] = useState(false),
    [auto, toggle] = useState(false),
    [updated, stampTime] = useState(""),
    [tick, reload] = useState(0);
  usePosition({ day });
  useEffect(() => {
    if (!auto || day || !isWeb) return;
    const id = window.setInterval(() => {
      if (!document.hidden && navigator.onLine) reload((n) => n + 1);
    }, 60000);
    return () => window.clearInterval(id);
  }, [auto, day]);
  useEffect(() => {
    let live = true;
    set((old) => (auto && !day ? old : undefined));
    fail(false);
    void request<Report>(path + (day ? "/" + day : ""))
      .then((r) => {
        if (live) {
          set(r);
          stampTime(
            new Date().toLocaleTimeString("ar-EG", {
              hour: "2-digit",
              minute: "2-digit",
            }),
          );
        }
      })
      .catch(() => {
        if (live) fail(true);
      });
    return () => {
      live = false;
    };
  }, [path, day, tick, auto]);
  function stamp(value: string) {
    return new Date(value).toLocaleString("ar-EG", {
      timeZone: zone || "UTC",
      dateStyle: "short",
      timeStyle: "short",
    });
  }
  return (
    <section className="sales-panel">
      <div className="sales-top">
        <div>
          <h2>
            {s.title} · {name}
          </h2>
          <p>{s.note}</p>
        </div>
        <input
          type="date"
          aria-label={s.date}
          value={day || report?.day || ""}
          onChange={(e) => {
            toggle(false);
            select(e.target.value);
          }}
        />
        <button
          onClick={() => {
            select("");
            reload(tick + 1);
          }}
        >
          {s.today}
        </button>
        <button onClick={() => reload(tick + 1)}>{s.reload}</button>
      </div>
      {isWeb && (
        <div className="owner-tools">
          {!day && (
            <label>
              <input
                type="checkbox"
                checked={auto}
                onChange={(e) => toggle(e.target.checked)}
              />
              {web.auto}
            </label>
          )}
          {report && (
            <span>
              {web.updated} · {updated}
            </span>
          )}
          {failure && report && <b role="alert">{s.error}</b>}
        </div>
      )}
      {report ? (
        <>
          <div className="sales-metrics">
            {[
              [s.total, money(report.total)],
              [s.count, report.count],
              [s.waiting, report.pending],
              ...(isWeb
                ? [
                    [
                      web.average,
                      report.count
                        ? money(Math.round(report.total / report.count))
                        : "—",
                    ] as const,
                  ]
                : []),
            ].map(([k, v]) => (
              <div key={k}>
                <p>{k}</p>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
          {isWeb && (
            <CompareSales key={path + report.day} path={path} report={report} />
          )}
          {report.shifts.length ? (
            <div className="sales-table">
              <table>
                <thead>
                  <tr>
                    {[s.staff, s.open, s.closed, s.count, s.total].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {report.shifts.map((r) => (
                    <tr key={r.staff + r.opened}>
                      <th>{r.staff}</th>
                      <td>{stamp(r.opened)}</td>
                      <td>{r.closed ? stamp(r.closed) : s.running}</td>
                      <td>{r.count}</td>
                      <td>{money(r.total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>{s.none}</p>
          )}
          <Monthly key={report.day} path={path + "/" + report.day} />
          {report.ratings.length > 0 && (
            <section className="feedback">
              <h3>{s.ratings}</h3>
              {report.ratings.map((r) => (
                <p key={r.id}>
                  <b dir="ltr">{r.stars} / 5 ★</b> <bdi>{r.note}</bdi>
                </p>
              ))}
            </section>
          )}
        </>
      ) : (
        <p>{failure ? s.error : "…"}</p>
      )}
    </section>
  );
}
