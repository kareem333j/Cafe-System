import { last, usePosition } from "./position.js";
import { useState } from "react";
import type { MenuLink } from "@cafe/contracts";
import { Failure, request } from "../features/tenancy/api.js";
import { ar as t } from "./ar.js";

export function PublicLink({ path, name }: { path: string; name: string }) {
  const [opened, open] = useState(last.publicLink === "true");
  usePosition({ publicLink: String(opened) });
  const [current, setCurrent] = useState<MenuLink>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<{ key: string; body: MenuLink }>();
  async function sync(command?: typeof pending) {
    setBusy(true);
    setMessage("");
    setPending(command);
    try {
      if (command) await request(path, command.body, command.key);
      const next = await request<MenuLink>(path);
      setCurrent(next);
      setPending(undefined);
      if (command) setMessage(next.enabled ? t.linkSaved : t.linkPaused);
    } catch (err) {
      if (err instanceof Failure && err.status < 500) {
        setPending(undefined);
        if (err.status === 403) setCurrent(undefined);
        setMessage(
          err.status === 403
            ? t.linkDenied
            : err.status === 409
              ? t.linkConflict
              : t.linkInvalid,
        );
      } else setMessage(t.linkError);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="public-link">
      <details
        open={opened}
        onToggle={(e) => {
          open(e.currentTarget.open);
          if (e.currentTarget.open && !current && !busy) void sync();
        }}
      >
        <summary>
          {t.publicTitle} · {name}
        </summary>
        <p>{t.publicHint}</p>
        {current && (
          <form
            key={current.version + current.site}
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              void sync(
                pending ?? {
                  key: crypto.randomUUID(),
                  body: {
                    site: String(data.get("site")),
                    branch: String(data.get("branch")),
                    enabled: data.has("enabled"),
                    version: current.version,
                  },
                },
              );
            }}
          >
            <fieldset disabled={busy || !!pending}>
              {(["site", "branch"] as const).map((field) => (
                <label key={field}>
                  {field === "site" ? t.siteSlug : t.branchSlug}
                  <input
                    dir="ltr"
                    name={field}
                    required
                    pattern="[a-zA-Z0-9][a-zA-Z0-9\x2d]{1,46}[a-zA-Z0-9]"
                    minLength={3}
                    maxLength={48}
                    defaultValue={current[field]}
                    readOnly={!!current[field]}
                    placeholder={field === "site" ? "cafe1" : "dokki"}
                  />
                </label>
              ))}
              <label>
                <input
                  type="checkbox"
                  name="enabled"
                  defaultChecked={current.enabled}
                />
                {t.publishLink}
              </label>
            </fieldset>
            <button disabled={busy}>{t.saveLink}</button>
            {current.enabled && (
              <label>
                {t.linkUrl}
                <input
                  readOnly
                  dir="ltr"
                  onFocus={(e) => e.target.select()}
                  value={
                    location.origin +
                    "/api/v1/" +
                    current.site +
                    "/menu?branch=" +
                    current.branch
                  }
                />
              </label>
            )}
          </form>
        )}
        <p role="status">{busy ? t.linkLoading : message}</p>
        {message && !pending && (
          <button type="button" disabled={busy} onClick={() => void sync()}>
            {t.reloadLink}
          </button>
        )}
      </details>
    </section>
  );
}
