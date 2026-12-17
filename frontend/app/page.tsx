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
      const created = await api.createReplayRun(fixtureId, csrfToken);
      setNotice(`Replay run created: ${created.run_id}`);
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
      await api.replanFixture(
        activePlan.run_id,
        correctionFixtureId,
        csrfToken,
      );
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
    <main className="app-shell">
      <header className="topbar">
        <Link className="brand" href="/" aria-label="BusinessFlow AI home">
          <span className="brand-mark" aria-hidden="true">
            B
          </span>
          <span>
            BusinessFlow <strong>AI</strong>
          </span>
        </Link>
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
          <p className="eyebrow">CUSTOMER ONBOARDING WORKSPACE</p>
          <h1>
            Every onboarding step, <span>in clear view.</span>
          </h1>
          <p className="intro-copy">
            Create a synthetic request, inspect its progress, and keep a person
            in control of every business action.
          </p>
        </div>
        <div className="safety-note">
          <span className="safety-icon" aria-hidden="true">
            ✓
          </span>
          <span>
            <strong>Human controlled</strong>
            <br />
            Nothing is written before approval.
          </span>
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
          Checking your secure session…
        </section>
      ) : !session ? (
        <section className="login-grid">
          <div className="panel demo-panel">
            <div className="panel-kicker">START HERE</div>
            <h2>Explore a replay</h2>
            <p>
              Use a private, isolated session with packaged synthetic examples.
              Replay is deterministic and does not call an LLM.
            </p>
            <ul className="feature-list">
              <li>Two synthetic onboarding fixtures</li>
              <li>Session-scoped run history</li>
              <li>No account or model key required</li>
            </ul>
            <button
              className="button button-primary button-wide"
              type="button"
              disabled={busy}
              onClick={() => void authenticate(true)}
            >
              {busy ? "Starting session…" : "Start replay demo"}
              <span aria-hidden="true">→</span>
            </button>
          </div>

          <div className="panel login-panel">
            <div className="panel-kicker">PRIVATE WORKSPACE</div>
            <h2>Operator sign in</h2>
            <p>
              Use an account provisioned by the local project administrator.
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
                className="button button-secondary button-wide"
                type="submit"
                disabled={busy}
              >
                {busy ? "Signing in…" : "Sign in securely"}
              </button>
            </form>
          </div>
        </section>
      ) : (
        <>
          <section className="workspace-grid">
            <div className="panel request-panel">
              <div className="section-heading">
                <div>
                  <div className="panel-kicker">NEW REQUEST</div>
                  <h2>Start with a synthetic example</h2>
                </div>
                <span className="step-count">
                  01 <span>/ 03</span>
                </span>
              </div>
              <p className="panel-description">
                Choose a known fixture. The planner will use its recorded,
                validated output in replay mode.
              </p>

              {session.can_create_runs && session.mode === "replay" ? (
                <form
                  className="stack-form request-form"
                  onSubmit={(event) => void createRun(event)}
                >
                  <label htmlFor="fixture">Sample request</label>
                  <select
                    id="fixture"
                    value={fixtureId}
                    onChange={(event) =>
                      setFixtureId(event.target.value as FixtureId)
                    }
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
                      I confirm this synthetic contact has consented to
                      onboarding and processing.
                    </span>
                  </label>
                  <button
                    className="button button-primary button-wide"
                    type="submit"
                    disabled={busy || !consentConfirmed}
                  >
                    {busy ? "Creating run…" : "Create replay run"}
                    <span aria-hidden="true">→</span>
                  </button>
                  <p className="form-footnote">
                    This records a replay plan only. No customer, CRM, or email
                    draft records are created here.
                  </p>
                </form>
              ) : (
                <div className="permission-notice">
                  <strong>
                    {session.can_approve
                      ? "Approver session"
                      : "Run creation unavailable"}
                  </strong>
                  <p>
                    {session.can_approve
                      ? "This role can review operator runs. Use an operator session to create a request."
                      : "This session cannot create replay requests in its current mode."}
                  </p>
                </div>
              )}
            </div>

            <aside className="panel access-panel">
              <div className="panel-kicker">SESSION ACCESS</div>
              <h2>What this session can do</h2>
              <dl className="capability-list">
                <div>
                  <dt>Mode</dt>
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
                  <dt>Create replay request</dt>
                  <dd>{session.can_create_runs ? "Allowed" : "Not allowed"}</dd>
                </div>
                <div>
                  <dt>Approve plans</dt>
                  <dd>{session.can_approve ? "Allowed" : "Not allowed"}</dd>
                </div>
                <div>
                  <dt>Live inference</dt>
                  <dd>
                    {session.can_use_live
                      ? "Enabled for this session"
                      : "Unavailable"}
                  </dd>
                </div>
              </dl>
              <p className="access-footnote">
                Permissions come from the API session. This page cannot grant
                access.
              </p>
            </aside>
          </section>

          <section className="panel history-panel">
            <div className="section-heading history-heading">
              <div>
                <div className="panel-kicker">WORKSPACE ACTIVITY</div>
                <h2>Your recent runs</h2>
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
                <span>Choose a synthetic fixture above to begin.</span>
              </div>
            ) : (
              <div className="run-list">
                {runs.map((run) => (
                  <RunRow
                    key={run.run_id}
                    run={run}
                    onReview={() => void reviewPlan(run.run_id)}
                    onReport={() => void loadReport(run.run_id)}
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
                onCorrectionFixtureChange={setCorrectionFixtureId}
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
                    <div className="panel-kicker">PERSISTED RUN REPORT</div>
                    <h3>Execution evidence</h3>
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
                  <strong>{activeReport.status.replaceAll("_", " ")}</strong> ·{" "}
                  {activeReport.mode} ·{" "}
                  {activeReport.verification_passed
                    ? "Verification passed"
                    : activeReport.status === "FAILED"
                      ? "Verification failed"
                      : "Verification pending"}
                </p>
                <p>
                  {activeReport.effects.customers_created} customers ·{" "}
                  {activeReport.effects.crm_records_written} CRM records ·{" "}
                  {activeReport.effects.email_drafts_created} email drafts ·{" "}
                  {activeReport.effects.emails_sent} emails sent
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
                        {step.state.replaceAll("_", " ")}
                      </span>{" "}
                      <strong>{step.tool.replaceAll("_", " ")}</strong>
                      <span>
                        {step.attempts.length} attempts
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
                          {attempt.error_code ? ` (${attempt.error_code})` : ""}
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
          BUSINESSFLOW AI <span className="footer-separator">/</span> SYNTHETIC
          SANDBOX
        </span>
        <span>Replay is visibly separate from live inference.</span>
      </footer>
    </main>
  );
}

function RunRow({
  run,
  onReview,
  onReport,
  isReviewing,
}: {
  run: RunSummary;
  onReview: () => void;
  onReport: () => void;
  isReviewing: boolean;
}) {
  return (
    <article className="run-row">
      <div className="run-glyph" aria-hidden="true">
        ↗
      </div>
      <div className="run-main">
        <strong>Onboarding request</strong>
        <span>
          {formatDate(run.created_at)} <span className="run-dot">·</span>{" "}
          {run.run_id}
        </span>
      </div>
      <span className={statusClass(run.status)}>
        {run.status.replaceAll("_", " ")}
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
      <button className="run-review-button" type="button" onClick={onReport}>
        View report
      </button>
    </article>
  );
}
