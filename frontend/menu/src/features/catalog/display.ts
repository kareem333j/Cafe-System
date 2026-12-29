import type { MenuItem } from "@cafe/contracts";
import { c } from "./ar.js";
export const decimal = (v: number) =>
  String(BigInt(v) / 100n) + "." + String(BigInt(v) % 100n).padStart(2, "0");
export const amount = (v: number) => decimal(v) + " " + c.money;
export function el<K extends keyof HTMLElementTagNameMap>(tag: K, label = "") {
  const element = document.createElement(tag);
  element.textContent = label;
  return element;
}
export function image(
  item: Pick<MenuItem, "details" | "id">,
  edition: string,
  low: boolean,
  detail = false,
  base = "/api/v1/customer/",
  frozen?: string,
) {
  const frame = el("picture"),
    img = el("img"),
    ref = item.details.image,
    local = ref.includes(":"),
    wide = detail && !local;
  const url = (w: number, format: string) =>
    local
      ? (frozen ??
        base + edition + "/" + item.id + "/" + w + "." + format + "/")
      : "/menu/media/" + ref + (wide ? "-wide-" : "-") + w + ".webp";
  const variants = (format: string) =>
    [96, 160, 320].map((w) => url(w, format) + " " + w + "w").join(",");
  frame.className = wide ? "wide" : ref.endsWith(":cut") ? "cut" : "";
  img.alt = item.details.name;
  img.width = 96;
  img.height = 96;
  img.loading = "lazy";
  img.decoding = "async";
  img.sizes =
    detail && local
      ? "(max-width: 420px) 92vw, 320px"
      : "(max-width: 420px) 44vw, 320px";
  const source = el("source");
  source.type = "image/webp";
  source.sizes = img.sizes;
  source.srcset = low || frozen ? url(96, "webp") : variants("webp");
  let failed = false;
  img.onerror = () => {
    if (!failed) {
      failed = true;
      source.remove();
      img.src = url(96, local ? "jpeg" : "webp");
      return;
    }
    const retry = el("button", c.retry);
    retry.onclick = () =>
      frame.replaceWith(image(item, edition, low, detail, base, frozen));
    frame.replaceChildren(retry);
  };
  frame.append(source, img);
  img.src = url(96, local ? "jpeg" : "webp");
  return frame;
}
