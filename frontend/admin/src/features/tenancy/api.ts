import type {
  DesktopLogin,
  ManagementGrant,
  PlaceSetup,
  SetupChange,
  SetupResult,
} from "@cafe/contracts";
export class Failure extends Error {
  constructor(readonly status: number) {
    super("Management API");
  }
}
async function send(
  path: string,
  body?: object,
  key?: string,
  customer = false,
): Promise<Response> {
  const response = await fetch(
    "/api/v1/management/" +
      path.split("/").map(encodeURIComponent).join("/") +
      (customer ? "/?view=customer" : "/"),
    {
      method: body ? "POST" : "GET",
      cache: "no-store",
      credentials: "same-origin",
      mode: "same-origin",
      redirect: "error",
      signal: AbortSignal.timeout(12000),
      ...(body
        ? {
            headers: {
              ...(body instanceof FormData
                ? {}
                : { "Content-Type": "application/json" }),
              "X-CSRFToken":
                document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)?.[1] ?? "",
              ...(key ? { "Idempotency-Key": key } : {}),
            },
            body: body instanceof FormData ? body : JSON.stringify(body),
          }
        : {}),
    },
  );
  if (!response.ok) throw new Failure(response.status);
  return response;
}
export async function request<T>(
  path: string,
  body?: object,
  key?: string,
  customer = false,
): Promise<T> {
  const response = await send(path, body, key, customer);
  return response.json();
}
async function logout() {
  const response = await send("logout", {});
  if (response.status !== 204) throw new Failure(502);
}
export const api = {
  session: () =>
    request<{ grants: ManagementGrant[]; operations?: boolean }>("session"),
  login: (username: string, password: string) =>
    request<DesktopLogin>("login", { username, password }),
  logout,
  load: (scope: string) => request<PlaceSetup>(scope),
  save: (scope: string, body: SetupChange, key: string) =>
    request<SetupResult>(scope, body, key),
};
