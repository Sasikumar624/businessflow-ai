import { useState } from "react";
import type { ReactNode } from "react";
import type { PlanPreview, PlanStep, SessionInfo } from "../lib/types";
import { replaySamples as fixtures } from "../lib/replay-samples";
import type { FixtureId } from "../lib/replay-samples";

interface PlanReviewProps {
  readOnly?: boolean;
  plan: PlanPreview;
  session: SessionInfo;
  busy: boolean;
  correctionFixtureId: FixtureId;
  correctionConsent: boolean;
  approvalCommitted: boolean;
  onCorrectionFixtureChange: (value: FixtureId) => void;
  onCorrectionConsentChange: (value: boolean) => void;
  onReplan: () => void;
  onDecision: (
    decision: "approve" | "reject" | "resume",
    reason?: string,
  ) => void;
  onClose: () => void;
}

const stepTitles: Record<PlanStep["tool"], string> = {
  create_customer: "Create customer record",
  upsert_crm: "Add to sandbox CRM",
  draft_welcome_email: "Prepare welcome email draft",
  update_customer_profile: "Update approved customer profile",
  apply_onboarding_task: "Apply approved checklist change",
};

export function PlanReview({
  readOnly = false,
  plan,
  session,
  busy,
  correctionFixtureId,
  correctionConsent,
  approvalCommitted,
  onCorrectionFixtureChange,
  onCorrectionConsentChange,
  onReplan,
  onDecision,
  onClose,
}: PlanReviewProps) {
  const [rejectionReason, setRejectionReason] = useState("");
  const canCorrect =
    plan.model !== "human-authored" &&
    !plan.normalized_request.change &&
    !readOnly &&
    session.can_create_runs &&
    session.mode === "replay" &&
    (session.role === "operator" || session.is_demo);

  return (
    <section className="plan-review" aria-labelledby="plan-review-title">
      <div className="plan-review-heading">
        <div>
          <div className="panel-kicker">EXACT PLAN PREVIEW</div>
          <h3 id="plan-review-title" tabIndex={-1}>
            {readOnly ? "Saved plan and draft text" : "Review this plan"}
          </h3>
        </div>
        <button className="text-button" type="button" onClick={onClose}>
          Close
        </button>
      </div>

      <div className="plan-request-summary">
        <div>
          <span>Company</span>
          <strong>{plan.normalized_request.company_name}</strong>
        </div>
        <div>
          <span>Contact</span>
          <strong>{plan.normalized_request.contact_name}</strong>
        </div>
        <div>
          <span>Email</span>
          <strong>{plan.normalized_request.contact_email}</strong>
        </div>
      </div>

      <ol className="plan-steps">
        {plan.plan.steps.map((step, index) => (
          <li key={step.step_id}>
            <span className="plan-step-number">{index + 1}</span>
            <div className="plan-step-content">
              <strong>
                {"archive" in step.arguments && step.arguments.archive === true
                  ? step.tool === "apply_onboarding_task"
                    ? "Delete checklist task (retain audit history)"
                    : "Delete customer (retain audit history)"
                  : stepTitles[step.tool]}
              </strong>
              <dl>
                {Object.entries(step.arguments).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key.replaceAll("_", " ")}</dt>
                    <dd>{renderValue(value)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </li>
        ))}
      </ol>

      {plan.normalized_request.workspace && (
        <section className="workspace-callout">
          <h4>
            {plan.normalized_request.change
              ? "Saved values before proposed change"
              : "Proposed profile, checklist and template snapshot"}
          </h4>
          {renderValue(plan.normalized_request.workspace)}
        </section>
      )}
      {plan.model === "human-authored" && (
        <p>Human-authored proposal. No model inference was used.</p>
      )}
      <div className="plan-binding">
        <span>
          Plan version <strong>{plan.plan_version}</strong> ·{" "}
          {plan.mode.toUpperCase()} mode
        </span>
        <span>Approval fingerprint</span>
        <code>{plan.plan_hash}</code>
      </div>

      {canCorrect && (
        <div className="plan-correction">
          <div>
            <strong>Need to change the sample?</strong>
            <p>
              Choose another example to make a new plan. Any earlier approval
              will no longer apply to the changed plan.
            </p>
          </div>
          <label htmlFor="correction-fixture">Replacement sample</label>
          <select
            id="correction-fixture"
            value={correctionFixtureId}
            onChange={(event) =>
              onCorrectionFixtureChange(event.target.value as FixtureId)
            }
          >
            {fixtures.map((fixture) => (
              <option key={fixture.id} value={fixture.id}>
                {fixture.company} · {fixture.contact}
              </option>
            ))}
          </select>
          <label className="consent-row">
            <input
              type="checkbox"
              checked={correctionConsent}
              onChange={(event) =>
                onCorrectionConsentChange(event.target.checked)
              }
            />
            <span>
              I confirm the selected synthetic contact has consented to
              onboarding and processing.
            </span>
          </label>
          <button
            className="button button-secondary"
            type="button"
            onClick={onReplan}
            disabled={busy || !correctionConsent}
          >
            {busy ? "Updating plan…" : "Replace and replan"}
          </button>
        </div>
      )}

      {readOnly ? (
        <p>
          This is a read-only view of the saved proposal. Email text is a draft;
          delivery is disabled.
        </p>
      ) : session.can_approve ? (
        <div className="decision-actions">
          <p>
            {plan.owner_session_active
              ? "Approval applies to this exact plan and starts sandbox execution."
              : "The requesting operator account is unavailable. Approval is blocked."}
          </p>
          {!approvalCommitted && (
            <label className="stack-form" htmlFor="rejection-reason">
              Reason if rejecting
              <textarea
                id="rejection-reason"
                maxLength={1000}
                rows={2}
                value={rejectionReason}
                onChange={(e) => setRejectionReason(e.target.value)}
              />
            </label>
          )}
          {approvalCommitted ? (
            <button
              className="button button-primary"
              type="button"
              onClick={() => onDecision("resume")}
              disabled={busy || !plan.owner_session_active}
            >
              {busy ? "Resuming approved run…" : "Resume approved run"}
            </button>
          ) : (
            <div>
              <button
                className="button button-secondary"
                type="button"
                onClick={() => onDecision("reject", rejectionReason.trim())}
                disabled={busy || !rejectionReason.trim()}
              >
                Reject plan
              </button>
              <button
                className="button button-primary"
                type="button"
                onClick={() => onDecision("approve")}
                disabled={busy || !plan.owner_session_active}
              >
                {busy ? "Saving decision…" : "Approve exact plan"}
              </button>
            </div>
          )}
        </div>
      ) : (
        <p className="decision-hint">
          {session.is_demo
            ? "This sample stays in your demo session. You can review and change it here. Staff approvals are available for private operator requests only."
            : "Your request stays available after sign-in. An independent approver can review it in their own authenticated session."}
        </p>
      )}
    </section>
  );
}

function renderValue(value: unknown): ReactNode {
  if (value === null || value === undefined) return "Not specified";
  if (Array.isArray(value))
    return value.length ? (
      <ul>
        {value.map((item, index) => (
          <li key={index}>{renderValue(item)}</li>
        ))}
      </ul>
    ) : (
      "None"
    );
  if (typeof value === "object")
    return (
      <dl>
        {Object.entries(value).map(([key, nested]) => (
          <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd>{renderValue(nested)}</dd>
          </div>
        ))}
      </dl>
    );
  return String(value);
}
