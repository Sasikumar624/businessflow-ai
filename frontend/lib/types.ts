export type SessionRole = "operator" | "approver" | "demo";
export type RunMode = "replay" | "live" | "local";
export type RunStatus =
  | "QUEUED"
  | "PLANNING"
  | "NEEDS_INPUT"
  | "WAITING_APPROVAL"
  | "EXECUTING"
  | "COMPLETED"
  | "REJECTED"
  | "FAILED";

export interface SessionInfo {
  session_id: string;
  role: SessionRole;
  mode: RunMode;
  expires_at: string;
  is_demo: boolean;
  simulated_approval: boolean;
  csrf_token: string;
  can_create_runs: boolean;
  can_approve: boolean;
  can_use_live: boolean;
}

export type AuthResponse = Omit<
  SessionInfo,
  "can_create_runs" | "can_approve" | "can_use_live"
>;

export interface RunSummary {
  run_id: string;
  status: RunStatus;
  mode: RunMode;
  created_at: string;
  plan_version: number | null;
  failure_code: string | null;
}

export interface RunListResponse {
  items: RunSummary[];
  limit: number;
  offset: number;
}

export interface ReplayRunCreateResponse {
  run_id: string;
  status: RunStatus;
  mode: "replay";
  fixture_id: "acme_onboarding" | "northstar_onboarding";
  plan_version: number | null;
  failure_code: string | null;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
  };
}
