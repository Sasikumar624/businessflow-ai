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

export interface PlanPreview {
  run_id: string;
  plan_version: number;
  plan_hash: string;
  normalized_request: {
    company_name: string;
    contact_name: string;
    contact_email: string;
    consent_confirmed: true;
  };
  plan: { steps: PlanStep[] };
  mode: "live" | "replay";
  model: string | null;
  prompt_version: string | null;
}

export type PlanStep =
  | {
      step_id: "create_customer";
      tool: "create_customer";
      arguments: {
        company_name: string;
        contact_name: string;
        contact_email: string;
      };
    }
  | {
      step_id: "upsert_crm";
      tool: "upsert_crm";
      arguments: { contact_email: string };
    }
  | {
      step_id: "draft_welcome_email";
      tool: "draft_welcome_email";
      arguments: { contact_email: string; subject: string; body: string };
    };

export interface ApprovalDecisionResponse {
  run_id: string;
  plan_version: number;
  plan_hash: string;
  decision: "APPROVED" | "REJECTED";
  decided_at: string;
  simulated: boolean;
}

export interface ApprovalResumeResponse {
  run_id: string;
  plan_version: number;
  plan_hash: string;
  approval_id: string;
  status: "EXECUTING" | "COMPLETED" | "FAILED";
  approval_committed: true;
  execution_started: true;
  receipt_count: number;
  failure_code: string | null;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
  };
}
