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
    session.can_create_runs &&
    session.mode === "replay" &&
    (session.role === "operator" || session.is_demo);

  return (
    <section className="plan-review" aria-labelledby="plan-review-title">
      <div className="plan-review-heading">
        <div>
          <div className="panel-kicker">EXACT PLAN PREVIEW</div>
          <h3 id="plan-review-title">Review before deciding</h3>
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
        <code>{plan.plan_hash}</code>
      </div>

      {canCorrect && (
        <div className="plan-correction">
          <div>
            <strong>Need to correct the request?</strong>
            <p>
              Choose another packaged example. This creates a new plan version
              and invalidates this preview’s approval digest.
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

      {session.can_approve ? (
        <div className="decision-actions">
          <p>
            These actions are bound to the exact version and digest shown above.
            Approval starts the authorized execution path.
          </p>
          {approvalCommitted ? (
            <button
              className="button button-primary"
              type="button"
              onClick={() => onDecision("resume")}
              disabled={busy}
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
                disabled={busy}
              >
                {busy ? "Saving decision…" : "Approve exact plan"}
              </button>
            </div>
          )}
        </div>
      ) : (
        <p className="decision-hint">
          {session.is_demo
            ? "Replay demo sessions can preview and correct fixtures. Approval requires a separately authenticated approver."
            : "An authorized approver must sign in to approve or reject this plan."}
        </p>
      )}
    </section>
  );
}
