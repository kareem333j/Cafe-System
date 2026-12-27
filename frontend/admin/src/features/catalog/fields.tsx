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
}: {
  item: ItemDetails;
  width?: number;
}) {
  const [attempt, setAttempt] = useState(0);
  if (!item.image) return null;
  if (attempt > 1)
    return (
      <button type="button" onClick={() => setAttempt(0)}>
        {m.imageFailure}
      </button>
    );
  const url = (w: number) => "/manage/media/" + item.image + "-" + w + ".webp";
  return (
    <div className="picture" style={{ width }}>
      <img
        alt={item.name}
        width={width}
        height={width}
        loading="lazy"
        decoding="async"
        src={url(attempt ? 96 : width)}
        srcSet={
          attempt
            ? undefined
            : [96, 160, 320, 480].map((w) => url(w) + " " + w + "w").join(",")
        }
        sizes={width + "px"}
        onError={() => setAttempt((n) => n + 1)}
      />
    </div>
  );
}
