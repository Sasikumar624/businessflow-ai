"use client";

import { useEffect, useState } from "react";
import { CustomerIntake } from "./customer-intake";
import { StatusMessage } from "./status-message";
import { planningFailure } from "../lib/workflow";
import type { CustomerIntake as Intake, SessionInfo } from "../lib/types";
import {
  array,
  number,
  parseCreatedRun,
  record,
  string,
  workspaceGet,
  workspacePost,
} from "../lib/workspace";

function parseClarification(value: unknown) {
  const r = record(value),
    input = record(r.intake);
  if (typeof r.can_correct !== "boolean")
    throw new Error("Invalid correction permissions.");
  return {
    version: number(r.plan_version),
    missing: array(r.missing_fields, string),
    reason: r.clarification_code === null ? null : string(r.clarification_code),
    failure: r.failure_code === null ? null : string(r.failure_code),
    canCorrect: r.can_correct,
    workspace: input.workspace,
    actions: array(input.requested_actions, string),
    intake: {
      company_name:
        input.company_name === null ? "" : string(input.company_name),
      contact_name:
        input.contact_name === null ? "" : string(input.contact_name),
      contact_email:
        input.contact_email === null ? "" : string(input.contact_email),
      request_text:
        input.request_text === null ? "" : string(input.request_text),
      consent_confirmed: false,
      synthetic_confirmed: false,
    } satisfies Intake,
  };
}

export function ClarificationForm({
  runId,
  session,
  onCorrected,
}: {
  runId: string;
  session: SessionInfo;
  onCorrected: () => Promise<void>;
}) {
  const [saved, setSaved] = useState<ReturnType<
    typeof parseClarification
  > | null>(null);
  const [intake, setIntake] = useState<Intake | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    void workspaceGet(`/requests/${runId}/clarification`, parseClarification)
      .then((result) => {
        if (active) {
          setSaved(result);
          setIntake(result.intake);
        }
      })
      .catch((reason: unknown) => {
        if (active)
          setError(
            reason instanceof Error
              ? reason.message
              : "Saved intake is unavailable.",
          );
      });
    return () => {
      active = false;
    };
  }, [runId]);
  return (
    <section aria-label="Saved intake and correction">
      <h3>Review and correct saved intake</h3>
      {error && <StatusMessage tone="error">{error}</StatusMessage>}
      {saved && (
        <>
          {saved.missing.length > 0 && (
            <p>
              Information to review:{" "}
              {saved.missing
                .map((field) => field.replaceAll("_", " "))
                .join(", ")}
              .
            </p>
          )}
          {saved.reason && (
            <p>Review required: {saved.reason.replaceAll("_", " ")}.</p>
          )}
          {saved.failure && <p>{planningFailure(saved.failure)}</p>}
          {saved.workspace != null && (
            <details>
              <summary>
                Preserved profile, checklist and template snapshot
              </summary>
              <pre>{JSON.stringify(saved.workspace, null, 2)}</pre>
            </details>
          )}
          {saved.canCorrect && intake ? (
            <CustomerIntake
              idPrefix={`correction-${runId}-`}
              actions={saved.actions}
              value={intake}
              onChange={setIntake}
              busy={busy}
              correcting
              onSubmit={async (event) => {
                event.preventDefault();
                setBusy(true);
                setError("");
                try {
                  const result = await workspacePost(
                    `/requests/${runId}/correction`,
                    {
                      ...intake,
                      company_name: intake.company_name.trim() || null,
                      contact_name: intake.contact_name.trim() || null,
                      contact_email: intake.contact_email.trim() || null,
                      request_text: intake.request_text.trim() || null,
                      expected_version: saved.version,
                    },
                    session.csrf_token,
                    parseCreatedRun,
                  );
                  setIntake({
                    ...intake,
                    synthetic_confirmed: false,
                    consent_confirmed: false,
                  });
                  setSaved(null);
                  await onCorrected();
                  if (
                    result.status === "NEEDS_INPUT" ||
                    result.status === "FAILED"
                  ) {
                    const next = await workspaceGet(
                      `/requests/${runId}/clarification`,
                      parseClarification,
                    );
                    setSaved(next);
                    setIntake(next.intake);
                  }
                } catch (reason) {
                  setError(
                    reason instanceof Error
                      ? reason.message
                      : "Correction failed. Reload the saved request before retrying.",
                  );
                } finally {
                  setBusy(false);
                }
              }}
            />
          ) : (
            <p>
              This saved request cannot be corrected from this session. Rejected
              requests remain terminal; executed effects must be reviewed before
              recovery.
            </p>
          )}
        </>
      )}
    </section>
  );
}
