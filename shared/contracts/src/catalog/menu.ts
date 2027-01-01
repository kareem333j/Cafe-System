export type Availability = "available" | "unavailable" | "sold_out" | "hidden";
export type SizeChoice = { name: string; price: number };
export type ExtraChoice = SizeChoice & {
  group?: "sugar" | "milk";
  allergens?: string;
  limit: number;
  available: boolean;
};
export type ExtraGroup = {
  name: string;
  minimum: number;
  maximum: number;
  free: number;
  members: string[];
};
export type ItemDetails = {
  groups?: ExtraGroup[];
  conflicts?: [string, string][];
  name: string;
  description: string;
  allergens: string;
  station: "bar" | "kitchen";
  notes: boolean;
  image: string;
  price: number;
  state: Availability;
  sizes: SizeChoice[];
  extras: ExtraChoice[];
};
export type MenuCategory = { id: string; name: string; version: number };
export type MenuItem = {
  id: string;
  category: string;
  version: number;
  details: ItemDetails;
  orderable: boolean;
};
export type Destination = { branch_id: string; name: string; grant: string };
export type BranchMenu = {
  branch: string;
  categories: MenuCategory[];
  items: MenuItem[];
  destinations?: Destination[];
};
type Versioned = { id: string; version: number };
export type MenuCommand =
  | { kind: "bulk"; items: { category: string; details: ItemDetails }[] }
  | ((
      | { kind: "category"; name: string }
      | { kind: "product"; details: ItemDetails; category: string }
    ) &
      (Versioned | { id?: never; version?: never }))
  | (Versioned &
      (
        | { kind: "copy"; source: string; changes: Partial<ItemDetails> }
        | { kind: "state"; state: Availability }
        | { kind: "quote"; size: string; extras: Record<string, number> }
      ));

export type PhotoReview = { id: string } & (
  | { status: "working" | "queued" | "failed" }
  | {
      status: "ready";
      width: number;
      height: number;
      transparent: boolean;
      files: Record<
        string,
        { width: number; height: number; bytes: number; over: boolean }
      >;
    }
);

export type ReleaseInfo = {
  id: string;
  version: number;
  created_at: string;
  restored_from: number | null;
};
export type ReleaseReview = {
  history: ReleaseInfo[];
  version: number;
  revision: string;
  candidate: BranchMenu;
  current: BranchMenu | null;
  changed: boolean;
};
export type ReleaseCommand = { version: number; revision: string } & (
  | { kind: "publish"; source: null }
  | { kind: "restore"; source: string }
);
export type ReleaseReceipt = { version: number; id: string };
export type PublishedMenu = ReleaseReceipt & { menu: BranchMenu };
export type PublishedQuote = {
  id: string;
  version: number;
  size: string;
  extras: Record<string, number>;
};
export type PublishedPrice = {
  price: number;
  currency: "EGP";
  version: number;
};

export type Favorite = {
  state: Availability;
  id: string;
  version: number;
  selection: Pick<PublishedQuote, "size" | "extras"> | null;
  notify: boolean;
};
export type FavoriteCommand = Pick<Favorite, "id" | "version"> &
  (
    | { remove: true }
    | { notify: boolean }
    | ({ menuVersion: number } & NonNullable<Favorite["selection"]>)
  );
