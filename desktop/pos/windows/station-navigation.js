// Loaded only by the Windows host in trusted top-level station documents.
(() => {
  if (window !== top || window.cafeNavigation) return;
  const admin = location.pathname === "/manage/";
  const root = () =>
    document.querySelector(admin ? ".adm-shell" : "#workspace:not([hidden])");
  const list = () =>
    Array.from(
      root()?.querySelectorAll(
        admin ? ".adm-dock button[data-page]" : 'button[id^="show-"]',
      ) || [],
    );
  const id = (button) => button?.dataset.page || button?.id;
  const current = () =>
    list().find((button) =>
      admin
        ? button.getAttribute("aria-current") === "page"
        : button.getAttribute("aria-pressed") === "true",
    );
  const scope = () => root()?.dataset.stationScope || "";
  const owner = () => admin && root()?.dataset.owner === "true";
  const enabled = (button) =>
    button && !button.disabled && button.getClientRects().length > 0;
  let context = "",
    pages = [],
    cursor = -1,
    target = -1;
  function destination(direction) {
    for (let i = cursor + direction; i >= 0 && i < pages.length; i += direction)
      if (list().some((b) => id(b) === pages[i] && enabled(b))) return i;
    return -1;
  }
  // Only the matching native host can reserve the two ends of the web toolbar.
  const wide = window.matchMedia("(min-width: 1121px) and (resolution: 1dppx)");
  function frame(page) {
    const html = document.documentElement;
    const merged = Boolean(
      page &&
      wide.matches &&
      getComputedStyle(html).getPropertyValue("--station-toolbar").trim() ===
        "52px",
    );
    html.dataset.frame = merged ? "joined" : "stacked";
    return merged;
  }
  function sync() {
    const button = current(),
      page = id(button);
    if (!page || scope() !== context) {
      context = scope();
      pages = [];
      cursor = target = -1;
    }
    if (page && pages[cursor] !== page) {
      if (target >= 0 && pages[target] === page) cursor = target;
      else {
        pages = pages
          .slice(0, cursor + 1)
          .concat(page)
          .slice(-48);
        cursor = pages.length - 1;
      }
      target = -1;
    }
    const flags = [destination(-1) >= 0, destination(1) >= 0, owner()]
      .map(Number)
      .join("");
    const branch = admin
      ? root()?.dataset.stationBranch
      : document.querySelector("#confirmed")?.textContent;
    const caption = [button?.textContent?.trim(), page && branch]
      .filter(Boolean)
      .join("   ·   ");
    const title =
      (frame(page) ? "CJ/" : "CC/") + flags + "/" + caption.slice(0, 100);
    if (document.title !== title) document.title = title;
  }
  function go(direction) {
    sync();
    const next = destination(direction);
    if (next < 0 || document.querySelector("dialog[open]")) return;
    const button = list().find((b) => id(b) === pages[next]);
    if (!enabled(button)) return;
    target = next;
    button.click();
    setTimeout(() => {
      sync();
      target = -1;
    }, 100);
  }
  async function backup(error) {
    const grant = root()?.dataset.grant;
    if (!owner() || !/^[a-f0-9-]{36}$/.test(grant)) return;
    try {
      const result = await fetch("/api/v1/management/" + grant + "/", {
        credentials: "same-origin",
        mode: "same-origin",
        redirect: "error",
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      if (!result.ok) throw Error();
      const data = await result.json();
      if (!data.owner || !owner() || root()?.dataset.grant !== grant)
        throw Error();
      const copy = {
        format: "custom-cafe.branches.v1",
        created: new Date().toISOString(),
        cafe: data.name,
        branches: data.branches.map(
          ({
            name,
            address,
            timezone,
            opens,
            closes,
            day_start,
            closed_dates,
            order_policy,
          }) => ({
            name,
            address,
            timezone,
            opens,
            closes,
            day_start,
            closed_dates,
            order_policy,
          }),
        ),
      };
      const link = document.createElement("a");
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(copy, null, 2)], { type: "application/json" }),
      );
      link.download = "cafe-branches-" + Date.now() + ".json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    } catch {
      alert(error);
    }
  }
  Object.defineProperty(window, "cafeNavigation", {
    value: Object.freeze({
      go,
      backup,
      openBackup() {
        if (owner() && !document.querySelector("dialog[open]"))
          document.getElementById("backups")?.showModal();
      },
    }),
  });
  function start() {
    wide.addEventListener("change", sync);
    let lastRoot = root();
    const observer = new MutationObserver((changes) => {
      const next = root();
      if (
        next !== lastRoot ||
        changes.some(
          ({ target }) =>
            target === next || target.closest?.(".adm-dock, #workspace"),
        )
      ) {
        lastRoot = next;
        sync();
      }
    });
    observer.observe(document.body, {
      attributes: true,
      subtree: true,
      childList: true,
      attributeFilter: [
        "aria-current",
        "aria-pressed",
        "hidden",
        "disabled",
        "data-station-scope",
        "data-station-branch",
        "data-owner",
      ],
    });
    sync();
  }
  if (document.body) start();
  else document.addEventListener("DOMContentLoaded", start, { once: true });
})();
