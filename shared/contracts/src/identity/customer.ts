import type { PublishedMenu } from "../catalog/menu.js";
export type CustomerCommand =
  | {
      action: "register" | "login";
      name?: string;
      phone: string;
      password: string;
    }
  | { action: "verify"; code: string }
  | { action: "logout" };
export type CustomerResult =
  | ({ state: "menu" } & PublishedMenu)
  | {
      state:
        | "empty"
        | "welcome"
        | "verify"
        | "exists"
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
