export type ReceiptSection =
  | "logo"
  | "brand"
  | "info"
  | "extra_top"
  | "status"
  | "meta"
  | "items"
  | "totals"
  | "extra_bottom"
  | "footer";

export type ReceiptBlockAlign = "center" | "right" | "left";
export type ReceiptTextSize = "sm" | "md" | "lg";

export type ReceiptTextBlock = {
  id: string;
  text: string;
  align: ReceiptBlockAlign;
  bold: boolean;
  size: ReceiptTextSize;
};

export type ReceiptTemplate = {
  paper: "80" | "58";
  fontSize: ReceiptTextSize;
  lineSpacing: "tight" | "normal" | "airy";
  density: "compact" | "normal" | "spacious";
  divider: "dashed" | "solid" | "dotted" | "none";
  borderStyle: "none" | "frame" | "top_bottom";
  align: "center" | "right";
  showLogo: boolean;
  logoWidth: number;
  logoAlign: ReceiptBlockAlign;
  logoMono: boolean;
  showBrand: boolean;
  brandText: string;
  brandSize: "md" | "lg" | "xl";
  brandBold: boolean;
  showBranch: boolean;
  subtitle: string;
  address: string;
  phone: string;
  taxNumber: string;
  crNumber: string;
  showStatus: boolean;
  statusStyle: "box" | "solid" | "text";
  draftLabel: string;
  unpaidLabel: string;
  paidLabel: string;
  showOrderRef: boolean;
  showDate: boolean;
  showCustomer: boolean;
  showPhone: boolean;
  itemsStyle: "rows" | "table";
  showUnitPrice: boolean;
  showExtras: boolean;
  showNotes: boolean;
  itemBold: boolean;
  showSubtotal: boolean;
  showDiscount: boolean;
  showService: boolean;
  showTax: boolean;
  showZeroRows: boolean;
  totalStyle: "line" | "box" | "inverted";
  currencyLabel: string;
  extraHeaderBlocks: ReceiptTextBlock[];
  extraFooterBlocks: ReceiptTextBlock[];
  footerText: string;
  showQrHint: boolean;
  qrHintText: string;
  showCutMark: boolean;
  order: ReceiptSection[];
};

export type ReceiptSettingsPayload = {
  branchId: string;
  branchName: string;
  tenantName: string;
  version: number;
  hasLogo: boolean;
  template: ReceiptTemplate;
};
