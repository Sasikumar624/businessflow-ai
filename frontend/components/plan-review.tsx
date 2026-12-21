import type { PlanPreview, PlanStep, SessionInfo } from "../lib/types";

type FixtureId = "acme_onboarding" | "northstar_onboarding";

const fixtures: { id: FixtureId; company: string; contact: string }[] = [
  { id: "acme_onboarding", company: "Acme Ltd", contact: "Priya Sharma" },
  {
    id: "northstar_onboarding",
    company: "Northstar Labs",
    contact: "Jordan Lee",
  },
];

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
  onDecision: (decision: "approve" | "reject" | "resume") => void;
  onClose: () => void;
}

const stepTitles: Record<PlanStep["tool"], string> = {
  create_customer: "Create customer record",
  upsert_crm: "Add to sandbox CRM",
  draft_welcome_email: "Prepare welcome email draft",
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
  const canCorrect =
    !readOnly &&
    session.can_create_runs &&
    session.mode === "replay" &&
    (session.role === "operator" || session.is_demo);

  return (
    <section className="plan-review" aria-labelledby="plan-review-title">
      <div className="plan-review-heading">
        <div>
          <div className="panel-kicker">EXACT PLAN PREVIEW</div>
          <h3 id="plan-review-title">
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
        {plan.plan.steps.map((step) => (
          <li key={step.step_id}>
            <span className="plan-step-number">
              {step.step_id === "create_customer"
                ? "1"
                : step.step_id === "upsert_crm"
                  ? "2"
                  : "3"}
            </span>
            <div className="plan-step-content">
              <strong>{stepTitles[step.tool]}</strong>
              <dl>
                {Object.entries(step.arguments).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key.replaceAll("_", " ")}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </li>
        ))}
      </ol>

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
              : "The original operator session ended. Ask the operator to submit a new request and stay signed in during review."}
          </p>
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
                onClick={() => onDecision("reject")}
                disabled={busy}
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
            : "Stay signed in until review and execution finish. An authorized reviewer can open this request from a separate browser session."}
        </p>
      )}
    </section>
  );
}
