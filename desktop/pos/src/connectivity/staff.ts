import type {
  StaffBranch,
  StaffSession,
  StaffCredentials,
  StaffBranchSelection,
  StaffBranchResult,
  BranchDetail,
} from "@cafe/contracts";

export class StaffFailure extends Error {
  constructor(
    readonly status: number,
    readonly delay = 0,
  ) {
    super("Staff API request failed");
  }
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
function branch(value: unknown): value is StaffBranch {
  return (
    record(value) &&
    typeof value.branch_id === "string" &&
    /^[a-f0-9-]{36}$/i.test(value.branch_id) &&
    typeof value.tenant === "string" &&
    typeof value.name === "string"
  );
}
function parseSession(data: unknown): StaffSession {
  if (record(data)) {
    if (data.authenticated === false) return { authenticated: false };
    if (
      data.authenticated === true &&
      Array.isArray(data.branches) &&
      data.branches.every(branch) &&
      (data.selected === null || typeof data.selected === "string")
    ) {
      return {
        authenticated: true,
        branches: data.branches,
        selected: data.selected,
      };
    }
  }
  throw new StaffFailure(502);
}

export function staffClient(send: typeof fetch, csrf: () => string) {
  async function request(path: string, body?: object): Promise<unknown> {
    const response = await send("/api/v1/" + path + "/", {
      method: body ? "POST" : "GET",
      credentials: "same-origin",
      mode: "same-origin",
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(12000),
      ...(body
        ? {
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": csrf(),
            },
            body: JSON.stringify(body),
          }
        : {}),
    });
    if (!response.ok)
      throw new StaffFailure(
        response.status,
        Number(response.headers.get("Retry-After")) || 60,
      );
    return response.status === 204 ? null : await response.json();
  }
  return {
    session: async () => parseSession(await request("staff/session")),
    login: async (data: StaffCredentials) =>
      parseSession(await request("staff/login", data)),
    logout: async () => {
      if ((await request("staff/logout", {})) !== null)
        throw new StaffFailure(502);
    },
    select: async (data: StaffBranchSelection): Promise<StaffBranchResult> => {
      const result = await request("staff/branch", data);
      if (!record(result) || result.selected !== data.branch_id)
        throw new StaffFailure(502);
      return { selected: data.branch_id };
    },
    read: async (id: string): Promise<BranchDetail> => {
      const data = await request("branches/" + encodeURIComponent(id));
      if (!record(data) || data.id !== id || typeof data.name !== "string")
        throw new StaffFailure(502);
      return { id, name: data.name };
    },
  };
}
