import type { ItemDetails } from "./menu.js";
export type MenuLink = {
  site: string;
  branch: string;
  enabled: boolean;
  version: number;
};
export type MenuDirectory = {
  name: string;
  branches: { name: string; slug: string }[];
};
export type PublicMenu = {
  id: string;
  categories: { id: string; name: string }[];
  items: {
    id: string;
    category: string;
    details: Pick<
      ItemDetails,
      | "name"
      | "description"
      | "image"
      | "price"
      | "state"
      | "allergens"
      | "sizes"
      | "extras"
    >;
  }[];
};
