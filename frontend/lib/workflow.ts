import type { MessageTone } from "./types";

export function runFeedbackTone(status: string): MessageTone {
  if (status === "FAILED") return "error";
  if (status === "NEEDS_INPUT") return "warning";
  if (status === "COMPLETED") return "success";
  return "info";
}

export function planningFailure(code: string | null): string {
  const messages: Record<string, string> = {
    planner_provider_rate_limited:
      "The AI provider rate-limited the request. Wait before retrying; no paid fallback is used.",
    planner_quota_exceeded:
      "The application's live-planning allowance is exhausted. Wait for the quota window to reset.",
    planner_provider_authentication_failed:
      "The AI provider rejected the server credentials. Ask the administrator to check the private provider configuration.",
    planner_provider_request_rejected:
      "The AI provider rejected the planning request. Ask the administrator to check provider compatibility.",
    planner_provider_connection_failed:
      "The server could not connect to the AI provider. Try again later.",
    planner_provider_timeout:
      "The AI provider took too long to respond. Try again later.",
    planner_live_disabled:
      "Live planning is switched off for this session. Replay examples remain separate from live AI.",
    planner_invalid_output:
      "The AI response could not be validated. No business records were created.",
    planner_semantic_invalid:
      "The proposed plan did not satisfy the request policy. Check the synthetic intake, including its .test email, before retrying.",
    planner_unavailable:
      "The AI provider was unavailable. No more specific cause was recorded; planning created no business records.",
    tool_timeout:
      "A sandbox tool timed out. Inspect the receipts and verified effects below before retrying execution.",
  };
  return code
    ? (messages[code] ??
        `The run stopped (${code}). Review its report before retrying.`)
    : "Review the request details and try again.";
}
