export { reloadPosition } from "./reload.js";
export const moduleIds = [
  "tenancy",
  "identity",
  "audit",
  "catalog",
  "media",
  "floor",
  "pricing",
  "orders",
  "preparation",
  "service",
  "notifications",
  "printing",
  "billing",
  "shifts",
  "reporting",
  "loyalty",
  "platform",
  "payroll",
] as const;
export type ModuleId = (typeof moduleIds)[number];
export type { BranchDetail, BranchReadError } from "./tenancy/branch.js";
export type {
  DesktopLogin,
  StaffCredentials,
  StaffBranch,
  StaffSession,
  StaffBranchSelection,
  StaffBranchResult,
  StaffError,
} from "./identity/staff.js";
export type {
  ManagementGrant,
  OperatingSettings,
  PlaceSetup,
  SetupChange,
  SetupResult,
} from "./tenancy/setup.js";
export type {
  ReceiptSection,
  ReceiptBlockAlign,
  ReceiptTextSize,
  ReceiptTextBlock,
  ReceiptTemplate,
  ReceiptSettingsPayload,
} from "./tenancy/receipt.js";
export type {
  Availability,
  SizeChoice,
  ExtraChoice,
  ExtraGroup,
  ItemDetails,
  MenuCategory,
  MenuItem,
  Destination,
  BranchMenu,
  MenuCommand,
} from "./catalog/menu.js";

export type { PhotoReview } from "./catalog/menu.js";

export type {
  ReleaseInfo,
  ReleaseReview,
  ReleaseCommand,
  ReleaseReceipt,
  PublishedMenu,
  PublishedQuote,
  PublishedPrice,
} from "./catalog/menu.js";

export type {
  TableMode,
  Seat,
  FloorCode,
  FloorPlan,
  FloorCommand,
  FloorChange,
  Selection,
  ScanCommand,
} from "./floor/plan.js";

export type { CustomerCommand, CustomerResult } from "./identity/customer.js";
export type { CartRequest, CartResult, CartRow } from "./pricing/cart.js";
export type {
  Bill,
  Submission,
  Ticket,
  OrderResult,
  HistoryLine,
  OrderHistory,
} from "./orders/entry.js";
export type {
  Station,
  Stage,
  WorkLine,
  WorkTicket,
  WorkCommand,
} from "./preparation/work.js";

export {
  estimateUnit,
  selectSugar,
  selectMilk,
  groupUsage,
  choiceConflict,
  reviewChoices,
} from "./pricing/cart.js";

export type { Favorite, FavoriteCommand } from "./catalog/menu.js";

export type { MenuLink, MenuDirectory, PublicMenu } from "./catalog/public.js";

export type { TrialRequest, TrialResponse } from "./platform/activation.js";

export type BackupComparison = {
  unchanged: number;
  changed: number;
  archive_only: number;
  current_only: number;
};

export type {
  Rule,
  Paper,
  Movement,
  Employee,
  Statement,
} from "./payroll/payroll.js";

export {
  breakdown,
  type FinanceBook,
  type Policy,
  type Expense,
  type Slot,
  type MovementRow,
} from "./finance.js";
