export type DesktopLogin = Readonly<{
  authenticated: true;
  workspace: "manage" | "pos";
}>;
export type StaffCredentials = Readonly<{ username: string; password: string }>;
export type StaffBranch = Readonly<{
  branch_id: string;
  name: string;
  tenant: string;
}>;
export type StaffSession =
  | Readonly<{ authenticated: false }>
  | Readonly<{
      authenticated: true;
      management: boolean;
      branches: readonly StaffBranch[];
      selected: string | null;
    }>;
export type StaffBranchSelection = Readonly<{ branch_id: string }>;
export type StaffBranchResult = Readonly<{ selected: string }>;
export type StaffError = Readonly<{
  code:
    | "invalid_request"
    | "invalid_credentials"
    | "authentication_required"
    | "not_found"
    | "rate_limited";
}>;
