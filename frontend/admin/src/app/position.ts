import { useLayoutEffect } from "react";
import { reloadPosition } from "@cafe/contracts";
type Fields = Record<string, string>;
const active: Fields = {};
const tools = () => document.querySelector(".rd-tab-content");
export const last = reloadPosition(window, "admin", () => ({
  ...active,
  y: String(scrollY),
  tools: String(tools()?.scrollTop ?? 0),
}));
export function forget() {
  for (const key of Object.keys(last)) delete last[key];
}
export function usePosition(fields: Fields) {
  useLayoutEffect(() => {
    Object.assign(active, fields);
    return () => {
      for (const k of Object.keys(fields)) delete active[k];
    };
  });
}
export function restoreScroll() {
  const y = Number(last.y) || 0,
    panel = Number(last.tools) || 0;
  if (!y && !panel) return;
  const controller = new AbortController();
  const observer = new MutationObserver(apply);
  function stop() {
    observer.disconnect();
    controller.abort();
  }
  function apply() {
    if (y) window.scrollTo({ top: y, behavior: "instant" });
    const side = tools();
    if (panel && side) side.scrollTop = panel;
    if (
      (!y || Math.abs(scrollY - y) < 1) &&
      (!panel || side?.scrollTop === panel)
    )
      stop();
  }
  for (const type of ["wheel", "keydown", "pointerdown", "touchstart"])
    window.addEventListener(type, stop, {
      signal: controller.signal,
      passive: true,
    });
  observer.observe(document.body, { childList: true, subtree: true });
  window.setTimeout(stop, 5000);
}
