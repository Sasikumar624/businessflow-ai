import type {
  AuthResponse,
  ApiErrorEnvelope,
  ReplayRunCreateResponse,
  RunListResponse,
  SessionInfo,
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

async function requestJson<T>(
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
  currentSession: () => requestJson("/api/v1/auth/me", isSessionInfo),
  createDemoSession: () =>
    requestJson("/api/v1/auth/demo", isAuthResponse, { method: "POST" }),
  login: (username: string, password: string) =>
    requestJson("/api/v1/auth/login", isAuthResponse, {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: (csrfToken: string) =>
    requestJson<void>("/api/v1/auth/logout", (_value): _value is void => true, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
    }),
  listRuns: () => requestJson("/api/v1/runs?limit=25&offset=0", isRunList),
  createReplayRun: (
    fixtureId: "acme_onboarding" | "northstar_onboarding",
    csrfToken: string,
  ) =>
    requestJson("/api/v1/runs", isReplayRun, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ fixture_id: fixtureId, consent_confirmed: true }),
    }),
};
