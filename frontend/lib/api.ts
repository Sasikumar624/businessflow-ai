import type {
  CustomerIntake,
  LiveRunResponse,
  AuthResponse,
  ApiErrorEnvelope,
  ApprovalDecisionResponse,
  ApprovalResumeResponse,
  PlanPreview,
  ReplayRunCreateResponse,
  RunListResponse,
  RunReport,
  AuditEvent,
  SessionInfo,
  RegistrationResponse,
  StaffRole,
} from "./types";

function apiBaseUrl(): string {
  const configuredUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (configuredUrl !== undefined) return configuredUrl;
  if (process.env.NODE_ENV === "development" && typeof window !== "undefined") {
    return `http://${window.location.hostname}:8000`;
  }
  return "";
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isRunStatus(value: unknown): boolean {
  return (
    typeof value === "string" &&
    [
      "QUEUED",
      "PLANNING",
      "NEEDS_INPUT",
      "WAITING_APPROVAL",
      "EXECUTING",
      "COMPLETED",
      "REJECTED",
      "FAILED",
    ].includes(value)
  );
}

function isMode(value: unknown): boolean {
  return value === "replay" || value === "live" || value === "local";
}

function isAuthResponse(value: unknown): value is AuthResponse {
  return (
    isRecord(value) &&
    typeof value.session_id === "string" &&
    (value.role === "operator" ||
      value.role === "approver" ||
      value.role === "demo") &&
    isMode(value.mode) &&
    typeof value.expires_at === "string" &&
    typeof value.is_demo === "boolean" &&
    typeof value.simulated_approval === "boolean" &&
    typeof value.csrf_token === "string"
  );
}

function isSessionInfo(value: unknown): value is SessionInfo {
  return (
    isAuthResponse(value) &&
    "can_create_runs" in value &&
    typeof value.can_create_runs === "boolean" &&
    "can_approve" in value &&
    typeof value.can_approve === "boolean" &&
    "can_use_live" in value &&
    typeof value.can_use_live === "boolean"
  );
}

function isRegistrationResponse(value: unknown): value is RegistrationResponse {
  return (
    isRecord(value) &&
    value.status === "pending_activation" &&
    typeof value.message === "string"
  );
}

function isRunList(value: unknown): value is RunListResponse {
  return (
    isRecord(value) &&
    Array.isArray(value.items) &&
    value.items.every(
      (item: unknown) =>
        isRecord(item) &&
        typeof item.run_id === "string" &&
        isRunStatus(item.status) &&
        isMode(item.mode) &&
        typeof item.created_at === "string" &&
        (typeof item.plan_version === "number" || item.plan_version === null) &&
        (typeof item.failure_code === "string" || item.failure_code === null),
    ) &&
    typeof value.limit === "number" &&
    typeof value.offset === "number"
  );
}

function isRunReport(value: unknown): value is RunReport {
  return (
    isRecord(value) &&
    typeof value.run_id === "string" &&
    isRunStatus(value.status) &&
    isMode(value.mode) &&
    typeof value.verification_passed === "boolean" &&
    isRecord(value.effects) &&
    typeof value.effects.customers_created === "number" &&
    typeof value.effects.crm_records_written === "number" &&
    typeof value.effects.email_drafts_created === "number" &&
    value.effects.emails_sent === 0 &&
    typeof value.receipt_count === "number" &&
    typeof value.attempt_count === "number" &&
    (typeof value.failure_code === "string" || value.failure_code === null) &&
    (typeof value.plan_version === "number" || value.plan_version === null) &&
    (typeof value.plan_hash === "string" || value.plan_hash === null) &&
    typeof value.resume_eligible === "boolean" &&
    Array.isArray(value.steps) &&
    value.steps.every(
      (step: unknown) =>
        isRecord(step) &&
        typeof step.step_id === "string" &&
        typeof step.tool === "string" &&
        ["PENDING", "IN_PROGRESS", "SUCCEEDED", "FAILED", "UNKNOWN"].includes(
          String(step.state),
        ) &&
        Array.isArray(step.attempts) &&
        (step.receipt === null || isRecord(step.receipt)),
    )
  );
}

function isAuditEvents(value: unknown): value is AuditEvent[] {
  return (
    Array.isArray(value) &&
    value.every(
      (event: unknown) =>
        isRecord(event) &&
        typeof event.id === "string" &&
        typeof event.event_type === "string" &&
        isRecord(event.metadata) &&
        typeof event.created_at === "string",
    )
  );
}

function isReplayRun(value: unknown): value is ReplayRunCreateResponse {
  return (
    isRecord(value) &&
    typeof value.run_id === "string" &&
    isRunStatus(value.status) &&
    value.mode === "replay" &&
    (value.fixture_id === "acme_onboarding" ||
      value.fixture_id === "northstar_onboarding") &&
    (typeof value.plan_version === "number" || value.plan_version === null) &&
    (typeof value.failure_code === "string" || value.failure_code === null)
  );
}

function isLiveRun(value: unknown): value is LiveRunResponse {
  return (
    isRecord(value) &&
    typeof value.run_id === "string" &&
    isRunStatus(value.status) &&
    value.mode === "live" &&
    (typeof value.plan_version === "number" || value.plan_version === null) &&
    (typeof value.failure_code === "string" || value.failure_code === null) &&
    Array.isArray(value.missing_fields) &&
    value.missing_fields.every((field) => typeof field === "string")
  );
}

function isPlanStep(value: unknown): boolean {
  if (!isRecord(value) || !isRecord(value.arguments)) return false;
  if (value.tool === "create_customer") {
    return (
      value.step_id === "create_customer" &&
      typeof value.arguments.company_name === "string" &&
      typeof value.arguments.contact_name === "string" &&
      typeof value.arguments.contact_email === "string"
    );
  }
  if (value.tool === "upsert_crm") {
    return (
      value.step_id === "upsert_crm" &&
      typeof value.arguments.contact_email === "string"
    );
  }
  if (value.tool === "update_customer_profile") {
    return (
      value.step_id === value.tool &&
      typeof value.arguments.customer_id === "string" &&
      typeof value.arguments.expected_revision === "number" &&
      isRecord(value.arguments.profile) &&
      typeof value.arguments.profile.industry === "string" &&
      typeof value.arguments.profile.requirements === "string" &&
      typeof value.arguments.profile.preferred_language === "string" &&
      typeof value.arguments.profile.notes === "string"
    );
  }
  if (value.tool === "apply_onboarding_task") {
    return (
      value.step_id === value.tool &&
      typeof value.arguments.customer_id === "string" &&
      typeof value.arguments.expected_revision === "number" &&
      (value.arguments.task_id === null ||
        typeof value.arguments.task_id === "string") &&
      isRecord(value.arguments.task) &&
      typeof value.arguments.task.title === "string" &&
      typeof value.arguments.task.status === "string"
    );
  }
  return (
    value.tool === "draft_welcome_email" &&
    value.step_id === "draft_welcome_email" &&
    typeof value.arguments.contact_email === "string" &&
    typeof value.arguments.subject === "string" &&
    typeof value.arguments.body === "string"
  );
}

function isPlanPreview(value: unknown): value is PlanPreview {
  return (
    isRecord(value) &&
    typeof value.owner_session_active === "boolean" &&
    typeof value.run_id === "string" &&
    typeof value.plan_version === "number" &&
    typeof value.plan_hash === "string" &&
    /^[a-f0-9]{64}$/.test(value.plan_hash) &&
    isRecord(value.normalized_request) &&
    typeof value.normalized_request.company_name === "string" &&
    typeof value.normalized_request.contact_name === "string" &&
    typeof value.normalized_request.contact_email === "string" &&
    value.normalized_request.consent_confirmed === true &&
    (value.normalized_request.workspace === undefined ||
      isRecord(value.normalized_request.workspace)) &&
    (value.normalized_request.change === undefined ||
      isRecord(value.normalized_request.change)) &&
    isRecord(value.plan) &&
    Array.isArray(value.plan.steps) &&
    value.plan.steps.every(isPlanStep) &&
    (value.mode === "live" || value.mode === "replay") &&
    (typeof value.model === "string" || value.model === null) &&
    (typeof value.prompt_version === "string" || value.prompt_version === null)
  );
}

function isApprovalDecision(value: unknown): value is ApprovalDecisionResponse {
  return (
    isRecord(value) &&
    typeof value.run_id === "string" &&
    typeof value.plan_version === "number" &&
    typeof value.plan_hash === "string" &&
    (value.decision === "APPROVED" || value.decision === "REJECTED") &&
    typeof value.decided_at === "string" &&
    typeof value.simulated === "boolean"
  );
}

function isApprovalResume(value: unknown): value is ApprovalResumeResponse {
  return (
    isRecord(value) &&
    typeof value.run_id === "string" &&
    typeof value.plan_version === "number" &&
    typeof value.plan_hash === "string" &&
    typeof value.approval_id === "string" &&
    (value.status === "EXECUTING" ||
      value.status === "COMPLETED" ||
      value.status === "FAILED") &&
    value.approval_committed === true &&
    value.execution_started === true &&
    typeof value.receipt_count === "number" &&
    (typeof value.failure_code === "string" || value.failure_code === null)
  );
}

function errorEnvelope(value: unknown): ApiErrorEnvelope {
  if (!isRecord(value) || !isRecord(value.error)) return {};
  const { code, message } = value.error;
  return {
    error: {
      ...(typeof code === "string" ? { code } : {}),
      ...(typeof message === "string" ? { message } : {}),
    },
  };
}

export async function requestJson<T>(
  path: string,
  isResponse: (value: unknown) => value is T,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "The service could not be reached. Check the API connection and try again.",
      0,
      "network_error",
    );
  }

  if (!response.ok) {
    let payload: ApiErrorEnvelope = {};
    try {
      payload = errorEnvelope(await response.json());
    } catch {
      // Use a stable message if the service did not return its documented error envelope.
    }
    throw new ApiError(
      payload.error?.message ?? "The request could not be completed.",
      response.status,
      payload.error?.code ?? "request_failed",
    );
  }

  if (response.status === 204) {
    const empty: unknown = undefined;
    if (!isResponse(empty)) {
      throw new ApiError(
        "The service returned an invalid response.",
        response.status,
        "invalid_response",
      );
    }
    return empty;
  }
  const payload: unknown = await response.json();
  if (!isResponse(payload)) {
    throw new ApiError(
      "The service returned an invalid response.",
      response.status,
      "invalid_response",
    );
  }
  return payload;
}

