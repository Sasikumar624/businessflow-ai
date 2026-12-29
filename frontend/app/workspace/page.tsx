"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, ApiError } from "../../lib/api";
import { StatusMessage } from "../../components/status-message";
import type { SessionInfo } from "../../lib/types";
import { CreateCustomer, DeleteProposal } from "../../components/customer-crud";
import {
  ProfileEditor,
  RequestBuilder,
  TaskEditor,
} from "../../components/workspace-forms";
import {
  ImportsPanel,
  TemplatesPanel,
  VersionComparison,
} from "../../components/workspace-panels";
import {
  array,
  number,
  parseCustomer,
  parsePage,
  parseRun,
  parseTask,
  parseTemplate,
  record,
  string,
  workspaceGet,
} from "../../lib/workspace";
import type {
  Customer,
  Draft,
  Page,
  Task,
  Template,
  WorkspaceRun,
} from "../../lib/workspace";
import "./workspace.css";

type View =
  "overview" | "customers" | "requests" | "approvals" | "imports" | "templates";
const views: View[] = [
  "overview",
  "customers",
  "requests",
  "approvals",
  "imports",
  "templates",
];
const label = (value: string) => value.toLowerCase().replaceAll("_", " ");
const dateLabel = (value: string) => new Date(value).toLocaleString();
const emptyPage = <T,>(): Page<T> => ({
  items: [],
  total: 0,
  limit: 25,
  offset: 0,
});

