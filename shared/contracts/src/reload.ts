// Only view coordinates belong here. Never serialize forms, commands or credentials.
type Position = Partial<Record<string, string>>;
type Browser = {
  readonly history: {
    state: unknown;
    replaceState(value: unknown, title: string): void;
  };
  readonly sessionStorage: StoragePort;
  readonly performance: { getEntriesByType(type: string): { name: string }[] };
  addEventListener(type: "pagehide", fn: () => void): void;
};
interface StoragePort {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}
export function reloadPosition(
  browser: Browser,
  surface: string,
  capture: () => Position,
) {
  const key = "cafe.position." + surface;
  const previous: Position = {};
  try {
    const navigation = browser.performance.getEntriesByType("navigation")[0];
    const state = browser.history.state as { cafeEntry?: unknown } | null;
    const raw = browser.sessionStorage.getItem(key);
    browser.sessionStorage.removeItem(key);
    const entry = String(Math.random());
    browser.history.replaceState({ ...state, cafeEntry: entry }, "");
    browser.addEventListener("pagehide", () => {
      try {
        browser.sessionStorage.setItem(
          key,
          JSON.stringify({ entry, view: capture() }),
        );
      } catch {
        /* Restricted storage must not block navigation. */
      }
    });
    if (
      raw &&
      navigation &&
      "type" in navigation &&
      navigation.type === "reload"
    ) {
      const snapshot = JSON.parse(raw);
      if (
        snapshot?.entry === state?.cafeEntry &&
        typeof snapshot?.entry === "string"
      )
        for (const [k, v] of Object.entries(snapshot.view))
          if (typeof v === "string" && v.length <= 256) previous[k] = v;
    }
  } catch {
    /* Missing or damaged state starts at the default view. */
  }
  return previous;
}
