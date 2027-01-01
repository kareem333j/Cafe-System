// Station runs InPrivate. The Windows host accepts only the last authorized catalog.
type WebView = {
  postMessage(message: (string | null)[]): void;
  addEventListener(type: "message", listener: (e: MessageEvent) => void): void;
  removeEventListener(
    type: "message",
    listener: (e: MessageEvent) => void,
  ): void;
};
const host = window as Window & {
  cafeMenuDrafts?: boolean;
  chrome?: { webview?: WebView };
};
const port = host.cafeMenuDrafts ? host.chrome?.webview : undefined;
export const legacyStation = "cafeNavigation" in window && !port;
export const native = !!port;
export function stationDraft(
  path: string,
  operation: "read" | "write",
  before: string | null = null,
  value: string | null = null,
) {
  return new Promise<string | null>((resolve, reject) => {
    if (!port) {
      resolve(null);
      return;
    }
    const id = crypto.randomUUID();
    const timer = window.setTimeout(() => finish("error", null), 5000);
    function finish(status: string, data: string | null) {
      window.clearTimeout(timer);
      port?.removeEventListener("message", receive);
      if (status === "ok") resolve(data);
      else reject(new Error(status));
    }
    function receive({ data }: MessageEvent) {
      if (Array.isArray(data) && data[0] === "bulk-v1" && data[1] === id)
        finish(data[2], data[3]);
    }
    port.addEventListener("message", receive);
    port.postMessage(["bulk-v1", id, path, operation, before, value]);
  });
}
