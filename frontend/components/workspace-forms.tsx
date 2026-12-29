"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import Link from "next/link";
import { api, ApiError } from "../lib/api";
import { planningFailure } from "../lib/workflow";
import type { Customer, Profile, Task, Template } from "../lib/workspace";
import {
  emptyProfile,
  parseCreatedRun,
  parseCustomer,
  parsePage,
  parseProfile,
  workspaceGet,
  workspacePost,
} from "../lib/workspace";
import type { SessionInfo } from "../lib/types";
import { CustomerDetailsFields } from "./customer-crud";

export function ProfileFields({
  value,
  onChange,
  prefix,
}: {
  value: Profile;
  onChange: (profile: Profile) => void;
  prefix: string;
}) {
  return (
    <div className="workspace-fields">
      <label htmlFor={`${prefix}-industry`}>Industry</label>
      <input
        id={`${prefix}-industry`}
        maxLength={120}
        value={value.industry}
        onChange={(e) => onChange({ ...value, industry: e.target.value })}
      />
      <label htmlFor={`${prefix}-requirements`}>
        Service or product requirements
      </label>
      <textarea
        id={`${prefix}-requirements`}
        rows={3}
        maxLength={2000}
        value={value.requirements}
        onChange={(e) => onChange({ ...value, requirements: e.target.value })}
      />
      <label htmlFor={`${prefix}-language`}>
        Preferred communication language
      </label>
      <select
        id={`${prefix}-language`}
        value={value.preferred_language}
        onChange={(e) =>
          onChange({ ...value, preferred_language: e.target.value })
        }
      >
        {["English", "Tamil", "Hindi"].map((l) => (
          <option key={l}>{l}</option>
        ))}
      </select>
      <small>Preference only; translation quality is not guaranteed.</small>
      <label htmlFor={`${prefix}-notes`}>Synthetic onboarding notes</label>
      <textarea
        id={`${prefix}-notes`}
        rows={3}
        maxLength={2000}
        value={value.notes}
        onChange={(e) => onChange({ ...value, notes: e.target.value })}
      />
    </div>
  );
}

