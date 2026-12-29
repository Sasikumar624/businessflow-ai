export type StaffRole = "operator" | "approver";
export type SessionRole = StaffRole | "demo";
export interface StaffCredentials {
  username: string;
  password: string;
  expected_role: StaffRole;
}
export type MessageTone = "info" | "success" | "warning" | "error";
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

export interface RunReport {
  run_id: string;
  status: RunStatus;
  mode: RunMode;
  verification_passed: boolean;
  effects: {
    customers_created: number;
    crm_records_written: number;
    email_drafts_created: number;
    emails_sent: 0;
  };
  receipt_count: number;
  attempt_count: number;
  failure_code: string | null;
  plan_version: number | null;
  plan_hash: string | null;
  resume_eligible: boolean;
  steps: {
    step_id: string;
    tool: string;
    state: "PENDING" | "IN_PROGRESS" | "SUCCEEDED" | "FAILED" | "UNKNOWN";
    attempts: {
      cycle: number;
      attempt_number: number;
      outcome: string;
      error_code: string | null;
      started_at: string;
      finished_at: string | null;
    }[];
    receipt: {
      receipt_id: string;
      record_table: string;
      record_id: string;
      committed_at: string;
      verified: boolean;
    } | null;
  }[];
}

export interface AuditEvent {
  id: string;
  event_type: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ReplayRunCreateResponse {
  run_id: string;
  status: RunStatus;
  mode: "replay";
  fixture_id: "acme_onboarding" | "northstar_onboarding";
  plan_version: number | null;
  failure_code: string | null;
}

export interface CustomerIntake {
  company_name: string;
  contact_name: string;
  contact_email: string;
  request_text: string;
  consent_confirmed: boolean;
  synthetic_confirmed: boolean;
}

export interface LiveRunResponse {
  run_id: string;
  status: RunStatus;
  mode: "live";
  plan_version: number | null;
  failure_code: string | null;
  missing_fields: string[];
}

export interface PlanPreview {
  owner_session_active: boolean;
  run_id: string;
  plan_version: number;
  plan_hash: string;
  normalized_request: {
    company_name: string;
    contact_name: string;
    contact_email: string;
    consent_confirmed: true;
    workspace?: Record<string, unknown>;
    change?: Record<string, unknown>;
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
    }
  | {
      step_id: "update_customer_profile";
      tool: "update_customer_profile";
      arguments: {
        customer_id: string;
        expected_revision: number;
        profile: Record<string, unknown>;
        details?: {
          company_name: string;
          contact_name: string;
          contact_email: string;
        };
        archive?: true;
      };
    }
  | {
      step_id: "apply_onboarding_task";
      tool: "apply_onboarding_task";
      arguments: {
        customer_id: string;
        expected_revision: number;
        task_id: string | null;
        task: Record<string, unknown>;
        archive?: true;
      };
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
export interface RegistrationResponse {
  status: "pending_activation";
  message: string;
}
