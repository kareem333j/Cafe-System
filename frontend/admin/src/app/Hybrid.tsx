import { useEffect, useRef, useState } from "react";
import { request } from "../features/tenancy/api.js";
import { hybridText as t } from "./ar.js";
type Transfer = {
  id: string;
  phase: "offered" | "queued" | "uploading" | "done" | "conflict";
  position: number;
  total: number;
  connected: boolean;
};
type Status = Transfer | { phase: "none" | "disabled" };

export function Hybrid({ grant }: { grant: string }) {
  const box = useRef<HTMLDialogElement>(null),
    pending = useRef(false),
    shown = useRef(false);
  const [info, set] = useState<Transfer>(),
    [busy, lock] = useState(false),
    [failed, fail] = useState(false);
  const path = grant + "/hybrid";
  useEffect(() => {
    let active = true,
      timer: number | undefined;
    async function poll() {
      let delay = 15000;
      try {
        if (!pending.current && !document.hidden) {
          const next = await request<Status>(path);
          if (!active) return;
          if (
            next.phase === "disabled" ||
            (next.phase === "done" && !shown.current)
          )
            return;
          if (!pending.current && "id" in next) {
            set(next);
            if (!shown.current) {
              shown.current = true;
              if (next.phase === "offered") box.current?.showModal();
            }
            if (next.phase === "queued" || next.phase === "uploading")
              delay = 3000;
            if (next.phase === "done") return;
          }
        }
      } catch {
        delay = 20000;
      }
      if (active) timer = window.setTimeout(() => void poll(), delay);
    }
    void poll();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [path, busy]);
  async function start() {
    if (!info || pending.current) return;
    pending.current = true;
    lock(true);
    fail(false);
    try {
      set(await request<Transfer>(path, { action: "sync", id: info.id }));
    } catch {
      fail(true);
    } finally {
      pending.current = false;
      lock(false);
    }
  }
  const offered = info?.phase === "offered";
  const label =
    info && !offered && info.phase !== "offered"
      ? info.phase === "uploading" && info.position === info.total
        ? t.finishing
        : t[info.phase]
      : t.open;
  return (
    <>
      {info && (
        <button className="hy-notice" onClick={() => box.current?.showModal()}>
          {label}
        </button>
      )}
      <dialog
        ref={box}
        aria-labelledby="hy-title"
        className="hy-box"
        onClose={() => {
          if (info?.phase === "done") set(undefined);
        }}
      >
        <small>{t.caption}</small>
        <h2 id="hy-title">{offered ? t.title : label}</h2>
        {offered && <p>{t.body}</p>}
        {info?.phase === "uploading" && (
          <>
            <progress
              aria-label={t.uploading}
              value={info.position}
              max={info.total || 1}
            />
            <p>
              {info.position} / {info.total} {t.parts}
            </p>
          </>
        )}
        {info && !info.connected && info.phase !== "done" && (
          <p role="status">{t.paused}</p>
        )}
        <p>{t.initial}</p>
        {failed && <p role="alert">{t.failed}</p>}
        <footer>
          <button onClick={() => box.current?.close()}>
            {offered ? t.later : t.hide}
          </button>
          {(offered || info?.phase === "conflict") && (
            <button
              className="primary"
              disabled={busy}
              onClick={() => void start()}
            >
              {offered ? t.start : t.retry}
            </button>
          )}
        </footer>
      </dialog>
    </>
  );
}
