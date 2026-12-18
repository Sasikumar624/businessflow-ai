"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { PlanReview } from "../components/plan-review";
import { api, ApiError } from "../lib/api";
import type {
  AuditEvent,
  PlanPreview,
  RunReport,
  RunSummary,
  SessionInfo,
} from "../lib/types";

type FixtureId = "acme_onboarding" | "northstar_onboarding";

const fixtureOptions: {
  id: FixtureId;
  company: string;
  contact: string;
  email: string;
}[] = [
  {
    id: "acme_onboarding",
    company: "Acme Ltd",
    contact: "Priya Sharma",
    email: "priya@acme.test",
  },
  {
    id: "northstar_onboarding",
    company: "Northstar Labs",
    contact: "Jordan Lee",
    email: "jordan@northstar.test",
  },
];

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
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [csrfToken, setCsrfToken] = useState("");
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [activePlan, setActivePlan] = useState<PlanPreview | null>(null);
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
  const [notice, setNotice] = useState("");
  const [fixtureId, setFixtureId] = useState<FixtureId>("acme_onboarding");
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [correctionTarget, setCorrectionTarget] = useState<{
    sessionId: string;
    runId: string;
  } | null>(null);
  const correctingRun =
    correctionTarget?.sessionId === session?.session_id
      ? correctionTarget?.runId
      : undefined;
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const refreshDashboard = useCallback(async () => {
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
      if (
        requestedRun &&
        history.items.some((run) => run.run_id === requestedRun)
      ) {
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
        window.history.replaceState(null, "", "/");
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
      await api.resumeRun(
        report.run_id,
        report.plan_version,
        report.plan_hash,
        csrfToken,
      );
      await Promise.all([
        loadReport(report.run_id),
        api.listRuns().then((history) => setRuns(history.items)),
      ]);
      setNotice(
        "Recovery request completed. The report reflects persisted execution evidence.",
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

  async function authenticate(
    useDemo: boolean,
    event?: FormEvent<HTMLFormElement>,
  ) {
    event?.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = useDemo
        ? await api.createDemoSession()
        : await api.login(username, password);
      setActivePlan(null);
      setApprovalCommitted(false);
      setActiveReport(null);
      setAuditEvents([]);
      window.history.replaceState(null, "", "/");
      setCsrfToken(created.csrf_token);
      setConsentConfirmed(false);
      setCorrectionConsent(false);
      setPassword("");
      const current = await api.currentSession();
      setSession(current);
      setCsrfToken(current.csrf_token);
      const history = await api.listRuns();
      setRuns(history.items);
      setNotice(
        useDemo ? "Replay demo session started." : "You are signed in.",
      );
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setError("");
    try {
      await api.logout(csrfToken);
      setSession(null);
      setCsrfToken("");
      setRuns([]);
      setActiveReport(null);
      setAuditEvents([]);
      setActivePlan(null);
      setApprovalCommitted(false);
      window.history.replaceState(null, "", "/");
      setNotice("You have signed out.");
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function createRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session?.can_create_runs || !consentConfirmed) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = correctingRun
        ? await api.replanFixture(correctingRun, fixtureId, csrfToken)
        : await api.createReplayRun(fixtureId, csrfToken);
      setNotice(
        created.status === "WAITING_APPROVAL"
          ? `Plan version ${created.plan_version} is ready for review. Stay signed in while a separate approver reviews this request.`
          : `Request saved. ${runStatusLabel(created.status)}. Check recent activity for the next step.`,
      );
      if (session.is_demo && created.status === "WAITING_APPROVAL") {
        setNotice("Sample plan is ready. Open Review plan in recent activity.");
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

  async function reviewPlan(runId: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const plan = await api.previewPlan(runId);
      setActivePlan(plan);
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

  async function replanSelectedRun() {
    if (!activePlan || !correctionConsent) return;
    setBusy(true);
    setError("");
    setNotice("");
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
        setNotice(
          `Request updated. ${runStatusLabel(result.status)}. Check recent activity for the next step.`,
        );
        return;
      }
      const updatedPlan = await api.previewPlan(activePlan.run_id);
      setActivePlan(updatedPlan);
      setApprovalCommitted(false);
      setCorrectionConsent(false);
      setRuns((await api.listRuns()).items);
      setNotice(
        `Plan updated to version ${updatedPlan.plan_version}. The previous plan digest is no longer current.`,
      );
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function decidePlan(decision: "approve" | "reject" | "resume") {
    if (!activePlan) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (decision === "reject") {
        await api.decideRun(
          activePlan.run_id,
          decision,
          activePlan.plan_version,
          activePlan.plan_hash,
          csrfToken,
        );
        setNotice("Plan rejected. No business records were written.");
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
        setNotice(
          execution.status === "COMPLETED"
            ? `Approval verified. Run completed with ${execution.receipt_count} execution receipts.`
            : execution.status === "FAILED"
              ? `Approval recorded, but execution failed (${execution.failure_code ?? "unknown error"}).`
              : `Approval recorded. Run status: ${execution.status}.`,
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
      <aside className="workspace-rail">
        <Link className="brand" href="/" aria-label="BusinessFlow AI home">
          <span className="ribbon-mark" aria-hidden="true" />
          <span>
            BusinessFlow <strong>AI</strong>
          </span>
        </Link>
        <nav aria-label="Workspace navigation">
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
                  <span aria-hidden="true">&#8627;</span>Employee sign in
                </a>
                <a href="#replay-demo">
                  <span aria-hidden="true">&#9655;</span>Replay demo
                </a>
              </>
            )
          )}
        </nav>
      </aside>
      <main className="app-shell">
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
                className="text-button"
                type="button"
                onClick={() => void signOut()}
                disabled={busy}
              >
                Sign out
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
                : "Sign in to your employee workspace or explore a synthetic onboarding request."}
            </p>
          </div>
          <div className="flow-art" aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
        </section>

        {error && (
          <div className="message message-error" role="alert">
            {error}
          </div>
        )}
        {notice && (
          <div className="message message-success" role="status">
            {notice}
          </div>
        )}

        {loading ? (
          <section className="loading-card" aria-live="polite">
            Checking your session…
          </section>
        ) : !session ? (
          <section className="login-grid">
            <div className="panel login-panel" id="employee-login">
              <div className="panel-kicker">PRIVATE WORKSPACE</div>
              <h2>Employee sign in</h2>
              <p>
                Use the account your administrator provided. Operators prepare
                requests. Approvers review operator plans and record a decision.
              </p>
              <form
                className="stack-form"
                onSubmit={(event) => void authenticate(false, event)}
              >
                <label htmlFor="username">Username</label>
                <input
                  id="username"
                  name="username"
                  autoComplete="username"
                  required
                  minLength={3}
                  maxLength={64}
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                />
                <label htmlFor="password">Password</label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  maxLength={128}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
                <button
                  className="button button-primary button-wide"
                  type="submit"
                  disabled={busy}
                >
                  {busy ? "Signing in…" : "Sign in securely"}
                </button>
              </form>
            </div>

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
                onClick={() => void authenticate(true)}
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
                          : "Create a sample plan"}
                    </h2>
                  </div>
                </div>
                <p className="panel-description">
                  {session.can_approve
                    ? "Open a request marked Waiting for approval to inspect its proposed actions and version."
                    : session.mode === "replay"
                      ? "Choose a fictional customer to prepare a plan from a saved example."
                      : "Sample requests are available in replay sessions."}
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
                    <dt>Create sample plan</dt>
                    <dd>
                      {session.can_create_runs ? "Allowed" : "Not allowed"}
                    </dd>
                  </div>
                  <div>
                    <dt>Approve plans</dt>
                    <dd>{session.can_approve ? "Allowed" : "Not allowed"}</dd>
                  </div>
                  <div>
                    <dt>Live AI calls</dt>
                    <dd>
                      {session.can_use_live
                        ? "Enabled for this session"
                        : "Unavailable"}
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
                        ? "Choose an example customer above to begin."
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
                          ? () => {
                              setCorrectionTarget({
                                sessionId: session.session_id,
                                runId: run.run_id,
                              });
                              setConsentConfirmed(false);
                              setActivePlan(null);
                              setActiveReport(null);
                              window.history.replaceState(null, "", "/");
                              document.getElementById("fixture")?.focus();
                            }
                          : undefined
                      }
                      isReviewing={activePlan?.run_id === run.run_id}
                    />
                  ))}
                </div>
              )}
              {activePlan && session && (
                <PlanReview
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
                  onDecision={(decision) => void decidePlan(decision)}
                  onClose={() => {
                    setActivePlan(null);
                    setApprovalCommitted(false);
                  }}
                />
              )}
              {activeReport && session && (
                <section className="report-panel" aria-live="polite">
                  <div className="section-heading">
                    <div>
                      <div className="panel-kicker">SAVED RUN SUMMARY</div>
                      <h3>What happened</h3>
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
                        ? "Verification failed"
                        : "Verification pending"}
                  </p>
                  <p>
                    {activeReport.effects.customers_created} customers created ·{" "}
                    {activeReport.effects.crm_records_written} CRM records added
                    · {activeReport.effects.email_drafts_created} email drafts
                    saved · {activeReport.effects.emails_sent} emails sent
                  </p>
                  <p>
                    {activeReport.receipt_count} receipts ·{" "}
                    {activeReport.attempt_count} attempts
                    {activeReport.failure_code
                      ? ` · ${activeReport.failure_code}`
                      : ""}
                  </p>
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
                        <small>{JSON.stringify(event.metadata)}</small>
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
      {run.status === "WAITING_APPROVAL" && (
        <button
          className="run-review-button"
          type="button"
          onClick={onReview}
          aria-pressed={isReviewing}
        >
          {isReviewing ? "Plan open" : "Review plan"}
        </button>
      )}
      {onCorrect && (
        <button className="run-review-button" type="button" onClick={onCorrect}>
          Correct request
        </button>
      )}
      <button className="run-review-button" type="button" onClick={onReport}>
        View report
      </button>
    </article>
  );
}
