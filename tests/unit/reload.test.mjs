import test from "node:test";
import assert from "node:assert/strict";
import { reloadPosition } from "../../shared/contracts/dist/reload.js";

function tab() {
  const entries = new Map();
  const host = {
    history: {
      state: { other: 1 },
      replaceState(value) {
        this.state = value;
      },
    },
    sessionStorage: {
      getItem: (k) => entries.get(k),
      setItem: (k, v) => entries.set(k, v),
      removeItem: (k) => entries.delete(k),
    },
    performance: { getEntriesByType: () => [{ type: host.type }] },
    addEventListener(event, callback) {
      host[event] = callback;
    },
    type: "navigate",
  };
  return host;
}
test("read a position once on reload of the same history entry", () => {
  for (const mode of [
    "reload",
    "navigate",
    "back_forward",
    "different-entry",
  ]) {
    const host = tab();
    const mount = () => reloadPosition(host, "admin", () => ({ page: "team" }));
    assert.deepEqual(mount(), {});
    host.pagehide();
    host.type = mode === "different-entry" ? "reload" : mode;
    if (mode === "different-entry") host.history.state = { other: 1 };
    assert.deepEqual(mount(), mode === "reload" ? { page: "team" } : {});
    assert.equal(host.history.state.other, 1);
    assert.deepEqual(mount(), {});
  }
});
test("unavailable or malformed tab storage never blocks startup", () => {
  const host = tab();
  host.type = "reload";
  host.sessionStorage.getItem = () => "{";
  assert.deepEqual(
    reloadPosition(host, "pos", () => ({})),
    {},
  );
  Object.defineProperty(host, "sessionStorage", {
    get() {
      throw Error("blocked");
    },
  });
  assert.deepEqual(
    reloadPosition(host, "menu", () => ({})),
    {},
  );
  host.pagehide();
});