export default function WorkspacePage() {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [view, setView] = useState<View>("overview");
  const [customerId, setCustomerId] = useState<string | null>(null);
  const [customers, setCustomers] = useState<Page<Customer>>(emptyPage);
  const [runs, setRuns] = useState<Page<WorkspaceRun>>(emptyPage);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [error, setError] = useState("");
  const [requiresSignIn, setRequiresSignIn] = useState(false);
  const [notice, setNotice] = useState("");
  const [pendingRun, setPendingRun] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("newest");
  const [progress, setProgress] = useState("all");
  const [archived, setArchived] = useState(false);
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("all");
  const [mode, setMode] = useState("all");
  const [followUpRunId, setFollowUpRunId] = useState<string | null>(null);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [tab, setTab] = useState("profile");
  const requestSequence = useRef(0);
  const unsentChanges = useRef(false);
  const displayedUrl = useRef<string | null>(null);
  const [editorGeneration, setEditorGeneration] = useState(0);
  const confirmDiscard = useCallback(() => {
    if (
      unsentChanges.current &&
      !window.confirm("Discard unsent workspace edits and continue?")
    )
      return false;
    unsentChanges.current = false;
    return true;
  }, []);
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (unsentChanges.current) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => {
      displayedUrl.current = window.location.pathname + window.location.search;
      const query = new URLSearchParams(window.location.search);
      const selected = query.get("view");
      if (views.some((v) => v === selected)) setView(selected as View);
      setCustomerId(query.get("id"));
      setStatus(query.get("status") ?? "");
      setKind(query.get("kind") ?? "all");
      setMode(query.get("mode") ?? "all");
      setFollowUpRunId(query.get("followup"));
      setStart(query.get("start") ?? "");
      setEnd(query.get("end") ?? "");
    });
  }, []);

  const navigate = useCallback(
    (next: View, id: string | null = null, filter = "", category = "all") => {
      if (!confirmDiscard()) return;
      setView(next);
      setCustomerId(id);
      setOffset(0);
      setStatus(filter);
      setKind(category);
      setFollowUpRunId(null);
      setError("");
      setNotice("");
      setPendingRun(null);
      setTab("profile");
      const query = new URLSearchParams({ view: next });
      if (id) query.set("id", id);
      if (filter) query.set("status", filter);
      if (category !== "all") query.set("kind", category);
      if (mode !== "all") query.set("mode", mode);
      if (start) query.set("start", start);
      if (end) query.set("end", end);
      window.history.pushState(null, "", `/workspace?${query}`);
      displayedUrl.current = `/workspace?${query}`;
      document.getElementById("workspace-heading")?.focus();
    },
    [start, end, mode, confirmDiscard],
  );

  useEffect(() => {
    const handleBack = () => {
      if (!confirmDiscard()) {
        if (displayedUrl.current)
          window.history.pushState(null, "", displayedUrl.current);
        return;
      }
      displayedUrl.current = window.location.pathname + window.location.search;
      const p = new URLSearchParams(window.location.search);
      const selected = p.get("view");
      setView(views.find((v) => v === selected) ?? "overview");
      setCustomerId(p.get("id"));
      setStatus(p.get("status") ?? "");
      setKind(p.get("kind") ?? "all");
      setMode(p.get("mode") ?? "all");
      setFollowUpRunId(p.get("followup"));
      setStart(p.get("start") ?? "");
      setEnd(p.get("end") ?? "");
      setOffset(0);
    };
    window.addEventListener("popstate", handleBack);
    return () => window.removeEventListener("popstate", handleBack);
  }, [confirmDiscard]);

  useEffect(() => {
    const sequence = ++requestSequence.current;
    async function load() {
      setLoading(true);
      setError("");
      setRequiresSignIn(false);
      try {
        const current = await api.currentSession();
        if (sequence !== requestSequence.current) return;
        setSession(current);
        if (view === "approvals" && !current.can_approve)
          throw new Error("Approvals require a private approver account.");
        const query = new URLSearchParams({
          limit: "25",
          offset: String(offset),
        });
        if (status) query.set("status", status);
        query.set("kind", kind);
        if (mode !== "all") query.set("mode", mode);
        if (start) query.set("start", start);
        if (end) query.set("end", end);
        if (view === "overview") {
          const summary = await workspaceGet(`/overview?${query}`, (value) => {
            const r = record(value),
              raw = record(r.counts);
            return {
              counts: Object.fromEntries(
                Object.entries(raw).map(([k, v]) => [k, number(v)]),
              ),
              recent: array(r.recent, parseRun),
            };
          });
          if (sequence !== requestSequence.current) return;
          setCounts(summary.counts);
          setRuns({
            items: summary.recent,
            total: summary.recent.length,
            limit: 5,
            offset: 0,
          });
        } else if (view === "customers" && customerId) {
          const [detail, taskList, draftList] = await Promise.all([
            workspaceGet(`/customers/${customerId}`, parseCustomer),
            workspaceGet(`/customers/${customerId}/tasks`, (v) =>
              array(v, parseTask),
            ),
            workspaceGet(`/customers/${customerId}/drafts`, (v) =>
              array(v, (raw) => {
                const d = record(raw);
                return {
                  id: string(d.id),
                  recipient: string(d.recipient),
                  subject: string(d.subject),
                  body: string(d.body),
                  status: string(d.status),
                  run_id: string(d.run_id),
                };
              }),
            ),
          ]);
          query.set("customer_id", customerId);
          const related = await workspaceGet(`/requests?${query}`, (v) =>
            parsePage(v, parseRun),
          );
          if (sequence !== requestSequence.current) return;
          setCustomer(detail);
          setTasks(taskList);
          setDrafts(draftList);
          setRuns(related);
        } else if (view === "customers") {
          query.set("q", search);
          query.set("sort", sort);
          query.set("progress", progress);
          query.set("archived", String(archived));
          const page = await workspaceGet(`/customers?${query}`, (v) =>
            parsePage(v, parseCustomer),
          );
          if (sequence !== requestSequence.current) return;
          setCustomers(page);
          setCustomer(null);
        } else if (view === "requests" || view === "approvals") {
          if (view === "approvals" && !status)
            query.set("status", "WAITING_APPROVAL");
          const page = await workspaceGet(`/requests?${query}`, (v) =>
            parsePage(v, parseRun),
          );
          if (sequence !== requestSequence.current) return;
          setRuns(page);
        }
        if (["requests", "templates", "imports"].includes(view)) {
          const list = await workspaceGet("/templates", (v) =>
            array(v, parseTemplate),
          );
          if (sequence !== requestSequence.current) return;
          setTemplates(list);
        }
      } catch (reason) {
        if (sequence === requestSequence.current) {
          if (reason instanceof ApiError && reason.status === 401) {
            setSession(null);
            setRequiresSignIn(true);
            setError("Your session has ended or you are signed out.");
            return;
          }
          setError(
            reason instanceof Error
              ? reason.message
              : "Could not load workspace.",
          );
        }
      } finally {
        if (sequence === requestSequence.current) setLoading(false);
      }
    }
    void load();
    return () => {
      requestSequence.current += 1;
    };
  }, [
    view,
    customerId,
    offset,
    search,
    sort,
    progress,
    archived,
    status,
    kind,
    mode,
    start,
    end,
    revision,
  ]);

  useEffect(() => {
    if (error) document.getElementById("workspace-message")?.focus();
  }, [error]);
  const created = (runId: string) => {
    setPendingRun(runId);
    setNotice(
      "Change proposed. Saved customer values remain unchanged until independent exact-plan approval.",
    );
  };
  const reload = () => setRevision((v) => v + 1);
  const pager = (page: Page<unknown>) => (
    <div className="workspace-pagination">
      <button
        className="button button-secondary"
        disabled={loading || offset === 0}
        onClick={() => setOffset(Math.max(0, offset - 25))}
      >
        Previous
      </button>
      <span>
        {page.total
          ? `${offset + 1}–${Math.min(offset + 25, page.total)} of ${page.total}`
          : "No matching records"}
      </span>
      <button
        className="button button-secondary"
        disabled={loading || offset + 25 >= page.total}
        onClick={() => setOffset(offset + 25)}
      >
        Next
      </button>
    </div>
  );
  const runList = (page: Page<WorkspaceRun>) => (
    <>
      <div className="workspace-run-list">
        {page.items.map((run) => (
          <article key={run.run_id} className="workspace-list-row">
            <div>
              <h3>{run.company_name}</h3>
              <p>
                {run.requester} · {dateLabel(run.created_at)} ·{" "}
                {label(run.kind)}
              </p>
              <small>Request {run.run_id.slice(0, 8)}</small>
            </div>
            <div className="run-badges">
              <span className={`status status-${run.status.toLowerCase()}`}>
                {label(run.status)}
              </span>
              <span className={`mode-chip mode-${run.mode}`}>{run.mode}</span>
              {run.status === "WAITING_APPROVAL" && (
                <span>
                  Waiting{" "}
                  {Math.max(
                    0,
                    Math.floor(
                      (Date.now() - new Date(run.created_at).getTime()) / 60000,
                    ),
                  )}{" "}
                  minutes
                </span>
              )}
            </div>
            <Link
              className="button button-secondary"
              href={`/?run=${run.run_id}`}
            >
              {run.status === "WAITING_APPROVAL"
                ? "Review exact plan"
                : "Open request and report"}
            </Link>
            {run.status === "REJECTED" &&
              run.kind === "onboarding" &&
              session?.role === "operator" && (
                <Link
                  className="button button-secondary"
                  href={`/workspace?view=requests&followup=${run.run_id}`}
                >
                  Create corrected follow-up
                </Link>
              )}
            <VersionComparison runId={run.run_id} onError={setError} />
          </article>
        ))}
      </div>
      {!page.items.length && (
        <p className="empty-state">
          No matching requests. Adjust filters or create a synthetic request.
        </p>
      )}
    </>
  );

  return (
    <div
      className="workspace-shell workspace-app"
      onChangeCapture={(event) => {
        if (
          event.target instanceof HTMLElement &&
          event.target.closest("form.stack-form")
        )
          unsentChanges.current = true;
      }}
      onClickCapture={(event) => {
        const target = event.target;
        const link =
          target instanceof HTMLElement ? target.closest("a[href]") : null;
        if (
          link instanceof HTMLAnchorElement &&
          link.hash &&
          link.pathname === window.location.pathname &&
          link.search === window.location.search
        )
          return;
        if (
          event.target instanceof HTMLElement &&
          event.target.closest("a[href]") &&
          !confirmDiscard()
        ) {
          event.preventDefault();
          event.stopPropagation();
        }
      }}
    >
      <a className="skip-link" href="#workspace-main">
        Skip to workspace content
      </a>
      <aside className="workspace-rail">
        <Link href="/workspace" className="brand">
          BusinessFlow <strong>AI</strong>
        </Link>
        <nav aria-label="Workspace navigation">
          {views
            .filter((v) => v !== "approvals" || session?.can_approve)
            .map((v) => (
              <a
                key={v}
                href={`/workspace?view=${v}`}
                aria-current={view === v ? "page" : undefined}
                onClick={(e) => {
                  e.preventDefault();
                  navigate(v);
                }}
              >
                {label(v)}
              </a>
            ))}
          <Link href="/">Onboarding and sign in</Link>
        </nav>
      </aside>
      <main className="app-shell" id="workspace-main" tabIndex={-1}>
        <header className="topbar">
          <span>Customer operations workspace</span>
          {session && (
            <div className="session-tools">
              <span className={`mode-chip mode-${session.mode}`}>
                {session.mode.toUpperCase()}
              </span>
              <span className="role-chip">{session.role}</span>
            </div>
          )}
        </header>
        <div className="workspace-title">
          <div>
            <p className="panel-kicker">SYNTHETIC SANDBOX · DRAFT ONLY</p>
            <h1 id="workspace-heading" tabIndex={-1}>
              {customerId && view === "customers"
                ? (customer?.company_name ?? "Customer details")
                : label(view)}
            </h1>
          </div>
          <button
            className="button button-secondary"
            disabled={loading}
            onClick={reload}
          >
            Refresh saved data
          </button>
          <button
            className="text-button"
            disabled={loading}
            onClick={() => {
              if (confirmDiscard()) setEditorGeneration((value) => value + 1);
            }}
          >
            Discard unsent edits
          </button>
        </div>
        {error && (
          <StatusMessage
            tone={requiresSignIn ? "info" : "error"}
            id="workspace-message"
          >
            {error}{" "}
            {!session && (
              <Link href={view === "approvals" ? "/?login=approver" : "/"}>
                Sign in to continue
              </Link>
            )}
          </StatusMessage>
        )}
        {notice && !error && (
          <StatusMessage tone={pendingRun ? "info" : "success"}>
            {notice}{" "}
            {pendingRun && (
              <Link href={`/?run=${pendingRun}`}>Open proposed change</Link>
            )}
          </StatusMessage>
        )}
        {loading && (
          <p className="loading-card" role="status">
            Loading saved workspace data…
          </p>
        )}
        {session && (
          <>
            {(view === "overview" ||
              view === "requests" ||
              view === "approvals") && (
              <form
                className="workspace-filters"
                onSubmit={(e) => e.preventDefault()}
              >
                <label>
                  From date
                  <input
                    type="date"
                    value={start}
                    onChange={(e) => {
                      setStart(e.target.value);
                      setOffset(0);
                    }}
                  />
                </label>
                <label>
                  Through date
                  <input
                    type="date"
                    value={end}
                    onChange={(e) => {
                      setEnd(e.target.value);
                      setOffset(0);
                    }}
                  />
                </label>
                {(view === "requests" || view === "approvals") && (
                  <>
                    <label>
                      Request type
                      <select
                        value={kind}
                        onChange={(e) => {
                          setKind(e.target.value);
                          setOffset(0);
                        }}
                      >
                        <option value="all">All request types</option>
                        <option value="onboarding">Customer onboarding</option>
                        <option value="customer_change">
                          Profile and task changes
                        </option>
                      </select>
                    </label>
                    <label>
                      Processing mode
                      <select
                        value={mode}
                        onChange={(e) => {
                          setMode(e.target.value);
                          setOffset(0);
                        }}
                      >
                        <option value="all">All modes</option>
                        <option value="live">Live</option>
                        <option value="replay">Replay</option>
                      </select>
                    </label>
                  </>
                )}
                {view !== "overview" && (
                  <label>
                    Request status
                    <select
                      value={status}
                      onChange={(e) => {
                        setStatus(e.target.value);
                        setOffset(0);
                      }}
                    >
                      <option value="">
                        {view === "approvals"
                          ? "Waiting for approval"
                          : "All statuses"}
                      </option>
                      {[
                        "WAITING_APPROVAL",
                        "NEEDS_INPUT",
                        "COMPLETED",
                        "FAILED",
                        "REJECTED",
                        "EXECUTING",
                      ].map((s) => (
                        <option key={s} value={s}>
                          {label(s)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </form>
            )}
            {view === "overview" && (
              <>
                <p>
                  Counts reflect saved workflow status. Request dates and
                  customer creation dates are filtered in UTC; times below
                  display in your local timezone.
                </p>
                <div className="workspace-metrics">
                  {Object.entries(counts).map(([key, value]) => (
                    <button
                      key={key}
                      onClick={() => {
                        if (key === "customers" || key.includes("tasks")) {
                          setProgress(
                            key === "overdue_tasks"
                              ? "overdue_tasks"
                              : key.includes("tasks")
                                ? "open_tasks"
                                : "all",
                          );
                          navigate("customers");
                        } else
                          navigate(
                            "requests",
                            null,
                            key,
                            key === "COMPLETED" ? "onboarding" : "all",
                          );
                      }}
                    >
                      <strong>{value}</strong>
                      <span>
                        {key === "COMPLETED"
                          ? "Completed onboarding"
                          : label(key)}
                      </span>
                    </button>
                  ))}
                </div>
                <section className="panel">
                  <h2>Recent requests</h2>
                  {runList(runs)}
                </section>
              </>
            )}
            {view === "customers" && !customerId && (
              <section className="panel">
                {session.role === "operator" && (
                  <CreateCustomer
                    key={`create-${editorGeneration}`}
                    session={session}
                    onError={setError}
                  />
                )}
                <form
                  className="workspace-filters"
                  onSubmit={(e) => {
                    e.preventDefault();
                    setSearch(q);
                    setOffset(0);
                  }}
                >
                  <label>
                    Records
                    <select
                      value={String(archived)}
                      onChange={(e) => {
                        setArchived(e.target.value === "true");
                        setOffset(0);
                      }}
                    >
                      <option value="false">Active customers</option>
                      <option value="true">
                        Deleted customers (audit view)
                      </option>
                    </select>
                  </label>
                  <label>
                    Search customers
                    <input
                      value={q}
                      maxLength={120}
                      placeholder="Company, contact or email"
                      onChange={(e) => setQ(e.target.value)}
                    />
                  </label>
                  <label>
                    Progress
                    <select
                      value={progress}
                      onChange={(e) => {
                        setProgress(e.target.value);
                        setOffset(0);
                      }}
                    >
                      <option value="all">All customers</option>
                      <option value="open_tasks">Open tasks</option>
                      <option value="overdue_tasks">Overdue tasks</option>
                      <option value="completed">Workflow completed</option>
                      <option value="partial">
                        Partial or unfinished workflow
                      </option>
                    </select>
                  </label>
                  <label>
                    Sort
                    <select
                      value={sort}
                      onChange={(e) => {
                        setSort(e.target.value);
                        setOffset(0);
                      }}
                    >
                      <option value="newest">Newest</option>
                      <option value="oldest">Oldest</option>
                      <option value="company">Company name</option>
                      <option value="activity">Latest request activity</option>
                    </select>
                  </label>
                  <button className="button button-primary">Search</button>
                </form>
                <div className="workspace-customer-grid">
                  {customers.items.map((c) => (
                    <article className="workspace-customer-card" key={c.id}>
                      <h2>
                        <a
                          href={`/workspace?view=customers&id=${c.id}`}
                          onClick={(e) => {
                            e.preventDefault();
                            navigate("customers", c.id);
                          }}
                        >
                          {c.company_name}
                        </a>
                      </h2>
                      <p>
                        {c.contact_name}
                        <br />
                        {c.contact_email}
                      </p>
                      <p>{c.profile.industry || "Industry not specified"}</p>
                      <span
                        className={`status status-${c.workflow_status.toLowerCase()}`}
                      >
                        {label(c.workflow_status)}
                      </span>
                      <p>
                        {c.completed_tasks} tasks done · {c.open_tasks} open
                      </p>
                      {c.partial_completion && (
                        <p className="field-warning">
                          Customer exists; check the related request for partial
                          effects.
                        </p>
                      )}
                    </article>
                  ))}
                </div>
                {pager(customers)}
              </section>
            )}
            {view === "customers" && customer && customer.id === customerId && (
              <section className="panel">
                <button
                  className="text-button"
                  onClick={() => navigate("customers")}
                >
                  ← All customers
                </button>
                <p>
                  {customer.contact_name} · {customer.contact_email}
                </p>
                {customer.archived && (
                  <p role="status">
                    Deleted customer · Read-only audit record.
                  </p>
                )}
                {session.role === "operator" && !customer.archived && (
                  <DeleteProposal
                    path={`/customers/${customer.id}`}
                    revision={customer.revision}
                    label="customer"
                    session={session}
                    onCreated={created}
                    onError={setError}
                  />
                )}
                <p>
                  Workflow result:{" "}
                  <strong>{label(customer.workflow_status)}</strong>. Checklist:{" "}
                  {customer.completed_tasks} done, {customer.open_tasks} open.
                </p>
                <div className="workspace-tabs" aria-label="Customer sections">
                  {[
                    "profile",
                    "onboarding",
                    "requests",
                    "drafts",
                    "history",
                  ].map((t) => (
                    <button
                      key={t}
                      className="button button-secondary"
                      aria-pressed={tab === t}
                      onClick={() => {
                        if (confirmDiscard()) setTab(t);
                      }}
                    >
                      {label(t)}
                    </button>
                  ))}
                </div>
                {tab === "profile" && (
                  <>
                    <dl className="workspace-profile">
                      {Object.entries(customer.profile).map(([key, value]) => (
                        <div key={key}>
                          <dt>{label(key)}</dt>
                          <dd>{value || "Not specified"}</dd>
                        </div>
                      ))}
                    </dl>
                    {session.role === "operator" && !customer.archived && (
                      <ProfileEditor
                        key={`${customer.id}-${editorGeneration}`}
                        customer={customer}
                        session={session}
                        onCreated={created}
                        onError={setError}
                      />
                    )}
                  </>
                )}
                {tab === "onboarding" && (
                  <>
                    <h2>Automatic milestones</h2>
                    <p>
                      Read-only milestones follow the verified workflow
                      evidence, not manual task completion.
                    </p>
                    <ol>
                      {[
                        "Required intake complete",
                        "Exact plan prepared",
                        "Human approval recorded",
                        "Requested actions executed",
                        "Verification passed",
                      ].map((milestone, index) => (
                        <li key={milestone}>
                          {milestone}:{" "}
                          {customer.workflow_status === "COMPLETED" || index < 2
                            ? "Recorded"
                            : "Inspect request evidence"}
                        </li>
                      ))}
                    </ol>
                    <h2>Manual checklist</h2>
                    {tasks.length === 0 && (
                      <p>No manual tasks have been approved yet.</p>
                    )}
                    {tasks.map((t) => (
                      <article className="workspace-task" key={t.id}>
                        <h3>{t.title}</h3>
                        <p>{t.description}</p>
                        <span
                          className={`status status-${t.status.toLowerCase()}`}
                        >
                          {label(t.status)}
                        </span>
                        {t.overdue && (
                          <strong className="field-warning"> Overdue</strong>
                        )}
                        <p>Due: {t.due_date ?? "No due date"}</p>
                        <p>{t.completion_note}</p>
                        {session.role === "operator" && !customer.archived && (
                          <TaskEditor
                            key={`${t.id}-${editorGeneration}`}
                            customerId={customer.id}
                            task={t}
                            session={session}
                            onCreated={created}
                            onError={setError}
                          />
                        )}
                        {session.role === "operator" && !customer.archived && (
                          <DeleteProposal
                            path={`/customers/${customer.id}/tasks/${t.id}`}
                            revision={t.revision}
                            label="task"
                            session={session}
                            onCreated={created}
                            onError={setError}
                          />
                        )}
                      </article>
                    ))}
                    {session.role === "operator" && !customer.archived && (
                      <TaskEditor
                        key={`${customer.id}-new-${editorGeneration}`}
                        customerId={customer.id}
                        session={session}
                        onCreated={created}
                        onError={setError}
                      />
                    )}
                  </>
                )}
                {(tab === "requests" || tab === "history") && (
                  <>
                    {tab === "history" && (
                      <p>
                        Open each request for immutable plans, decision reasons,
                        audit events and verified receipts.
                      </p>
                    )}
                    {runList(runs)}
                    {pager(runs)}
                  </>
                )}
                {tab === "drafts" && (
                  <>
                    <p className="workspace-callout">
                      Draft only. No email delivery is enabled.
                    </p>
                    {!drafts.length && <p>No saved draft for this customer.</p>}
                    {drafts.map((d) => (
                      <article key={d.id} className="workspace-draft">
                        <h3>{d.subject}</h3>
                        <p>
                          Recipient: {d.recipient} · {d.status}
                        </p>
                        <pre>{d.body}</pre>
                        <Link href={`/?run=${d.run_id}`}>
                          Open approved plan and report
                        </Link>
                      </article>
                    ))}
                  </>
                )}
              </section>
            )}
            {(view === "requests" || view === "approvals") && (
              <>
                {view === "requests" && (
                  <RequestBuilder
                    key={`${session.session_id}-${followUpRunId ?? "new"}-${editorGeneration}`}
                    session={session}
                    templates={templates}
                    onError={setError}
                    followUpRunId={followUpRunId}
                  />
                )}
                <section className="panel">
                  <h2>
                    {view === "approvals"
                      ? "Independent review queue"
                      : "Saved requests"}
                  </h2>
                  <p>
                    {view === "approvals"
                      ? "Open the exact current proposal before approving. Signing out an operator no longer removes ownership."
                      : "Live planning, saved replay fixtures and human-authored changes are identified in each plan."}
                  </p>
                  {runList(runs)}
                  {pager(runs)}
                </section>
              </>
            )}
            {view === "imports" && (
              <ImportsPanel
                key={`${session.session_id}-${editorGeneration}`}
                session={session}
                templates={templates}
                onError={setError}
              />
            )}
            {view === "templates" && (
              <TemplatesPanel
                key={`${session.session_id}-${editorGeneration}`}
                session={session}
                templates={templates}
                onError={setError}
                onSaved={() => {
                  setNotice(
                    "Template version saved. Existing requests retain their original snapshot.",
                  );
                  reload();
                }}
              />
            )}
          </>
        )}
        <footer className="page-footer">
          <span>BusinessFlow AI · Synthetic customer workspace</span>
          <span>Saved drafts · Independent approval · Verified effects</span>
        </footer>
      </main>
    </div>
  );
}
