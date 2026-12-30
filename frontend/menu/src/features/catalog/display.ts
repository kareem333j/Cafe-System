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
  item: { id: string; details: Pick<MenuItem["details"], "name" | "image"> },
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

const attachedSheets = new WeakSet<HTMLDialogElement>();

export function dismissSheet(dialog: HTMLDialogElement) {
  if (!dialog.open || dialog.classList.contains("is-closing")) return;
  const reduced = window.matchMedia?.(
    "(prefers-reduced-motion: reduce)",
  ).matches;
  if (reduced) {
    dialog.style.transform = "";
    dialog.close();
    return;
  }
  dialog.classList.add("is-closing");
  dialog.style.transition = "transform 180ms ease-in";
  dialog.style.transform = "translateY(100%)";
  window.setTimeout(() => {
    dialog.classList.remove("is-closing");
    dialog.style.transition = "";
    dialog.style.transform = "";
    if (dialog.open) dialog.close();
  }, 185);
}

export function makeSheetHandle(dialog: HTMLDialogElement): HTMLDivElement {
  const handle = el("div");
  handle.className = "sheet-grab";
  handle.setAttribute("aria-hidden", "true");
  const pill = el("span");
  pill.className = "sheet-grab-bar";
  handle.append(pill);
  attachBottomSheet(dialog);
  handle.addEventListener("click", (e) => {
    if (e.detail === 0) dismissSheet(dialog);
  });
  return handle;
}

export function attachBottomSheet(dialog: HTMLDialogElement) {
  if (attachedSheets.has(dialog)) return;
  attachedSheets.add(dialog);
  dialog.classList.add("bottom-sheet");

  // Tap backdrop outside the sheet to dismiss smoothly
  dialog.addEventListener("click", (e) => {
    if (e.target === dialog) dismissSheet(dialog);
  });

  let startY = 0;
  let startTime = 0;
  let currentDy = 0;
  let dragging = false;
  let activePointer: number | null = null;

  const canStartDrag = (target: EventTarget | null): boolean => {
    if (!(target instanceof Element)) return false;
    if (target.closest(".sheet-grab")) return true;
    if (target.closest("input, textarea, select, button, a, label"))
      return false;
    return dialog.scrollTop <= 0;
  };

  dialog.addEventListener("pointerdown", (e) => {
    if (
      e.button !== 0 ||
      !dialog.open ||
      dialog.classList.contains("is-closing")
    )
      return;
    if (!canStartDrag(e.target)) return;
    startY = e.clientY;
    startTime = performance.now();
    currentDy = 0;
    dragging = true;
    activePointer = e.pointerId;
    dialog.style.transition = "none";
  });

  dialog.addEventListener("pointermove", (e) => {
    if (!dragging || e.pointerId !== activePointer) return;
    const dy = e.clientY - startY;
    if (dy <= 0) {
      currentDy = 0;
      dialog.style.transform = "";
      return;
    }
    // Only engage pull-to-close once dragging past small slop
    if (dy > 6) {
      if (!dialog.hasPointerCapture(e.pointerId)) {
        try {
          dialog.setPointerCapture(e.pointerId);
        } catch {
          // Ignore if capture is not allowed on this target.
        }
      }
      currentDy = dy;
      dialog.classList.add("is-dragging");
      dialog.style.transform = `translateY(${dy}px)`;
    }
  });

  const finishDrag = (e: PointerEvent) => {
    if (!dragging || e.pointerId !== activePointer) return;
    dragging = false;
    activePointer = null;
    dialog.classList.remove("is-dragging");
    const elapsed = Math.max(1, performance.now() - startTime);
    const velocity = currentDy / elapsed;
    const threshold = Math.min(130, dialog.clientHeight * 0.24);
    if (currentDy > threshold || (currentDy > 48 && velocity > 0.5)) {
      dismissSheet(dialog);
    } else {
      dialog.style.transition =
        "transform 200ms cubic-bezier(0.22, 1, 0.36, 1)";
      dialog.style.transform = "translateY(0)";
      window.setTimeout(() => {
        if (!dragging && !dialog.classList.contains("is-closing")) {
          dialog.style.transition = "";
          dialog.style.transform = "";
        }
      }, 210);
    }
    currentDy = 0;
  };

  dialog.addEventListener("pointerup", finishDrag);
  dialog.addEventListener("pointercancel", finishDrag);

  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    dismissSheet(dialog);
  });
}
