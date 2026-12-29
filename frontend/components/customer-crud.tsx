"use client";

import { useState } from "react";
import Link from "next/link";
import type { SessionInfo } from "../lib/types";
import { parseCreatedRun, workspacePost } from "../lib/workspace";

export interface CustomerDetails {
  company_name: string;
  contact_name: string;
  contact_email: string;
}

export function CustomerDetailsFields({
  value,
  onChange,
  prefix,
}: {
  value: CustomerDetails;
  onChange: (value: CustomerDetails) => void;
  prefix: string;
}) {
  return (
    <>
      {(
        [
          ["company_name", "Company name", 120],
          ["contact_name", "Contact name", 100],
          ["contact_email", "Fictional contact email", 254],
        ] as const
      ).map(([key, label, max]) => (
        <label key={key} htmlFor={`${prefix}-${key}`}>
          {label}
          <input
            id={`${prefix}-${key}`}
            required
            minLength={key === "contact_email" ? 3 : 2}
            maxLength={max}
            type={key === "contact_email" ? "email" : "text"}
            pattern={key === "contact_email" ? ".+@.+\\.test" : undefined}
            title={
              key === "contact_email"
                ? "Use a synthetic email ending in .test"
                : undefined
            }
            value={value[key]}
            onChange={(e) => onChange({ ...value, [key]: e.target.value })}
          />
        </label>
      ))}
    </>
  );
}

export function CreateCustomer({
  session,
  onError,
}: {
  session: SessionInfo;
  onError: (message: string) => void;
}) {
  const [value, setValue] = useState<CustomerDetails>({
    company_name: "",
    contact_name: "",
    contact_email: "",
  });
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [submission, setSubmission] = useState("");
  const [runId, setRunId] = useState("");
  const [resultStatus, setResultStatus] = useState("");
  return (
    <details className="workspace-editor">
      <summary>Create customer</summary>
      <p>
        Manual entry · No AI inference. This creates a customer-only proposal.
        An independent approver must review it before the record is saved.
      </p>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          onError("");
          const id = submission || crypto.randomUUID();
          setSubmission(id);
          try {
            const run = await workspacePost(
              "/customers",
              {
                ...value,
                submission_id: id,
                synthetic_confirmed: confirmed,
                consent_confirmed: confirmed,
              },
              session.csrf_token,
              parseCreatedRun,
            );
            setRunId(run.run_id);
            setResultStatus(run.status);
          } catch (error) {
            onError(
              error instanceof Error
                ? error.message
                : "Could not prepare customer.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <CustomerDetailsFields
          value={value}
          prefix="create-customer"
          onChange={(next) => {
            setValue(next);
            setConfirmed(false);
            setRunId("");
            // Changed content is a deliberate new submission; unchanged retries reuse the ID.
            setSubmission("");
          }}
        />
        <label className="consent-row">
          <input
            type="checkbox"
            required
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
          />
          I confirm these details are fictional and explicitly consent to
          processing this synthetic scenario.
        </label>
        <button
          className="button button-primary"
          disabled={busy || !confirmed || !!runId}
        >
          {busy ? "Preparing proposal…" : "Submit customer for approval"}
        </button>
        {runId && (
          <p role="status">
            {resultStatus === "NEEDS_INPUT"
              ? "Customer could not be created. Review the request for duplicate or missing details."
              : `Request status: ${resultStatus.replaceAll("_", " ")}.`}{" "}
            <Link href={`/?run=${runId}`}>
              Review the exact plan and status
            </Link>
            . Customer creation requires approval.
          </p>
        )}
      </form>
    </details>
  );
}

export function DeleteProposal({
  path,
  revision,
  label,
  session,
  onCreated,
  onError,
}: {
  path: string;
  revision: number;
  label: string;
  session: SessionInfo;
  onCreated: (runId: string) => void;
  onError: (message: string) => void;
}) {
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <details className="workspace-editor">
      <summary>Delete {label}</summary>
      <p>
        After independent approval, this record is removed from active lists.
        Audit history and saved drafts are retained. No data is permanently
        erased.
      </p>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          onError("");
          try {
            const run = await workspacePost(
              path,
              { expected_revision: revision },
              session.csrf_token,
              parseCreatedRun,
              "DELETE",
            );
            onCreated(run.run_id);
            setConfirmed(false);
          } catch (error) {
            onError(
              error instanceof Error
                ? error.message
                : "Could not propose deletion.",
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <label className="consent-row">
          <input
            type="checkbox"
            required
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
          />
          I want to propose deleting this {label}.
        </label>
        <button
          className="button button-secondary"
          disabled={busy || !confirmed}
        >
          {busy
            ? "Preparing proposal…"
            : `Submit ${label} deletion for approval`}
        </button>
      </form>
    </details>
  );
}