export function RequestBuilder({
  session,
  templates,
  onError,
  followUpRunId,
}: {
  session: SessionInfo;
  templates: Template[];
  onError: (message: string) => void;
  followUpRunId?: string | null;
}) {
  const [company, setCompany] = useState("");
  const [contact, setContact] = useState("");
  const [email, setEmail] = useState("");
  const [instructions, setInstructions] = useState("");
  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [templateId, setTemplateId] = useState("standard");
  const [synthetic, setSynthetic] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [submissionId, setSubmissionId] = useState("");
  const [matches, setMatches] = useState<Customer[] | null>(null);
  const [created, setCreated] = useState<{
    run_id: string;
    status: string;
    failure_code: string | null;
    missing_fields: string[];
  } | null>(null);
  const resetConfirmations = () => {
    setSynthetic(false);
    setConsent(false);
    setCreated(null);
    setMatches(null);
  };
  useEffect(() => {
    let active = true;
    const storageKey = `workspace-submission:${session.session_id}:${followUpRunId ?? "new"}`;
    let id = crypto.randomUUID();
    try {
      const existing = sessionStorage.getItem(storageKey);
      if (existing && /^[a-f0-9-]{36}$/.test(existing)) id = existing;
      sessionStorage.setItem(storageKey, id);
    } catch {
      /* Storage is optional; only a non-secret submission identifier is retained. */
    }
    void Promise.resolve()
      .then(() => {
        if (active) setSubmissionId(id);
        return workspaceGet(`/intake-submissions/${id}`, parseCreatedRun);
      })
      .then((result) => {
        if (active) setCreated(result);
      })
      .catch((reason: unknown) => {
        if (active && !(reason instanceof ApiError && reason.status === 404))
          onError(
            reason instanceof Error
              ? reason.message
              : "Could not check the previous submission.",
          );
      });
    return () => {
      active = false;
    };
  }, [session.session_id, followUpRunId, onError]);
  useEffect(() => {
    let active = true;
    if (followUpRunId) {
      void api
        .previewPlan(followUpRunId)
        .then((plan) => {
          if (!active) return;
          setCompany(plan.normalized_request.company_name);
          setContact(plan.normalized_request.contact_name);
          setEmail(plan.normalized_request.contact_email);
          const context = plan.normalized_request.workspace;
          if (context?.profile) setProfile(parseProfile(context.profile));
          if (typeof context?.template_id === "string")
            setTemplateId(context.template_id);
          setSynthetic(false);
          setConsent(false);
        })
        .catch((reason) => {
          if (active)
            onError(
              reason instanceof Error
                ? reason.message
                : "Could not load rejected request.",
            );
        });
    }
    return () => {
      active = false;
    };
  }, [followUpRunId, onError]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    onError("");
    try {
      const result = await workspacePost(
        "/intake",
        {
          company_name: company,
          contact_name: contact,
          contact_email: email,
          request_text: instructions || null,
          profile,
          template_id: templateId,
          synthetic_confirmed: synthetic,
          consent_confirmed: consent,
          follow_up_run_id: followUpRunId ?? null,
          submission_id: submissionId,
        },
        session.csrf_token,
        parseCreatedRun,
      );
      setCreated(result);
    } catch (e) {
      onError(e instanceof Error ? e.message : "Planning failed.");
    } finally {
      setBusy(false);
    }
  }
  const selected = templates.find((t) => t.id === templateId);
  if (!session.can_create_runs || !session.can_use_live)
    return (
      <div className="workspace-callout">
        Custom intake requires a private live operator session.{" "}
        <Link href="/">Open the current replay samples or sign in</Link>.
      </div>
    );
  return (
    <details
      className="panel workspace-builder"
      open={followUpRunId ? true : undefined}
    >
      <summary>Prepare a customer onboarding request</summary>
      <p>
        Use fictional data only. Planning creates a proposal; business records
        require independent approval.
      </p>
      {followUpRunId && (
        <p className="workspace-callout">
          Corrected follow-up to rejected request {followUpRunId.slice(0, 8)}.
          Review all copied values and confirm consent again. The rejected
          request stays unchanged.
        </p>
      )}
      <form
        className="stack-form"
        autoComplete="off"
        onSubmit={(e) => void submit(e)}
      >
        <label htmlFor="workspace-template">Onboarding template</label>
        <select
          id="workspace-template"
          value={templateId}
          onChange={(e) => {
            setTemplateId(e.target.value);
            resetConfirmations();
          }}
        >
          {templates.map((t) => (
            <option key={t.id} value={t.id}>
              {t.definition.name} · v{t.version}
            </option>
          ))}
        </select>
        {selected && (
          <p className="workspace-callout">
            Actions:{" "}
            {selected.definition.actions
              .map((a) => a.replaceAll("_", " "))
              .join(", ")}
            . Initial tasks:{" "}
            {selected.definition.tasks.map((t) => t.title).join(", ") || "None"}
            . Template versions are saved with the proposal.
          </p>
        )}
        <label htmlFor="workspace-company">Company name</label>
        <input
          id="workspace-company"
          required
          minLength={2}
          maxLength={120}
          value={company}
          onChange={(e) => {
            setCompany(e.target.value);
            resetConfirmations();
          }}
        />
        <label htmlFor="workspace-contact">Contact name</label>
        <input
          id="workspace-contact"
          required
          minLength={2}
          maxLength={100}
          value={contact}
          onChange={(e) => {
            setContact(e.target.value);
            resetConfirmations();
          }}
        />
        <label htmlFor="workspace-email">Fictional contact email</label>
        <input
          id="workspace-email"
          type="email"
          pattern=".+@.+\.test"
          title="Use an email ending in .test"
          placeholder="operator@example.test"
          required
          maxLength={254}
          value={email}
          onChange={(e) => {
            setEmail(e.target.value);
            resetConfirmations();
          }}
        />
        <button
          className="button button-secondary"
          type="button"
          disabled={busy || !email}
          onClick={async () => {
            setBusy(true);
            try {
              const page = await workspaceGet(
                `/duplicates?email=${encodeURIComponent(email)}`,
                (v) => parsePage(v, parseCustomer),
              );
              setMatches(page.items);
            } catch (e) {
              onError(
                e instanceof Error ? e.message : "Duplicate check failed.",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          Check for existing customers
        </button>
        {matches && (
          <div role="status">
            {matches.length ? (
              <ul>
                {matches.map((c) => (
                  <li key={c.id}>
                    <Link href={`/workspace?view=customers&id=${c.id}`}>
                      {c.company_name} — {c.contact_email}
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              "No saved customer matches this email. The server checks again before execution."
            )}
          </div>
        )}
        <ProfileFields
          value={profile}
          prefix="intake-profile"
          onChange={(next) => {
            setProfile(next);
            resetConfirmations();
          }}
        />
        <label htmlFor="workspace-instructions">
          Additional fictional onboarding instructions
        </label>
        <textarea
          id="workspace-instructions"
          maxLength={4000}
          rows={3}
          value={instructions}
          onChange={(e) => {
            setInstructions(e.target.value);
            resetConfirmations();
          }}
        />
        <label className="consent-row">
          <input
            type="checkbox"
            required
            checked={synthetic}
            onChange={(e) => setSynthetic(e.target.checked)}
          />
          All entries are fictional synthetic data.
        </label>
        <label className="consent-row">
          <input
            type="checkbox"
            required
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          I explicitly confirm processing consent for this synthetic scenario.
        </label>
        <button
          className="button button-primary"
          disabled={busy || !submissionId || !synthetic || !consent}
        >
          {busy ? "Preparing proposal…" : "Prepare exact plan"}
        </button>
        <button
          type="button"
          className="text-button"
          disabled={busy}
          onClick={() => {
            const id = crypto.randomUUID();
            setSubmissionId(id);
            try {
              sessionStorage.setItem(
                `workspace-submission:${session.session_id}:${followUpRunId ?? "new"}`,
                id,
              );
            } catch {
              /* Optional storage. */
            }
            setCompany("");
            setContact("");
            setEmail("");
            setInstructions("");
            setProfile({ ...emptyProfile });
            setTemplateId("standard");
            resetConfirmations();
          }}
        >
          Start a deliberately new request
        </button>
        {created && (
          <p role="status">
            Request {created.status.replaceAll("_", " ")}.{" "}
            {created.missing_fields.length > 0 &&
              `Review: ${created.missing_fields.join(", ")}. `}
            {created.failure_code && planningFailure(created.failure_code)}{" "}
            <Link href={`/?run=${created.run_id}`}>Open this request</Link>. No
            business writes occur until approval.
          </p>
        )}
      </form>
    </details>
  );
}

export function ProfileEditor({
  customer,
  session,
  onCreated,
  onError,
}: {
  customer: Customer;
  session: SessionInfo;
  onCreated: (runId: string) => void;
  onError: (message: string) => void;
}) {
  const [value, setValue] = useState(customer.profile);
  const [details, setDetails] = useState({
    company_name: customer.company_name,
    contact_name: customer.contact_name,
    contact_email: customer.contact_email,
  });
  const [baseRevision, setBaseRevision] = useState(customer.revision);
  const [busy, setBusy] = useState(false);
  return (
    <details className="workspace-editor">
      <summary>Edit customer and profile</summary>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            const run = await workspacePost(
              `/customers/${customer.id}/profile-changes`,
              {
                customer_id: customer.id,
                expected_revision: baseRevision,
                profile: value,
                details,
              },
              session.csrf_token,
              parseCreatedRun,
            );
            onCreated(run.run_id);
          } catch (error) {
            onError(
              error instanceof Error
                ? error.message
                : "Could not propose change.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <p>
          Current saved revision: {customer.revision}. Your proposal will not
          overwrite it until an independent approver authorizes the exact
          change.
        </p>
        <ProfileFields
          value={value}
          onChange={setValue}
          prefix="profile-update"
        />
        <CustomerDetailsFields
          value={details}
          onChange={setDetails}
          prefix="edit-customer"
        />
        {baseRevision !== customer.revision && (
          <p role="status">
            Saved values changed. Discard this edit to load the current revision
            before proposing a change.
          </p>
        )}
        <button
          type="button"
          className="text-button"
          disabled={busy}
          onClick={() => {
            setValue(customer.profile);
            setDetails({
              company_name: customer.company_name,
              contact_name: customer.contact_name,
              contact_email: customer.contact_email,
            });
            setBaseRevision(customer.revision);
          }}
        >
          Discard profile edit
        </button>
        <button
          className="button button-primary"
          disabled={busy || baseRevision !== customer.revision}
        >
          {busy ? "Saving proposal…" : "Submit profile change for approval"}
        </button>
      </form>
    </details>
  );
}

export function TaskEditor({
  customerId,
  task,
  session,
  onCreated,
  onError,
}: {
  customerId: string;
  task?: Task;
  session: SessionInfo;
  onCreated: (runId: string) => void;
  onError: (message: string) => void;
}) {
  const [title, setTitle] = useState(task?.title ?? "");
  const [description, setDescription] = useState(task?.description ?? "");
  const [due, setDue] = useState(task?.due_date ?? "");
  const [status, setStatus] = useState(task?.status ?? "TODO");
  const [note, setNote] = useState(task?.completion_note ?? "");
  const [baseRevision, setBaseRevision] = useState(task?.revision ?? 0);
  const [busy, setBusy] = useState(false);
  const prefix = task?.id ?? "new-task";
  return (
    <details className="workspace-editor">
      <summary>
        {task ? "Propose task update" : "Propose a new checklist task"}
      </summary>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            const run = await workspacePost(
              `/customers/${customerId}/task-changes`,
              {
                customer_id: customerId,
                task_id: task?.id ?? null,
                expected_revision: baseRevision,
                task: {
                  title,
                  description,
                  due_date: due || null,
                  status,
                  completion_note: note,
                },
              },
              session.csrf_token,
              parseCreatedRun,
            );
            onCreated(run.run_id);
          } catch (error) {
            onError(
              error instanceof Error
                ? error.message
                : "Could not propose task change.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <p>Task changes are proposals until independently approved.</p>
        <label htmlFor={`${prefix}-title`}>Task title</label>
        <input
          id={`${prefix}-title`}
          required
          minLength={2}
          maxLength={120}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <label htmlFor={`${prefix}-description`}>Description</label>
        <textarea
          id={`${prefix}-description`}
          maxLength={2000}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
        <label htmlFor={`${prefix}-due`}>Due date</label>
        <input
          id={`${prefix}-due`}
          type="date"
          value={due}
          onChange={(e) => setDue(e.target.value)}
        />
        <label htmlFor={`${prefix}-status`}>Proposed status</label>
        <select
          id={`${prefix}-status`}
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="TODO">To do</option>
          <option value="IN_PROGRESS">In progress</option>
          <option value="DONE">Done</option>
        </select>
        <label htmlFor={`${prefix}-note`}>Completion note</label>
        <textarea
          id={`${prefix}-note`}
          maxLength={2000}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        {baseRevision !== (task?.revision ?? 0) && (
          <p role="status">
            This task changed. Discard your edit to load its current revision.
          </p>
        )}
        <button
          type="button"
          className="text-button"
          disabled={busy}
          onClick={() => {
            setTitle(task?.title ?? "");
            setDescription(task?.description ?? "");
            setDue(task?.due_date ?? "");
            setStatus(task?.status ?? "TODO");
            setNote(task?.completion_note ?? "");
            setBaseRevision(task?.revision ?? 0);
          }}
        >
          Discard task edit
        </button>
        <button
          className="button button-primary"
          disabled={busy || baseRevision !== (task?.revision ?? 0)}
        >
          {busy ? "Saving proposal…" : "Submit task change for approval"}
        </button>
      </form>
    </details>
  );
}
