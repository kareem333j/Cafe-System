export type Rule = {
  basis: number;
  hours: number;
  premium: number;
  cap: boolean;
};
export type Paper = {
  hidden?: string[];
  format?: "A4" | "A5" | "Letter" | "Legal";
  orientation?: string;
  bg?: string;
  mono?: boolean;
  company: string;
  title: string;
  report: string;
  footer: string;
  signature: string;
  logo: string;
  layout: string;
  color: string;
  size: number;
};
export type Movement = {
  id: string;
  type:
    | "bonus"
    | "allowance"
    | "commission"
    | "overtime"
    | "discount"
    | "advance"
    | "absence"
    | "late"
    | "insurance";
  note: string;
  units: number;
  amount: number;
  credit: boolean;
  date: string;
  applied: boolean;
  void: string;
};
export type Employee = {
  status?: "active" | "pause" | "archive";
  since?: string;
  breaks?: { from: string; until: string }[];
  id: string;
  code: string;
  name: string;
  job: string;
  department: string;
  phone: string;
  start: string;
  end: string;
  salary: number;
  days: number;
  daily: number;
  base: number;
  adds: number;
  deductions: number;
  net: number;
  projected: number;
  items: Movement[];
};
export type Statement = {
  departments: string[];
  nextCode: string;
  paused: Employee[];
  period: string;
  today: string;
  rollover: string;
  company: string;
  asOf: string;
  closed: string;
  branch: string;
  configured: boolean;
  rules: Rule;
  revision: number;
  rows: Employee[];
  template: Paper | null;
  paid: Record<
    string,
    {
      amount: number;
      date: string;
      method: "cash" | "bank" | "wallet";
      note: string;
    }
  >;
};
