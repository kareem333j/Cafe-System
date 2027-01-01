import { reloadPosition } from "@cafe/contracts";
const surface = location.pathname.startsWith("/demo") ? "demo" : "pos";
export const view: Partial<Record<string, string>> = {};
const saved = reloadPosition(window, surface, () => view);
export function begin(branch: string) {
  const restore = saved.branch === branch ? { ...saved } : {};
  for (const key of Object.keys(saved)) delete saved[key];
  for (const key of Object.keys(view)) delete view[key];
  Object.assign(view, restore, { branch });
  return restore;
}
