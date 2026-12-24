"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PlanReview } from "../components/plan-review";
import { CustomerIntake } from "../components/customer-intake";
import { ClarificationForm } from "../components/clarification-form";
import { StaffAccess } from "../components/staff-access";
import { StatusMessage } from "../components/status-message";
import { planningFailure, runFeedbackTone } from "../lib/workflow";
import { api, ApiError } from "../lib/api";
import { replaySamples as fixtureOptions } from "../lib/replay-samples";
import type { FixtureId } from "../lib/replay-samples";
import type {
  AuditEvent,
  MessageTone,
  PlanPreview,
  RunReport,
  RunSummary,
  SessionInfo,
  StaffCredentials,
  StaffRole,
  CustomerIntake as Intake,
} from "../lib/types";

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function statusClass(status: string): string {
  return `status status-${status.toLowerCase()}`;
}

function runStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    QUEUED: "Queued",
    PLANNING: "Preparing plan",
    NEEDS_INPUT: "Needs more information",
    WAITING_APPROVAL: "Waiting for approval",
    EXECUTING: "In progress",
    COMPLETED: "Complete",
    REJECTED: "Rejected",
    FAILED: "Failed",
  };
  return labels[status] ?? status.toLowerCase().replaceAll("_", " ");
}

function stepStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    PENDING: "Waiting",
    IN_PROGRESS: "In progress",
    SUCCEEDED: "Complete",
    FAILED: "Failed",
    UNKNOWN: "Effect unconfirmed; inspect before recovery",
  };
  return labels[status] ?? status.toLowerCase().replaceAll("_", " ");
}

function stepToolLabel(tool: string): string {
  const labels: Record<string, string> = {
    create_customer: "Create customer record",
    upsert_crm: "Add to CRM",
    draft_welcome_email: "Prepare welcome email",
  };
  return labels[tool] ?? tool.toLowerCase().replaceAll("_", " ");
}