export const api = {
  register: (username: string, password: string) =>
    requestJson("/api/v1/auth/register", isRegistrationResponse, {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  submitCustomer: (intake: CustomerIntake, csrfToken: string, runId?: string) =>
    requestJson(
      runId
        ? `/api/v1/runs/${encodeURIComponent(runId)}/live-replan`
        : "/api/v1/runs/live",
      isLiveRun,
      {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        body: JSON.stringify({
          ...intake,
          company_name: intake.company_name.trim() || null,
          contact_name: intake.contact_name.trim() || null,
          contact_email: intake.contact_email.trim() || null,
          request_text: intake.request_text.trim() || null,
        }),
      },
    ),
  currentSession: () => requestJson("/api/v1/auth/me", isSessionInfo),
  createDemoSession: () =>
    requestJson("/api/v1/auth/demo", isAuthResponse, { method: "POST" }),
  login: (username: string, password: string, expectedRole?: StaffRole) =>
    requestJson("/api/v1/auth/login", isAuthResponse, {
      method: "POST",
      body: JSON.stringify({ username, password, expected_role: expectedRole }),
    }),
  logout: (csrfToken: string) =>
    requestJson<void>("/api/v1/auth/logout", (_value): _value is void => true, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
    }),
  listRuns: () => requestJson("/api/v1/runs?limit=25&offset=0", isRunList),
  runReport: (runId: string) =>
    requestJson(
      `/api/v1/runs/${encodeURIComponent(runId)}/report`,
      isRunReport,
    ),
  runAudit: (runId: string) =>
    requestJson(
      `/api/v1/runs/${encodeURIComponent(runId)}/audit?limit=50`,
      isAuditEvents,
    ),
  createReplayRun: (
    fixtureId: "acme_onboarding" | "northstar_onboarding",
    csrfToken: string,
  ) =>
    requestJson("/api/v1/runs", isReplayRun, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ fixture_id: fixtureId, consent_confirmed: true }),
    }),
  previewPlan: (runId: string) =>
    requestJson(
      `/api/v1/runs/${encodeURIComponent(runId)}/plan`,
      isPlanPreview,
    ),
  replanFixture: (
    runId: string,
    fixtureId: "acme_onboarding" | "northstar_onboarding",
    csrfToken: string,
  ) =>
    requestJson(
      `/api/v1/runs/${encodeURIComponent(runId)}/replan`,
      isReplayRun,
      {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        body: JSON.stringify({
          fixture_id: fixtureId,
          consent_confirmed: true,
        }),
      },
    ),
  decideRun: (
    runId: string,
    decision: "approve" | "reject",
    planVersion: number,
    planHash: string,
    csrfToken: string,
    reason?: string,
  ) =>
    requestJson(
      `/api/v1/runs/${encodeURIComponent(runId)}/${decision}`,
      isApprovalDecision,
      {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        body: JSON.stringify({
          plan_version: planVersion,
          plan_hash: planHash,
          reason,
        }),
      },
    ),
  resumeRun: (
    runId: string,
    planVersion: number,
    planHash: string,
    csrfToken: string,
  ) =>
    requestJson(
      `/api/v1/runs/${encodeURIComponent(runId)}/resume`,
      isApprovalResume,
      {
        method: "POST",
        headers: { "X-CSRF-Token": csrfToken },
        body: JSON.stringify({
          plan_version: planVersion,
          plan_hash: planHash,
        }),
      },
    ),
};
