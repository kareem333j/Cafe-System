export type ManagementGrant = { id: string; name: string; owner: boolean };
export type OperatingSettings = {
  id?: string;
  version: number;
  name: string;
  address: string;
  timezone: string;
  opens: string;
  closes: string;
  day_start: string;
  closed_dates: string[];
  order_policy?: {
    enabled: boolean;
    discount: string;
    service: string;
    tax: string;
    tax_service: boolean;
  };
};
export type PlaceSetup = {
  plan?: "" | "standard" | "pro";
  proPending?: boolean;
  name: string;
  version: number;
  owner: boolean;
  branches: OperatingSettings[];
};
export type SetupChange =
  | { action: "accept_pro" }
  | OperatingSettings
  | { tenant_name: string; version: number };
export type SetupResult = { id: string | null; version: number };