export default function HomePage() {
  const router = useRouter();
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [csrfToken, setCsrfToken] = useState("");
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [activePlan, setActivePlan] = useState<PlanPreview | null>(null);
  const [readOnlyPlan, setReadOnlyPlan] = useState(false);
  const [activeReport, setActiveReport] = useState<RunReport | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [correctionFixtureId, setCorrectionFixtureId] = useState<FixtureId>(
    "northstar_onboarding",
  );
  const [correctionConsent, setCorrectionConsent] = useState(false);
  const [approvalCommitted, setApprovalCommitted] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState<{
    message: string;
    tone: MessageTone;
  } | null>(null);
  const notify = useCallback((message: string, tone: MessageTone = "info") => {
    setNotice(message ? { message, tone } : null);
  }, []);
  const [signingOut, setSigningOut] = useState(false);
  const [fixtureId, setFixtureId] = useState<FixtureId>("acme_onboarding");
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [intake, setIntake] = useState<Intake>({
    company_name: "",
    contact_name: "",
    contact_email: "",
    request_text: "",
    consent_confirmed: false,
    synthetic_confirmed: false,
  });
  const [correctionTarget, setCorrectionTarget] = useState<{
    sessionId: string;
    runId: string;
  } | null>(null);
  const correctingRun =
    correctionTarget?.sessionId === session?.session_id
      ? correctionTarget?.runId
      : undefined;
  const [initialSignInRole, setInitialSignInRole] =
    useState<StaffRole>("operator");

  const refreshDashboard = useCallback(async () => {
    setInitialSignInRole(
      new URLSearchParams(window.location.search).get("login") === "approver"
        ? "approver"
        : "operator",
    );
    setLoading(true);
    setError("");
    try {
      const current = await api.currentSession();
      setSession(current);
      setCsrfToken(current.csrf_token);
      const history = await api.listRuns();
      setRuns(history.items);
      const requestedRun = new URLSearchParams(window.location.search).get(
        "run",
      );
      if (requestedRun) {
        const [report, audit] = await Promise.all([
          api.runReport(requestedRun),
          api.runAudit(requestedRun),
        ]);
        setActiveReport(report);
        setAuditEvents(audit);
      } else {
        setActiveReport(null);
        setAuditEvents([]);
        if (requestedRun) window.history.replaceState(null, "", "/");
      }
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        setSession(null);
        setCsrfToken("");
        setRuns([]);
        setActiveReport(null);
        setAuditEvents([]);
        setActivePlan(null);
        setApprovalCommitted(false);
      } else {
        setError(errorMessage(reason));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (
      !activeReport ||
      !["PLANNING", "EXECUTING"].includes(activeReport.status)
    )
      return;
    const timer = window.setInterval(() => {
      void loadReport(activeReport.run_id);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [activeReport]);

  async function loadReport(runId: string) {
    try {
      const [report, audit] = await Promise.all([
        api.runReport(runId),
        api.runAudit(runId),
      ]);
      setActivePlan(null);
      setReadOnlyPlan(false);
      setActiveReport(report);
      setAuditEvents(audit);
      window.history.replaceState(
        null,
        "",
        `/?run=${encodeURIComponent(runId)}`,
      );
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        setSession(null);
        setCsrfToken("");
        setRuns([]);
        setActiveReport(null);
        setAuditEvents([]);
        setActivePlan(null);
        setApprovalCommitted(false);
        window.history.replaceState(null, "", "/");
      } else setError(errorMessage(reason));
    }
  }

  async function recoverRun(report: RunReport) {
    if (
      !session?.can_approve ||
      !report.resume_eligible ||
      report.plan_version === null ||
      !report.plan_hash
    )
      return;
    setBusy(true);
    setError("");
    try {
      const execution = await api.resumeRun(
        report.run_id,
        report.plan_version,
        report.plan_hash,
        csrfToken,
      );
      await Promise.all([
        loadReport(report.run_id),
        api.listRuns().then((history) => setRuns(history.items)),
      ]);
      notify(
        execution.status === "COMPLETED"
          ? "Recovery completed. The report reflects verified execution evidence."
          : `Recovery request returned ${runStatusLabel(execution.status)}. Review the report before continuing.`,
        runFeedbackTone(execution.status),
      );
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void Promise.resolve().then(refreshDashboard);
  }, [refreshDashboard]);

  async function authenticate(credentials?: StaffCredentials) {
    const useDemo = credentials === undefined;
    let authenticated = false;
    setBusy(true);
    setError("");
    notify("");
    try {
      const created = credentials
        ? await api.login(
            credentials.username,
            credentials.password,
            credentials.expected_role,
          )
        : await api.createDemoSession();
      setActivePlan(null);
      setApprovalCommitted(false);
      setActiveReport(null);
      setAuditEvents([]);
      if (useDemo) window.history.replaceState(null, "", "/");
      setCsrfToken(created.csrf_token);
      setConsentConfirmed(false);
      setCorrectionConsent(false);
      setIntake({
        company_name: "",
        contact_name: "",
        contact_email: "",
        request_text: "",
        consent_confirmed: false,
        synthetic_confirmed: false,
      });
      const current = await api.currentSession();
      setSession(current);
      setCsrfToken(current.csrf_token);
      authenticated = true;
      const requestedRun = new URLSearchParams(window.location.search).get(
        "run",
      );
      if (current.role === "approver" && !requestedRun) {
        router.push("/workspace?view=approvals");
        return;
      }
      const history = await api.listRuns();
      setRuns(history.items);
      if (requestedRun && !useDemo) await loadReport(requestedRun);
      notify(
        useDemo ? "Replay demo session started." : "You are signed in.",
        "success",
      );
    } catch (reason) {
      if (credentials && !authenticated) throw reason;
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setSigningOut(true);
    setError("");
    notify("Signing out…");
    try {
      try {
        await api.logout(csrfToken);
      } catch (reason) {
        // An expired/revoked session is already signed out on the server.
        if (!(reason instanceof ApiError) || reason.status !== 401)
          throw reason;
      }
      setIntake({
        company_name: "",
        contact_name: "",
        contact_email: "",
        request_text: "",
        consent_confirmed: false,
        synthetic_confirmed: false,
      });
      setSession(null);
      setCsrfToken("");
      setRuns([]);
      setActiveReport(null);
      setAuditEvents([]);
      setActivePlan(null);
      setApprovalCommitted(false);
      window.history.replaceState(null, "", "/");
      setInitialSignInRole("operator");
      notify("You have signed out.", "success");
    } catch (reason) {
      notify("");
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
      setSigningOut(false);
    }
  }

  async function createRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session?.can_create_runs || !consentConfirmed) return;
    setBusy(true);
    setError("");
    notify("");
    try {
      const created = correctingRun
        ? await api.replanFixture(correctingRun, fixtureId, csrfToken)
        : await api.createReplayRun(fixtureId, csrfToken);
      if (created.status === "WAITING_APPROVAL") {
        setActivePlan(await api.previewPlan(created.run_id));
        setReadOnlyPlan(false);
        setApprovalCommitted(false);
      }
      notify(
        created.status === "WAITING_APPROVAL"
          ? `Plan version ${created.plan_version} is ready for review. An independent approver can review this request from their own session.`
          : `Request saved. ${runStatusLabel(created.status)}. Check recent activity for the next step.`,
        runFeedbackTone(created.status),
      );
      if (session.is_demo && created.status === "WAITING_APPROVAL") {
        notify("Sample plan is ready. Open Review plan in recent activity.");
      }
      setCorrectionTarget(null);
      setConsentConfirmed(false);
      const history = await api.listRuns();
      setRuns(history.items);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function reviewPlan(runId: string, readOnly = false) {
    setBusy(true);
    setError("");
    notify("");
    try {
      const plan = await api.previewPlan(runId);
      if (activeReport?.run_id !== runId) {
        setActiveReport(null);
        setAuditEvents([]);
      }
      setActivePlan(plan);
      setReadOnlyPlan(readOnly);
      setApprovalCommitted(false);
      setCorrectionFixtureId(
        plan.normalized_request.company_name === "Acme Ltd"
          ? "northstar_onboarding"
          : "acme_onboarding",
      );
      setCorrectionConsent(false);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const reportRunId = activeReport?.run_id;
  useEffect(() => {
    const heading = activePlan
      ? "plan-review-title"
      : reportRunId
        ? "report-title"
        : null;
    if (heading) document.getElementById(heading)?.focus();
  }, [activePlan, reportRunId]);

  useEffect(() => {
    if (error) document.getElementById("workspace-error")?.focus();
  }, [error]);

  async function submitCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (
      !session?.can_use_live ||
      !session.can_create_runs ||
      !intake.synthetic_confirmed ||
      !intake.consent_confirmed
    )
      return;
    setBusy(true);
    setError("");
    notify("");
    try {
      const result = await api.submitCustomer(intake, csrfToken, correctingRun);
      setRuns((await api.listRuns()).items);
      if (result.status === "WAITING_APPROVAL") {
        setActivePlan(await api.previewPlan(result.run_id));
        setReadOnlyPlan(false);
        setApprovalCommitted(false);
        notify(
          "Your customer plan is ready. Keep this operator session signed in and use a separate browser profile for the approver.",
        );
        setCorrectionTarget(null);
      } else {
        setActivePlan(null);
        setCorrectionTarget({
          sessionId: session.session_id,
          runId: result.run_id,
        });
        notify(
          result.status === "NEEDS_INPUT"
            ? `Please complete or clarify: ${result.missing_fields.join(", ").replaceAll("_", " ")}.`
            : planningFailure(result.failure_code),
          runFeedbackTone(result.status),
        );
        await loadReport(result.run_id);
      }
      setIntake({
        ...intake,
        consent_confirmed: false,
        synthetic_confirmed: false,
      });
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function replanSelectedRun() {
    if (!activePlan || !correctionConsent) return;
    setBusy(true);
    setError("");
    notify("");
    try {
      const result = await api.replanFixture(
        activePlan.run_id,
        correctionFixtureId,
        csrfToken,
      );
      if (result.status !== "WAITING_APPROVAL") {
        setActivePlan(null);
        setCorrectionConsent(false);
        setRuns((await api.listRuns()).items);
        notify(
          `Request updated. ${runStatusLabel(result.status)}. Check recent activity for the next step.`,
          runFeedbackTone(result.status),
        );
        return;
      }
      const updatedPlan = await api.previewPlan(activePlan.run_id);
      setActivePlan(updatedPlan);
      setApprovalCommitted(false);
      setCorrectionConsent(false);
      setRuns((await api.listRuns()).items);
      notify(
        `Plan updated to version ${updatedPlan.plan_version}. The previous plan digest is no longer current.`,
      );
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function decidePlan(
    decision: "approve" | "reject" | "resume",
    rejectionReason?: string,
  ) {
    if (!activePlan) return;
    setBusy(true);
    setError("");
    notify("");
    try {
      if (decision === "reject") {
        await api.decideRun(
          activePlan.run_id,
          decision,
          activePlan.plan_version,
          activePlan.plan_hash,
          csrfToken,
          rejectionReason,
        );
        notify("Plan rejected. No business records were written.");
        setActivePlan(null);
        setRuns((await api.listRuns()).items);
      } else {
        if (decision === "approve") {
          try {
            await api.decideRun(
              activePlan.run_id,
              decision,
              activePlan.plan_version,
              activePlan.plan_hash,
              csrfToken,
            );
          } catch (reason) {
            if (
              !(reason instanceof ApiError) ||
              reason.code !== "decision_already_recorded"
            ) {
              throw reason;
            }
          }
          setApprovalCommitted(true);
        }
        const execution = await api.resumeRun(
          activePlan.run_id,
          activePlan.plan_version,
          activePlan.plan_hash,
          csrfToken,
        );
        await loadReport(activePlan.run_id);
        notify(
          execution.status === "COMPLETED"
            ? `Approval verified. Run completed with ${execution.receipt_count} execution receipts.`
            : execution.status === "FAILED"
              ? `Approval recorded, but execution failed (${execution.failure_code ?? "unknown error"}).`
              : `Approval recorded. Run status: ${execution.status}.`,
          runFeedbackTone(execution.status),
        );
        setActivePlan(null);
        setApprovalCommitted(false);
        setRuns((await api.listRuns()).items);
      }
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const selectedFixture = fixtureOptions.find(
    (fixture) => fixture.id === fixtureId,
  );

  return (
    <div className="workspace-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <aside className="workspace-rail">
        <Link className="brand" href="/" aria-label="BusinessFlow AI home">
          <span className="ribbon-mark" aria-hidden="true" />
          <span>
            BusinessFlow <strong>AI</strong>
          </span>
        </Link>
        <nav aria-label="Workspace navigation">
          {session && <Link href="/workspace">Customer workspace</Link>}
          {session ? (
            <>
              <a href="#run-history">
                <span aria-hidden="true">&#9776;</span>Run history
              </a>
              {session.can_create_runs && (
                <a href="#request-panel">
                  <span aria-hidden="true">+</span>New request
                </a>
              )}
              <a href="#access-panel">
                <span aria-hidden="true">&#9671;</span>Your access
              </a>
            </>
          ) : (
            !loading && (
              <>
                <a href="#employee-login">
                  <span aria-hidden="true">&#8627;</span>Staff sign in
                </a>
                <a href="#replay-demo">
                  <span aria-hidden="true">&#9655;</span>Replay demo
                </a>
              </>
            )
          )}
        </nav>
      </aside>
      <main className="app-shell" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <span className="breadcrumb">
            Workspace <span aria-hidden="true">/</span>{" "}
            <strong>Onboarding</strong>
          </span>
          {session ? (
            <div className="session-tools">
              <span className={`mode-chip mode-${session.mode}`}>
                <span className="mode-dot" />
                {session.mode.toUpperCase()} MODE
              </span>
              <span className="role-chip">
                {session.is_demo ? "Replay demo" : session.role}
              </span>
              <button
                className="text-button text-button-neutral"
                type="button"
                onClick={() => void signOut()}
                disabled={busy}
              >
                {signingOut ? "Signing out…" : "Sign out"}
              </button>
            </div>
          ) : (
            <span className="topbar-note">Synthetic data workspace</span>
          )}
        </header>

        <section className="intro">
          <div>
            <p className="eyebrow">CUSTOMER OPERATIONS</p>
            <h1>{session ? "Onboarding workspace" : "Customer onboarding"}</h1>
            <p className="intro-copy">
              {session
                ? "Prepare requests, review exact plans, and track results."
                : "Choose Employee or Approver sign in, or explore a synthetic onboarding request."}
            </p>
          </div>
          <div className="flow-art" aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
        </section>

        <details className="panel workflow-guide">
          <summary>
            <span className="workflow-guide-heading">
              <span className="workflow-guide-title">How onboarding works</span>
              <span className="workflow-guide-description">
                A clear path from customer request to verified results.
              </span>
            </span>
          </summary>
          <div className="workflow-guide-content">
            <p className="workflow-guide-intro">
              Staff prepare a proposal. An independent approver reviews the
              exact plan before any business records change.
            </p>
            <ol className="workflow-guide-steps" role="list">
              <li>
                <span className="workflow-guide-number" aria-hidden="true">
                  1
                </span>
                <div>
                  <strong>Prepare a request</strong>
                  <p>
                    Enter fictional customer details and confirm processing
                    consent.
                  </p>
                </div>
              </li>
              <li>
                <span className="workflow-guide-number" aria-hidden="true">
                  2
                </span>
                <div>
                  <strong>Review the proposal</strong>
                  <p>
                    Check the customer details and every proposed action,
                    including any email draft.
                  </p>
                </div>
              </li>
              <li>
                <span className="workflow-guide-number" aria-hidden="true">
                  3
                </span>
                <div>
                  <strong>Approve the exact plan</strong>
                  <p>
                    An independent approver reviews the saved proposal and
                    approves or rejects it.
                  </p>
                </div>
              </li>
              <li>
                <span className="workflow-guide-number" aria-hidden="true">
                  4
                </span>
                <div>
                  <strong>Check the results</strong>
                  <p>
                    After approval, the requested sandbox actions run. Review
                    verified effects and any steps that need attention.
                  </p>
                </div>
              </li>
            </ol>
            <div className="workflow-guide-notes">
              <div>
                <strong>Exploring the replay demo?</strong>
                <p>
                  Choose a saved example and inspect its proposal. Replay uses
                  no live AI and does not offer staff approval or execution.
                </p>
              </div>
              <div>
                <strong>Email stays draft only</strong>
                <p>
                  Email drafts are saved for review. No email is sent, and no
                  real CRM is connected.
                </p>
              </div>
            </div>
          </div>
        </details>

        {error && (
          <StatusMessage tone="error" id="workspace-error">
            {error}
          </StatusMessage>
        )}
        {notice && !error && (
          <StatusMessage tone={notice.tone}>{notice.message}</StatusMessage>
        )}

        {loading ? (
          <section className="loading-card" aria-live="polite">
            Checking your session…
          </section>
        ) : !session ? (
          <section className="login-grid">
            <StaffAccess
              initialRole={initialSignInRole}
              busy={busy}
              onSignIn={authenticate}
              onClearFeedback={() => {
                setError("");
                notify("");
              }}
            />

            <div className="panel demo-panel" id="replay-demo">
              <div className="panel-kicker">REPLAY SANDBOX</div>
              <h2>Try a sample request</h2>
              <p>
                Explore fictional customer examples using saved results. This
                demo does not call live AI or create business records.
              </p>
              <ul className="feature-list">
                <li>Two fictional customer examples</li>
                <li>Your activity stays in your session</li>
                <li>No account or AI key needed</li>
              </ul>
              <button
                className="button button-secondary button-wide"
                type="button"
                disabled={busy}
                onClick={() => void authenticate()}
              >
                {busy ? "Starting session…" : "Open replay demo"}
                <span aria-hidden="true">→</span>
              </button>
            </div>
          </section>
        ) : (
          <>
            <section className="workspace-grid">
              <div className="panel request-panel" id="request-panel">
                <div className="section-heading">
                  <div>
                    <div className="panel-kicker">
                      {session.can_approve ? "APPROVALS" : "NEW REQUEST"}
                    </div>
                    <h2>
                      {session.can_approve
                        ? "Review operator plans"
                        : correctingRun
                          ? "Correct this request"
                          : session.mode === "live"
                            ? "Enter customer details"
                            : "Create a sample plan"}
                    </h2>
                  </div>
                </div>
                <p className="panel-description">
                  {session.can_approve
                    ? "Open a request marked Waiting for approval to inspect its proposed actions and version."
                    : session.mode === "replay"
                      ? "Choose a fictional customer to prepare a plan from a saved example."
                      : "Enter fictional customer details for private live planning."}
                </p>

                {session.can_create_runs && session.mode === "replay" ? (
                  <form
                    className="stack-form request-form"
                    onSubmit={(event) => void createRun(event)}
                  >
                    <label htmlFor="fixture">Example customer</label>
                    <select
                      id="fixture"
                      value={fixtureId}
                      onChange={(event) => {
                        setFixtureId(event.target.value as FixtureId);
                        setConsentConfirmed(false);
                      }}
                    >
                      {fixtureOptions.map((fixture) => (
                        <option key={fixture.id} value={fixture.id}>
                          {fixture.company} · {fixture.contact}
                        </option>
                      ))}
                    </select>

                    {selectedFixture && (
                      <div className="fixture-preview" aria-live="polite">
                        <div className="avatar" aria-hidden="true">
                          {selectedFixture.company.slice(0, 1)}
                        </div>
                        <div>
                          <strong>{selectedFixture.company}</strong>
                          <span>
                            {selectedFixture.contact} · {selectedFixture.email}
                          </span>
                        </div>
                        <span className="synthetic-tag">SYNTHETIC</span>
                      </div>
                    )}

                    <label className="consent-row">
                      <input
                        type="checkbox"
                        checked={consentConfirmed}
                        onChange={(event) =>
                          setConsentConfirmed(event.target.checked)
                        }
                        required
                      />
                      <span>
                        I confirm this fictional contact has agreed to
                        onboarding and data processing.
                      </span>
                    </label>
                    <button
                      className="button button-primary button-wide"
                      type="submit"
                      disabled={busy || !consentConfirmed}
                    >
                      {busy
                        ? "Preparing plan…"
                        : correctingRun
                          ? "Submit correction"
                          : "Create sample plan"}
                      <span aria-hidden="true">→</span>
                    </button>
                    {correctingRun && (
                      <button
                        className="text-button"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setCorrectionTarget(null);
                          setConsentConfirmed(false);
                        }}
                      >
                        Cancel correction
                      </button>
                    )}
                    <p className="form-footnote">
                      This saves a sample plan only. It does not create a
                      customer, business record, or email draft.
                    </p>
                  </form>
                ) : session.can_create_runs && session.can_use_live ? (
                  <CustomerIntake
                    value={intake}
                    busy={busy}
                    correcting={Boolean(correctingRun)}
                    onChange={setIntake}
                    onSubmit={(event) => void submitCustomer(event)}
                  />
                ) : session.can_approve ? (
                  <a className="button button-secondary" href="#run-history">
                    View operator requests
                  </a>
                ) : (
                  <div className="permission-notice">
                    <strong>Run creation unavailable</strong>
                    <p>
                      This session cannot create replay requests in its current
                      mode.
                    </p>
                  </div>
                )}
              </div>

              <aside className="panel access-panel" id="access-panel">
                <div className="panel-kicker">YOUR ACCESS</div>
                <h2>What you can do</h2>
                <dl className="capability-list">
                  <div>
                    <dt>Processing mode</dt>
                    <dd>
                      <span className={`mode-chip mode-${session.mode}`}>
                        <span className="mode-dot" />
                        {session.mode}
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt>Role</dt>
                    <dd>{session.is_demo ? "Replay demo" : session.role}</dd>
                  </div>
                  <div>
                    <dt>
                      {session.mode === "live"
                        ? "Create customer plan"
                        : "Create sample plan"}
                    </dt>
                    <dd>
                      {session.can_create_runs ? "Allowed" : "Not allowed"}
                    </dd>
                  </div>
                  <div>
                    <dt>Approve plans</dt>
                    <dd>{session.can_approve ? "Allowed" : "Not allowed"}</dd>
                  </div>
                  <div>
                    <dt>Model inference</dt>
                    <dd>
                      {session.role === "approver"
                        ? "Operators prepare plans"
                        : session.can_use_live
                          ? "Enabled for this session"
                          : session.mode === "replay"
                            ? "Off — replay uses saved plans"
                            : "Switched off by the server"}
                    </dd>
                  </div>
                </dl>
                <p className="access-footnote">
                  Access is set by your signed-in session. This page cannot add
                  access.
                </p>
              </aside>
            </section>

            <section className="panel history-panel">
              <div className="section-heading history-heading">
                <div>
                  <div className="panel-kicker">WORKSPACE ACTIVITY</div>
                  <h2 id="run-history" tabIndex={-1}>
                    {session.can_approve
                      ? "Operator requests"
                      : "Recent activity"}
                  </h2>
                </div>
                <span className="history-count">
                  {runs.length} {runs.length === 1 ? "run" : "runs"}
                </span>
              </div>
              {runs.length === 0 ? (
                <div className="empty-state">
                  <span className="empty-icon" aria-hidden="true">
                    ↗
                  </span>
                  <strong>No runs yet</strong>
                  <span>
                    {session.can_approve
                      ? "Requests appear here when an employee submits a plan from an operator account."
                      : session.can_create_runs
                        ? session.mode === "live"
                          ? "Enter fictional customer details above to begin."
                          : "Choose an example customer above to begin."
                        : "This session has no requests to display."}
                  </span>
                </div>
              ) : (
                <div className="run-list">
                  {runs.map((run) => (
                    <RunRow
                      key={run.run_id}
                      run={run}
                      onReview={() => void reviewPlan(run.run_id)}
                      onReport={() => void loadReport(run.run_id)}
                      onCorrect={
                        session.can_create_runs && run.status === "NEEDS_INPUT"
                          ? session.mode === "live"
                            ? () => void loadReport(run.run_id)
                            : () => {
                                setCorrectionTarget({
                                  sessionId: session.session_id,
                                  runId: run.run_id,
                                });
                                setConsentConfirmed(false);
                                setActivePlan(null);
                                setActiveReport(null);
                                window.history.replaceState(null, "", "/");
                                document
                                  .getElementById(
                                    session.mode === "live"
                                      ? "company-name"
                                      : "fixture",
                                  )
                                  ?.focus();
                              }
                          : undefined
                      }
                      isReviewing={activePlan?.run_id === run.run_id}
                    />
                  ))}
                </div>
              )}
              {activePlan && session && (
                <>
                  {!readOnlyPlan &&
                    activePlan.mode === "live" &&
                    !activePlan.normalized_request.change &&
                    session.role === "operator" && (
                      <button
                        className="button button-secondary"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          setIntake({
                            ...activePlan.normalized_request,
                            request_text: "",
                            consent_confirmed: false,
                            synthetic_confirmed: false,
                          });
                          setCorrectionTarget({
                            sessionId: session.session_id,
                            runId: activePlan.run_id,
                          });
                          setActivePlan(null);
                          document
                            .getElementById("request-panel")
                            ?.scrollIntoView();
                        }}
                      >
                        Edit customer details and make a new plan
                      </button>
                    )}
                  <PlanReview
                    readOnly={readOnlyPlan}
                    plan={activePlan}
                    session={session}
                    busy={busy}
                    approvalCommitted={approvalCommitted}
                    correctionFixtureId={correctionFixtureId}
                    correctionConsent={correctionConsent}
                    onCorrectionFixtureChange={(value) => {
                      setCorrectionFixtureId(value);
                      setCorrectionConsent(false);
                    }}
                    onCorrectionConsentChange={setCorrectionConsent}
                    onReplan={() => void replanSelectedRun()}
                    onDecision={(decision, reason) =>
                      void decidePlan(decision, reason)
                    }
                    onClose={() => {
                      setActivePlan(null);
                      setApprovalCommitted(false);
                    }}
                  />
                </>
              )}
              {activeReport && session && (
                <section className="report-panel" aria-live="polite">
                  <div className="section-heading">
                    <div>
                      <div className="panel-kicker">SAVED RUN SUMMARY</div>
                      <h3 id="report-title" tabIndex={-1}>
                        What happened
                      </h3>
                    </div>
                    <button
                      className="text-button"
                      type="button"
                      onClick={() => {
                        setActiveReport(null);
                        setAuditEvents([]);
                        setActivePlan(null);
                        setApprovalCommitted(false);
                        window.history.replaceState(null, "", "/");
                      }}
                    >
                      Close
                    </button>
                  </div>
                  <p>
                    <strong>{runStatusLabel(activeReport.status)}</strong> ·{" "}
                    {activeReport.mode} ·{" "}
                    {activeReport.verification_passed
                      ? "Verification passed"
                      : activeReport.status === "FAILED"
                        ? "Request stopped; inspect step evidence"
                        : "Verification pending"}
                  </p>
                  <dl
                    className="effect-counts"
                    aria-label="Recorded business effects"
                  >
                    <div>
                      <dt>Customers created</dt>
                      <dd>{activeReport.effects.customers_created}</dd>
                    </div>
                    <div>
                      <dt>CRM records added</dt>
                      <dd>{activeReport.effects.crm_records_written}</dd>
                    </div>
                    <div>
                      <dt>Email drafts saved</dt>
                      <dd>{activeReport.effects.email_drafts_created}</dd>
                    </div>
                    <div>
                      <dt>Emails sent</dt>
                      <dd>{activeReport.effects.emails_sent}</dd>
                    </div>
                  </dl>
                  <p>
                    {activeReport.receipt_count} receipts ·{" "}
                    {activeReport.attempt_count} attempts
                    {activeReport.failure_code
                      ? ` · ${activeReport.failure_code}`
                      : ""}
                  </p>
                  <p>
                    <strong>Draft only — delivery disabled.</strong> Zero emails
                    sent is the expected result, including after successful
                    onboarding.
                  </p>
                  {activeReport.failure_code && (
                    <p role="status">
                      {planningFailure(activeReport.failure_code)}
                    </p>
                  )}
                  {activeReport.mode === "live" &&
                    (activeReport.status === "NEEDS_INPUT" ||
                      (activeReport.status === "FAILED" &&
                        activeReport.receipt_count === 0)) && (
                      <ClarificationForm
                        key={`${activeReport.run_id}-${activeReport.status}`}
                        runId={activeReport.run_id}
                        session={session}
                        onCorrected={async () => {
                          await loadReport(activeReport.run_id);
                          const history = await api.listRuns();
                          setRuns(history.items);
                        }}
                      />
                    )}
                  {activeReport.status === "WAITING_APPROVAL" && (
                    <button
                      type="button"
                      className="button button-primary"
                      disabled={busy}
                      onClick={() => void reviewPlan(activeReport.run_id)}
                    >
                      Review exact plan
                    </button>
                  )}
                  {activeReport.status === "REJECTED" &&
                    activeReport.plan_version !== null && (
                      <button
                        className="button button-secondary"
                        onClick={() =>
                          void reviewPlan(activeReport.run_id, true)
                        }
                      >
                        View rejected proposal
                      </button>
                    )}
                  {activeReport.plan_version !== null &&
                    activeReport.verification_passed && (
                      <button
                        type="button"
                        className="button button-secondary"
                        disabled={busy}
                        onClick={() =>
                          void reviewPlan(activeReport.run_id, true)
                        }
                      >
                        View approved plan and email draft
                      </button>
                    )}
                  <ol className="step-timeline">
                    {activeReport.steps.map((step) => (
                      <li key={step.step_id}>
                        <span className={statusClass(step.state)}>
                          {stepStatusLabel(step.state)}
                        </span>{" "}
                        <strong>{stepToolLabel(step.tool)}</strong>
                        <span>
                          {step.attempts.length} tries
                          {step.receipt
                            ? ` · receipt ${step.receipt.receipt_id.slice(0, 8)} · ${step.receipt.verified ? "verified" : "unverified"}`
                            : " · no receipt"}
                        </span>
                        {step.attempts.map((attempt, index) => (
                          <small
                            key={`${step.step_id}-${attempt.cycle}-${attempt.attempt_number}-${index}`}
                          >
                            Cycle {attempt.cycle}, attempt{" "}
                            {attempt.attempt_number}: {attempt.outcome}
                            {attempt.error_code
                              ? ` (${attempt.error_code})`
                              : ""}
                          </small>
                        ))}
                      </li>
                    ))}
                  </ol>
                  {session.can_approve && activeReport.resume_eligible && (
                    <button
                      className="button button-secondary"
                      type="button"
                      disabled={busy}
                      onClick={() => void recoverRun(activeReport)}
                    >
                      {busy ? "Recovering…" : "Resume approved run"}
                    </button>
                  )}
                  <h4>Audit history</h4>
                  <ol className="audit-list">
                    {auditEvents.map((event) => (
                      <li key={event.id}>
                        <strong>{event.event_type.replaceAll("_", " ")}</strong>
                        <span>{formatDate(event.created_at)}</span>
                        <details>
                          <summary>Event details</summary>
                          <pre>{JSON.stringify(event.metadata, null, 2)}</pre>
                        </details>
                      </li>
                    ))}
                  </ol>
                  {auditEvents.length === 0 && <p>No audit events recorded.</p>}
                </section>
              )}
              <button
                className="refresh-button"
                type="button"
                onClick={() => void refreshDashboard()}
                disabled={busy}
              >
                Refresh activity
              </button>
            </section>
          </>
        )}

        <footer className="page-footer">
          <span>
            BUSINESSFLOW AI <span className="footer-separator">/</span>{" "}
            SYNTHETIC SANDBOX
          </span>
          <span>Replay uses saved examples. Live AI is separate.</span>
        </footer>
      </main>
    </div>
  );
}

function RunRow({
  run,
  onReview,
  onReport,
  onCorrect,
  isReviewing,
}: {
  run: RunSummary;
  onReview: () => void;
  onReport: () => void;
  onCorrect?: () => void;
  isReviewing: boolean;
}) {
  return (
    <article className="run-row">
      <div className="run-glyph" aria-hidden="true">
        ↗
      </div>
      <div className="run-main">
        <strong>Customer onboarding request</strong>
        <span>
          {formatDate(run.created_at)} <span className="run-dot">·</span>{" "}
          {run.run_id}
        </span>
      </div>
      <div className="run-badges">
        <span className={statusClass(run.status)}>
          {runStatusLabel(run.status)}
        </span>
        <span className={`mode-chip mode-${run.mode}`}>
          <span className="mode-dot" />
          {run.mode}
        </span>
        {run.failure_code && (
          <span className="failure-code">{run.failure_code}</span>
        )}
      </div>
      <div className="run-actions">
        {run.status === "WAITING_APPROVAL" && (
          <button
            className="run-review-button"
            type="button"
            onClick={onReview}
            aria-pressed={isReviewing}
            aria-label={`Review plan for request ${run.run_id.slice(0, 8)}`}
          >
            {isReviewing ? "Plan open" : "Review plan"}
          </button>
        )}
        {onCorrect && (
          <button
            className="run-review-button"
            type="button"
            onClick={onCorrect}
          >
            Correct request
          </button>
        )}
        <button
          className="run-review-button"
          type="button"
          onClick={onReport}
          aria-label={`View report for request ${run.run_id.slice(0, 8)}`}
        >
          View report
        </button>
      </div>
    </article>
  );
}
