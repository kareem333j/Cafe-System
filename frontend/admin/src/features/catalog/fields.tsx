import type { Availability, ItemDetails } from "@cafe/contracts";
import { useState } from "react";
import { m } from "./ar.js";
export const states: Availability[] = [
  "available",
  "hidden",
  "unavailable",
  "sold_out",
];
export const decimal = (p: number) =>
  String(BigInt(p) / 100n) + "." + String(BigInt(p) % 100n).padStart(2, "0");
export function amount(value: string) {
  const normalized = value
    .trim()
    .replace(/[٠-٩]/g, (c) => String(c.charCodeAt(0) - 1632))
    .replace(/[٫,]/, ".");
  if (!/^[0-9]{1,7}(?:[.][0-9]{1,2})?$/.test(normalized))
    throw new Error("amount");
  const [a, b = ""] = normalized.split(".");
  return Number(a + b.padEnd(2, "0"));
}
export function State({
  value,
  change,
}: {
  value: Availability;
  change: (v: Availability) => void;
}) {
  return (
    <select
      className={"state " + value}
      aria-label={m.availability}
      value={value}
      onChange={(e) => change(e.target.value as Availability)}
    >
      {states.map((s) => (
        <option key={s} value={s}>
          {m[s]}
        </option>
      ))}
    </select>
  );
}
export function Picture({
  item,
  width = 96,
  path,
  low = false,
}: {
  item: Pick<ItemDetails, "name" | "image">;
  width?: number;
  path: string;
  low?: boolean;
}) {
  const [attempt, setAttempt] = useState(0);
  if (!item.image) return null;
  if (attempt > 1)
    return (
      <button type="button" onClick={() => setAttempt(0)}>
        {m.imageFailure}
      </button>
    );
  const [id, mode] = item.image.split(":");
  const url = (w: number, fmt = "webp") =>
    mode
      ? "/api/v1/management/" +
        path +
        "/" +
        id +
        "/" +
        mode +
        "-" +
        w +
        "." +
        fmt +
        "/"
      : "/manage/media/" + item.image + "-" + w + ".webp";
  const connection = (
    navigator as Navigator & {
      connection?: { saveData?: boolean; effectiveType?: string };
    }
  ).connection;
  const save =
    low ||
    connection?.saveData ||
    ["slow-2g", "2g", "3g"].includes(connection?.effectiveType ?? "");
  const exact = !!mode && window.devicePixelRatio <= 1;
  const variants = (fmt: string) =>
    [96, 160, 320, 480, ...(mode ? [720] : [])]
      .map((w) => url(w, fmt) + " " + w + "w")
      .join(",");
  const fallback = attempt > 0 || save;
  return (
    <div className={"picture " + (mode ?? "")} style={{ width }}>
      <picture>
        {mode && !attempt && (
          <source
            type="image/webp"
            srcSet={save ? url(96) : exact ? url(width) : variants("webp")}
            sizes={width + "px"}
          />
        )}
        <img
          alt={item.name || m.photo}
          width={width}
          height={width}
          loading="lazy"
          decoding="async"
          src={url(fallback ? 96 : width, mode ? "jpeg" : "webp")}
          srcSet={
            fallback || exact ? undefined : variants(mode ? "jpeg" : "webp")
          }
          sizes={width + "px"}
          onLoad={(e) => {
            const img = e.currentTarget;
            const frame = img.closest<HTMLElement>(".picture.full");
            if (frame)
              frame.style.aspectRatio =
                img.naturalWidth + "/" + img.naturalHeight;
          }}
          onError={() => setAttempt((n) => n + 1)}
        />
      </picture>
    </div>
  );
}
