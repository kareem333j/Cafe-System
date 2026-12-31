import { useEffect, useRef, useState } from "react";
import type { BackupComparison } from "@cafe/contracts";
import { backupText as t } from "./ar.js";

export function Backups({ grant }: { grant: string }) {
  const [open, setOpen] = useState(false);
  const current = useRef<AbortController | null>(null);
  const [status, setStatus] = useState<string>("");
  const [result, setResult] = useState<BackupComparison | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => () => current.current?.abort(), []);
  async function run(file?: File) {
    if (current.current) return;
    const controller = new AbortController();
    current.current = controller;
    setBusy(true);
    setStatus(file ? t.checking : t.creating);
    setResult(null);
    try {
      const form = new FormData();
      if (file) form.set("archive", file);
      const response = await fetch(
        "/api/v1/management/" + encodeURIComponent(grant) + "/backup/",
        {
          method: "POST",
          body: file ? form : "{}",
          mode: "same-origin",
          credentials: "same-origin",
          cache: "no-store",
          redirect: "error",
          signal: controller.signal,
          headers: {
            ...(!file ? { "Content-Type": "application/json" } : {}),
            "X-CSRFToken":
              document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
          },
        },
      );
      if (!response.ok) {
        setStatus(
          response.status === 409
            ? t.busy
            : response.status === 503
              ? t.key
              : response.status === 403
                ? t.denied
                : file
                  ? t.invalid
                  : t.error,
        );
        return;
      }
      if (file) {
        const data: BackupComparison = await response.json();
        if (!controller.signal.aborted) {
          setResult(data);
          setStatus(t.checked);
        }
      } else {
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        if (blob.type !== "application/octet-stream" || blob.size < 60)
          throw Error();
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download =
          "CustomCafe-" +
          new Date().toISOString().replaceAll(":", "-") +
          ".cafebackup";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 60000);
        setStatus(t.ready);
      }
    } catch {
      setStatus(controller.signal.aborted ? t.cancelled : t.error);
    } finally {
      current.current = null;
      setBusy(false);
    }
  }
  return (
    <dialog
      id="backups"
      aria-labelledby="backup-title"
      onToggle={(e) => setOpen(e.currentTarget.open)}
      onClose={() => {
        current.current?.abort();
        setResult(null);
        setStatus("");
      }}
    >
      <header>
        <h2 id="backup-title">{t.title}</h2>
        <form method="dialog">
          <button>{t.close}</button>
        </form>
      </header>
      <p>{t.detail}</p>
      <button className="primary" disabled={busy} onClick={() => void run()}>
        {t.save}
      </button>
      {open && (
        <section>
          <h3>{t.compare}</h3>
          <p>{t.note}</p>
          <label>
            {t.choose}
            <input
              type="file"
              accept=".cafebackup"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void run(file);
              }}
            />
          </label>
        </section>
      )}
      {status && <p role="status">{status}</p>}
      {result && (
        <dl>
          {(
            ["unchanged", "changed", "archive_only", "current_only"] as const
          ).map((key) => (
            <div key={key}>
              <dt>{t[key]}</dt>
              <dd>{result[key]}</dd>
            </div>
          ))}
        </dl>
      )}
    </dialog>
  );
}
