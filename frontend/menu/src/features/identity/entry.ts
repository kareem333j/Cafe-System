import { remember, takeView } from "../position.js";
import type {
  CustomerResult,
  CustomerCommand,
  Selection,
} from "@cafe/contracts";
import { a } from "./ar.js";
import type { Line } from "../pricing/cart.js";
import { showMenu } from "../catalog/customer.js";
export function account(
  root: HTMLElement,
  selection: Selection,
  refresh: () => void,
) {
  const lines: Line[] = [];
  const seat = selection.table;
  if (!seat) return;
  const scope = "welcome:" + seat.id;
  const heading = selection.mode === "fixed" ? "fixed" : "shared";
  const panel = document.createElement("section");
  panel.className = "account";
  root.append(panel);
  function reset() {
    root.classList.remove("menu");
    panel.classList.remove("storefront");
    delete panel.dataset.form;
    panel.replaceChildren();
  }
  function text(tag: string, label: string) {
    const el = document.createElement(tag);
    el.textContent = label;
    panel.append(el);
    return el;
  }
  function action(label: string, click: () => void) {
    const el = document.createElement("button");
    el.type = "button";
    el.textContent = label;
    el.onclick = click;
    panel.append(el);
  }
  function welcome() {
    lines.length = 0;
    reset();
    text("h1", a.welcome);
    action(a.register, () => form("register"));
    action(a.login, () => form("login"));
  }
  function form(mode: "login" | "register" | "verify", error = "") {
    reset();
    text(
      "h1",
      mode === "login" ? a.signIn : mode === "register" ? a.create : a.verify,
    );
    panel.dataset.form = mode;
    const f = document.createElement("form");
    panel.append(f);
    function input(
      name: "name" | "phone" | "password" | "code",
      type: string,
      autocomplete: string,
    ) {
      const label = document.createElement("label");
      label.textContent = a[name];
      const field = document.createElement("input");
      field.required = true;
      field.name = name;
      field.type = type;
      field.setAttribute("autocomplete", autocomplete);
      field.dir = "ltr";
      field.maxLength = name === "password" ? 128 : name === "phone" ? 40 : 6;
      field.minLength = name === "password" || name === "phone" ? 8 : 6;
      label.append(field);
      f.append(label);
      return field;
    }
    if (mode === "verify") {
      input("code", "text", "one-time-code").inputMode = "numeric";
    } else {
      if (mode === "register") {
        const name = input("name", "text", "name");
        name.dir = "auto";
        name.minLength = 1;
        name.maxLength = 100;
      }
      input("phone", "tel", "tel");
      input(
        "password",
        "password",
        mode === "login" ? "current-password" : "new-password",
      );
    }
    const note = document.createElement("p");
    note.textContent =
      mode === "verify" ? a.codeHelp : mode === "register" ? a.length : "";
    if (note.textContent) f.append(note);
    if (error) {
      const msg = document.createElement("p");
      msg.role = "alert";
      msg.textContent = error;
      f.append(msg);
    }
    const submit = document.createElement("button");
    submit.textContent =
      mode === "login" ? a.enter : mode === "verify" ? a.submit : a.send;
    f.append(submit);
    f.onsubmit = (e) => {
      e.preventDefault();
      const data = new FormData(f);
      f.reset();
      const command: CustomerCommand =
        mode === "verify"
          ? { action: mode, code: String(data.get("code")) }
          : {
              action: mode,
              ...(mode === "register"
                ? { name: String(data.get("name")).trim() }
                : {}),
              phone: String(data.get("phone")),
              password: String(data.get("password")),
            };
      void request(command);
    };
    if (mode === "verify") action(a.again, () => form("register"));
    if (mode === "register") action(a.login, () => form("login"));
    action(a.back, welcome);
  }
  async function request(command?: CustomerCommand, key = crypto.randomUUID()) {
    reset();
    text("p", command ? a.saving : a.loading);
    try {
      const response = await fetch("/api/v1/customer/", {
        cache: "no-store",
        mode: "same-origin",
        redirect: "error",
        signal: AbortSignal.timeout(12000),
        method: command ? "POST" : "GET",
        headers: {
          "X-Selection": selection.nonce,
          ...(command
            ? {
                "Content-Type": "application/json",
                "Idempotency-Key": key,
                "X-CSRFToken":
                  document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ??
                  "",
              }
            : {}),
        },
        ...(command ? { body: JSON.stringify(command) } : {}),
      });
      const data: CustomerResult = await response.json();
      if (!root.contains(panel)) return;
      reset();
      switch (data.state) {
        case "ok":
        case "refresh":
        case "logout":
          if (data.state === "logout") lines.length = 0;
          void request();
          return;
        case "welcome":
          {
            const view = takeView(scope);
            remember(() => ({ scope, form: panel.dataset.form }));
            if (view.form === "register" || view.form === "login")
              form(view.form);
            else welcome();
          }
          return;
        case "verify":
          form("verify");
          return;
        case "menu":
        case "empty": {
          root.classList.add("menu");
          root.dataset.mode = heading;
          const reload = () => void request(),
            logout = () => void request({ action: "logout" });
          if (data.state === "menu")
            showMenu(panel, data, selection, lines, reload, logout);
          else {
            text("h1", a.empty);
            action(a.refresh, reload);
            action(a.logout, logout);
          }
          return;
        }
        case "rescan":
        case "occupied":
          root.replaceChildren(panel);
          text("h1", a[data.state]);
          action(a.refresh, refresh);
          return;
        case "invalid_code":
          form("verify", a.invalid_code);
          return;
        case "exists":
          form("login", a.exists);
          return;
        case "invalid":
        case "denied":
        case "preview_only":
          form(
            command?.action === "register" ? "register" : "login",
            a[data.state],
          );
          return;
        case "limited":
        case "unconfigured":
        case "stale":
          text("p", a[data.state]);
          action(a.back, welcome);
          return;
        default:
          throw new Error("customer response");
      }
    } catch {
      reset();
      text("p", a.offline);
      action(a.retry, () => void request(command, key));
      if (command) action(a.refresh, () => void request());
    }
  }
  void request();
}
