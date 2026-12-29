import type { ItemDetails } from "../catalog/menu.js";
import type { CartRequest, CartRow } from "../pricing/cart.js";
export type Bill = {
  subtotal: number;
  discount: number;
  service: number;
  tax: number;
  total: number;
};
export type Submission = { cart: CartRequest; notes: string[]; quote: string };
export type Ticket = {
  paid?: boolean;
  id: string;
  table: number;
  state:
    | "submitted"
    | "accepted"
    | "preparing"
    | "partially_served"
    | "ready"
    | "served";
  stages?: import("../preparation/work.js").Stage[];
  version: number;
  lines: (CartRow & {
    milk?: string;
    note: string;
    unit: number;
    details: ItemDetails;
  })[];
  total: number;
  currency: "EGP";
  bill: Bill;
  created: string;
};
export type OrderResult =
  | Ticket
  | {
      state:
        | "occupied"
        | "denied"
        | "missing"
        | "stale"
        | "changed"
        | "closed"
        | "disabled"
        | "invalid";
    };

export type HistoryLine = CartRow & { name: string; unit: number };
export type OrderHistory = {
  orders: (Pick<Ticket, "id" | "state" | "created" | "total" | "currency"> & {
    lines: HistoryLine[];
  })[];
  before: string | null;
};
