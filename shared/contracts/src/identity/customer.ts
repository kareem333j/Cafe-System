import type { PublishedMenu } from "../catalog/menu.js";
export type CustomerCommand =
  | { action: "register" | "login"; phone: string; password: string }
  | { action: "verify"; code: string }
  | { action: "logout" };
export type CustomerResult =
  | ({ state: "menu" } & PublishedMenu)
  | {
      state:
        | "empty"
        | "welcome"
        | "verify"
        | "invalid_code"
        | "denied"
        | "stale"
        | "unconfigured"
        | "limited"
        | "preview_only"
        | "ok"
        | "logout"
        | "refresh"
        | "invalid"
        | "occupied"
        | "rescan";
    };
