/** HTTPS POST /api/v1/platform/activation/ without cookies. Trial only. */
export type TrialRequest = {
  token: string;
  attempt: string;
  public: string;
  proof: string;
} & (
  | { step: "reserve"; challenge: "" }
  | { step: "confirm"; challenge: string }
);

export type TrialResponse =
  | { state: "reserved"; challenge: string }
  | {
      state: "active";
      receipt: string;
      plan: "standard" | "pro";
      mode: "online" | "offline" | "hybrid";
    }
  | { state: "denied" | "limited" };
