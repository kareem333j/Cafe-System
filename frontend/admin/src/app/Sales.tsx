import { useEffect, useState } from "react";
import { salesText as s } from "./ar.js";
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
    [opened, open] = useState(false);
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
export function Sales({
  path,
  name,
  zone,
}: {
  path: string;
  name: string;
  zone: string;
}) {
  const [day, select] = useState(""),
    [report, set] = useState<Report>(),
    [failure, fail] = useState(false),
    [tick, reload] = useState(0);
  useEffect(() => {
    let live = true;
    set(undefined);
    fail(false);
    void request<Report>(path + (day ? "/" + day : ""))
      .then((r) => {
        if (live) set(r);
      })
      .catch(() => {
        if (live) fail(true);
      });
    return () => {
      live = false;
    };
  }, [path, day, tick]);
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
          onChange={(e) => select(e.target.value)}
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
      {report ? (
        <>
          <div className="sales-metrics">
            {[
              [s.total, money(report.total)],
              [s.count, report.count],
              [s.waiting, report.pending],
            ].map(([k, v]) => (
              <div key={k}>
                <p>{k}</p>
                <strong>{v}</strong>
              </div>
            ))}
          </div>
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
