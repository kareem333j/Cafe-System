import { reloadPosition } from "@cafe/contracts";
type View = Partial<Record<string, string>>;
let capture: () => View = () => ({});
const previous = reloadPosition(window, "menu", () => ({
  ...capture(),
  y: String(scrollY),
}));
export function remember(getView: () => View) {
  capture = getView;
}
export function takeView(scope: string) {
  const result =
    previous.scope === scope && !location.hash ? { ...previous } : {};
  for (const k of Object.keys(previous)) delete previous[k];
  return result;
}
export function restoreTop(view: View) {
  const top = Number(view.y);
  if (top > 0) window.scrollTo({ top, behavior: "instant" });
}
