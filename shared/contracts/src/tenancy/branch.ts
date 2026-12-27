export type BranchDetail = Readonly<{ id: string; name: string }>;
export type BranchReadError = Readonly<{
  code: "authentication_required" | "scope_required" | "not_found";
}>;
