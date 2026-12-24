"use client";

import { useState } from "react";
import Link from "next/link";
import type { SessionInfo } from "../lib/types";
import { StatusMessage } from "./status-message";
import { runFeedbackTone } from "../lib/workflow";
import type { MessageTone } from "../lib/types";
import type {
  Comparison,
  ImportBatch,
  ImportRow,
  Template,
  Task,
} from "../lib/workspace";
import {
  array,
  number,
  parseComparison,
  parseCreatedRun,
  parseImport,
  parseTemplate,
  record,
  string,
  workspaceGet,
  workspacePost,
} from "../lib/workspace";

export function VersionComparison({
  runId,
  onError,
}: {
  runId: string;
  onError: (message: string) => void;
}) {
  const [versions, setVersions] = useState<
    { version: number; hash: string; created_at: string }[]
  >([]);
  const [selected, setSelected] = useState<Comparison | null>(null);
  const [busy, setBusy] = useState(false);
  async function load(version?: number) {
    setBusy(true);
    try {
      const list = await workspaceGet(`/requests/${runId}/versions`, (v) =>
        array(v, (item) => {
          const r = record(item);
          return {
            version: number(r.version),
            hash: string(r.hash),
            created_at: string(r.created_at),
          };
        }),
      );
      setVersions(list);
      if (list.length)
        setSelected(
          await workspaceGet(
            `/requests/${runId}/comparison?version=${version ?? list[0].version}`,
            parseComparison,
          ),
        );
    } catch (error) {
      onError(
        error instanceof Error ? error.message : "Could not compare versions.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="workspace-comparison">
      <summary>Versions and decision history</summary>
      <button
        className="button button-secondary"
        disabled={busy}
        onClick={() => void load()}
      >
        {busy ? "Loading versions…" : "Load saved versions"}
      </button>
      {versions.length > 0 && (
        <label>
          Plan version
          <select
            value={selected?.version ?? versions[0].version}
            onChange={(e) => void load(Number(e.target.value))}
          >
            {versions.map((v) => (
              <option key={v.version} value={v.version}>
                Version {v.version}
              </option>
            ))}
          </select>
        </label>
      )}
      {selected && (
        <>
          <p>
            {selected.previous_version
              ? `Version ${selected.previous_version} → ${selected.version}`
              : "First saved version"}{" "}
            ·{" "}
            {selected.is_current
              ? "Current version"
              : "Historical, cannot approve"}
          </p>
          <p>
            Decision: {selected.decision ?? "No recorded decision"}
            {selected.reason ? ` — ${selected.reason}` : ""}
          </p>
          <code className="workspace-hash">{selected.hash}</code>
          {selected.changes.length ? (
            <div className="workspace-table-scroll">
              <table>
                <caption>Stored field changes; no model calls</caption>
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Before</th>
                    <th>After</th>
                  </tr>
                </thead>
                <tbody>
                  {selected.changes.map((c) => (
                    <tr key={c.field}>
                      <th scope="row">
                        {c.field}
                        <br />
                        <small>{c.kind}</small>
                      </th>
                      <td>
                        {c.kind === "added"
                          ? "Not present"
                          : JSON.stringify(c.before)}
                      </td>
                      <td>
                        {c.kind === "removed"
                          ? "Removed"
                          : JSON.stringify(c.after)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>No changes from the previous saved version.</p>
          )}
        </>
      )}
    </details>
  );
}

export function TemplatesPanel({
  session,
  templates,
  onError,
  onSaved,
}: {
  session: SessionInfo;
  templates: Template[];
  onError: (message: string) => void;
  onSaved: () => void;
}) {
  const [editing, setEditing] = useState<Template | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [instructions, setInstructions] = useState("");
  const [crm, setCrm] = useState(true);
  const [draft, setDraft] = useState(true);
  const [tasks, setTasks] = useState<
    Omit<Task, "id" | "revision" | "overdue">[]
  >([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  function edit(template: Template) {
    setEditing(template);
    setName(
      template.builtin
        ? `${template.definition.name} copy`
        : template.definition.name,
    );
    setDescription(template.definition.description);
    setInstructions(template.definition.instructions);
    setCrm(template.definition.actions.includes("upsert_crm"));
    setDraft(template.definition.actions.includes("draft_welcome_email"));
    setTasks(template.definition.tasks.map((task) => ({ ...task })));
    setNotice("");
  }
  function resetEditor() {
    setEditing(null);
    setName("");
    setDescription("");
    setInstructions("");
    setCrm(true);
    setDraft(true);
    setTasks([]);
  }
  return (
    <section className="panel">
      <h2>Reusable onboarding templates</h2>
      <p>
        Template configuration never creates customer records. Each request
        snapshots the exact template version for review.
      </p>
      <div className="workspace-customer-grid">
        {templates.map((t) => (
          <article className="workspace-customer-card" key={t.id}>
            <h3>
              {t.definition.name} · v{t.version}
            </h3>
            <p>{t.definition.description}</p>
            <p>
              {t.definition.actions
                .map((a) => a.replaceAll("_", " "))
                .join(", ")}
            </p>
            <small>
              {t.builtin ? "Built-in, read-only" : "Your versioned template"}
            </small>
            {session.role === "operator" && (
              <button
                className="button button-secondary"
                onClick={() => edit(t)}
              >
                {t.builtin ? "Use as a new template" : "Create next version"}
              </button>
            )}
          </article>
        ))}
      </div>
      {session.role === "operator" && (
        <form
          className="stack-form workspace-editor"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            onError("");
            setNotice("");
            try {
              if (tasks.length > 20)
                throw new Error(
                  "A template supports at most 20 checklist tasks.",
                );
              const payload = {
                name,
                description,
                instructions,
                expected_version:
                  editing && !editing.builtin ? editing.version : 0,
                actions: [
                  "create_customer",
                  ...(crm ? ["upsert_crm"] : []),
                  ...(draft ? ["draft_welcome_email"] : []),
                ],
                tasks,
              };
              const saved = await workspacePost(
                editing && !editing.builtin
                  ? `/templates/${editing.id}/versions`
                  : "/templates",
                payload,
                session.csrf_token,
                parseTemplate,
              );
              setNotice(
                `Saved ${saved.definition.name}, version ${saved.version}. Existing requests are unchanged.`,
              );
              resetEditor();
              onSaved();
            } catch (error) {
              onError(
                error instanceof Error
                  ? error.message
                  : "Could not save template.",
              );
            } finally {
              setBusy(false);
            }
          }}
        >
          <h3>
            {editing && !editing.builtin
              ? "Create a new version"
              : "Create your template"}
          </h3>
          <label htmlFor="template-name">Name</label>
          <input
            id="template-name"
            required
            minLength={2}
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <label htmlFor="template-description">Description</label>
          <textarea
            id="template-description"
            maxLength={2000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <label htmlFor="template-instructions">
            Bounded onboarding and draft-style instructions
          </label>
          <textarea
            id="template-instructions"
            maxLength={2000}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
          />
          <fieldset>
            <legend>Allowed actions</legend>
            <p>Customer creation is always included.</p>
            <label className="consent-row">
              <input
                type="checkbox"
                checked={crm}
                onChange={(e) => setCrm(e.target.checked)}
              />
              Add sandbox CRM record
            </label>
            <label className="consent-row">
              <input
                type="checkbox"
                checked={draft}
                onChange={(e) => setDraft(e.target.checked)}
              />
              Prepare welcome email draft
            </label>
          </fieldset>
          <fieldset disabled={busy}>
            <legend>Initial checklist tasks (maximum 20)</legend>
            {tasks.map((task, index) => (
              <fieldset key={index}>
                <legend>Task {index + 1}</legend>
                {(
                  [
                    "title",
                    "description",
                    "due_date",
                    "status",
                    "completion_note",
                  ] as const
                ).map((field) => (
                  <label key={field}>
                    {field.replaceAll("_", " ")}
                    {field === "status" ? (
                      <select
                        value={task.status}
                        onChange={(e) =>
                          setTasks((current) =>
                            current.map((item, i) =>
                              i === index
                                ? { ...item, status: e.target.value }
                                : item,
                            ),
                          )
                        }
                      >
                        {["TODO", "IN_PROGRESS", "DONE"].map((value) => (
                          <option key={value}>{value}</option>
                        ))}
                      </select>
                    ) : (
                      <input
                        type={field === "due_date" ? "date" : "text"}
                        required={
                          field === "title" ||
                          (field === "completion_note" &&
                            task.status === "DONE")
                        }
                        maxLength={field === "title" ? 120 : 2000}
                        value={task[field] ?? ""}
                        onChange={(e) =>
                          setTasks((current) =>
                            current.map((item, i) =>
                              i === index
                                ? {
                                    ...item,
                                    [field]:
                                      field === "due_date"
                                        ? e.target.value || null
                                        : e.target.value,
                                  }
                                : item,
                            ),
                          )
                        }
                      />
                    )}
                  </label>
                ))}
                <button
                  type="button"
                  className="text-button"
                  onClick={() =>
                    setTasks((current) => current.filter((_, i) => i !== index))
                  }
                >
                  Remove task {index + 1}
                </button>
              </fieldset>
            ))}
            <button
              type="button"
              className="button button-secondary"
              disabled={tasks.length >= 20}
              onClick={() =>
                setTasks((current) => [
                  ...current,
                  {
                    title: "",
                    description: "",
                    due_date: null,
                    status: "TODO",
                    completion_note: "",
                  },
                ])
              }
            >
              Add checklist task
            </button>
          </fieldset>
          <button className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : "Save template configuration"}
          </button>
          {editing && (
            <button
              className="text-button"
              type="button"
              disabled={busy}
              onClick={resetEditor}
            >
              Cancel editing
            </button>
          )}
        </form>
      )}
      {notice && <StatusMessage tone="success">{notice}</StatusMessage>}
    </section>
  );
}

function ImportRowEditor({
  row,
  templates,
  onSave,
}: {
  row: ImportRow;
  templates: Template[];
  onSave: (body: object) => Promise<void>;
}) {
  const [values, setValues] = useState(row.values);
  const [excluded, setExcluded] = useState(row.excluded);
  const [busy, setBusy] = useState(false);
  return (
    <details>
      <summary>Correct or skip row {row.row_number}</summary>
      <form
        className="stack-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await onSave({
              company_name: values.company_name ?? "",
              contact_name: values.contact_name ?? "",
              contact_email: values.contact_email ?? "",
              industry: values.industry ?? "",
              requirements: values.requirements ?? "",
              notes: values.notes ?? "",
              preferred_language: values.preferred_language || "English",
              template_id: values.template_id || "standard",
              excluded,
              expected_revision: row.revision,
            });
          } finally {
            setBusy(false);
          }
        }}
      >
        {[
          "company_name",
          "contact_name",
          "contact_email",
          "industry",
          "requirements",
          "notes",
        ].map((key) => (
          <label key={key}>
            {key.replaceAll("_", " ")}
            <input
              maxLength={
                key === "contact_email"
                  ? 254
                  : ["notes", "requirements"].includes(key)
                    ? 2000
                    : 120
              }
              value={values[key] ?? ""}
              onChange={(e) => setValues({ ...values, [key]: e.target.value })}
            />
          </label>
        ))}
        <label>
          Preferred language
          <select
            value={values.preferred_language || "English"}
            onChange={(e) =>
              setValues({ ...values, preferred_language: e.target.value })
            }
          >
            {["English", "Tamil", "Hindi"].map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
        </label>
        <label>
          Template
          <select
            value={values.template_id || "standard"}
            onChange={(e) =>
              setValues({ ...values, template_id: e.target.value })
            }
          >
            {templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.definition.name}
              </option>
            ))}
          </select>
        </label>
        <label className="consent-row">
          <input
            type="checkbox"
            checked={excluded}
            onChange={(e) => setExcluded(e.target.checked)}
          />
          Skip this row
        </label>
        <button className="button button-secondary" disabled={busy}>
          {busy ? "Saving row…" : "Save preview correction"}
        </button>
      </form>
    </details>
  );
}

export function ImportsPanel({
  session,
  templates,
  onError,
}: {
  session: SessionInfo;
  templates: Template[];
  onError: (message: string) => void;
}) {
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [saved, setSaved] = useState<{ id: string; filename: string }[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [synthetic, setSynthetic] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [messageTone, setMessageTone] = useState<MessageTone>("info");
  if (session.role !== "operator")
    return (
      <p className="panel">
        CSV imports are available only to private operator accounts.
      </p>
    );
  async function action(operation: () => Promise<void>) {
    setBusy(true);
    onError("");
    setMessage("");
    setMessageTone("info");
    try {
      await operation();
    } catch (error) {
      onError(
        error instanceof Error ? error.message : "Import operation failed.",
      );
    } finally {
      setBusy(false);
    }
  }
  const load = async (id: string) => {
    setBatch(await workspaceGet(`/imports/${id}`, parseImport));
    setConsent(false);
    setSynthetic(false);
  };
  return (
    <section className="panel">
      <h2>Synthetic customer CSV intake</h2>
      <p>
        Up to 50 rows and 1 MiB. Validation does not call a model or create
        customers. Each selected row gets its own plan and independent approval.
      </p>
      <p>
        Required headers: <code>company_name,contact_name,contact_email</code>.
        Optional: industry, requirements, preferred_language, notes,
        template_id.
      </p>
      <details>
        <summary>Example CSV</summary>
        <pre className="workspace-pre">
          company_name,contact_name,contact_email,template_id{"\n"}Example
          Labs,Demo Operator,operator@example.test,standard
        </pre>
      </details>
      <form
        className="stack-form workspace-editor"
        onSubmit={(e) => {
          e.preventDefault();
          void action(async () => {
            if (!file) throw new Error("Select a CSV file.");
            if (file.size > 1_048_576)
              throw new Error("CSV must not exceed 1 MiB.");
            const content = new TextDecoder("utf-8", { fatal: true }).decode(
              await file.arrayBuffer(),
            );
            setBatch(
              await workspacePost(
                "/imports",
                {
                  filename: file.name,
                  content,
                  synthetic_confirmed: synthetic,
                },
                session.csrf_token,
                parseImport,
              ),
            );
            setConsent(false);
            setMessage("Preview saved. Review each row before planning.");
          });
        }}
      >
        <label htmlFor="customer-csv">CSV file</label>
        <input
          id="customer-csv"
          type="file"
          accept=".csv,text/csv"
          required
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setSynthetic(false);
            setConsent(false);
          }}
        />
        <label className="consent-row">
          <input
            type="checkbox"
            required
            checked={synthetic}
            onChange={(e) => setSynthetic(e.target.checked)}
          />
          All included file contents are fictional synthetic data.
        </label>
        <button className="button button-primary" disabled={busy || !synthetic}>
          Validate and save preview
        </button>
      </form>
      <button
        className="button button-secondary"
        disabled={busy}
        onClick={() =>
          void action(async () => {
            setSaved(
              await workspaceGet("/imports", (v) =>
                array(v, (item) => {
                  const r = record(item);
                  return { id: string(r.id), filename: string(r.filename) };
                }),
              ),
            );
          })
        }
      >
        Find my saved imports
      </button>
      {saved.length > 0 && (
        <ul>
          {saved.map((s) => (
            <li key={s.id}>
              <button
                className="text-button"
                disabled={busy}
                onClick={() => void action(() => load(s.id))}
              >
                {s.filename}
              </button>
            </li>
          ))}
        </ul>
      )}
      {message && <StatusMessage tone={messageTone}>{message}</StatusMessage>}
      {batch && (
        <>
          <h3>{batch.filename}</h3>
          <p>
            {batch.rows.filter((r) => r.run_id).length} planned ·{" "}
            {batch.rows.filter((r) => r.excluded).length} skipped ·{" "}
            {batch.rows.filter((r) => r.errors.length && !r.excluded).length}{" "}
            rows need attention
          </p>
          <label className="consent-row">
            <input
              type="checkbox"
              checked={synthetic}
              onChange={(e) => setSynthetic(e.target.checked)}
            />
            I have reviewed the preview and confirm its entries remain
            fictional.
          </label>
          <label className="consent-row">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            I explicitly confirm processing consent for each row I choose to
            plan.
          </label>
          <div className="workspace-import-rows">
            {batch.rows.map((row) => (
              <article
                key={`${row.id}-${row.revision}`}
                className="workspace-task"
              >
                <h3>
                  Row {row.row_number}:{" "}
                  {row.values.company_name || "Company missing"}
                </h3>
                <p>
                  {row.values.contact_name} · {row.values.contact_email}
                </p>
                <p>
                  {row.excluded
                    ? "Skipped"
                    : row.run_status
                      ? row.run_status.replaceAll("_", " ")
                      : row.errors.length
                        ? "Needs correction"
                        : "Ready for explicit planning"}
                </p>
                {row.errors.length > 0 && (
                  <ul className="field-warning">
                    {row.errors.map((error) => (
                      <li key={error}>{error}</li>
                    ))}
                  </ul>
                )}
                {row.run_id ? (
                  <>
                    <Link
                      className="button button-secondary"
                      href={`/?run=${row.run_id}`}
                    >
                      Open linked request
                    </Link>
                    {row.can_retry_planning && (
                      <button
                        className="button button-secondary"
                        disabled={
                          busy ||
                          !synthetic ||
                          !consent ||
                          !session.can_use_live
                        }
                        onClick={() =>
                          void action(async () => {
                            await workspacePost(
                              `/imports/${batch.id}/rows/${row.id}/plan`,
                              {
                                synthetic_confirmed: synthetic,
                                consent_confirmed: consent,
                                retry_planning: true,
                              },
                              session.csrf_token,
                              parseCreatedRun,
                            );
                            setBatch(
                              await workspaceGet(
                                `/imports/${batch.id}`,
                                parseImport,
                              ),
                            );
                            setMessage(
                              `Planning retry requested for row ${row.row_number}; inspect the same linked request.`,
                            );
                          })
                        }
                      >
                        Retry planning for this same request
                      </button>
                    )}
                  </>
                ) : (
                  <>
                    <ImportRowEditor
                      row={row}
                      templates={templates}
                      onSave={(body) =>
                        action(async () => {
                          setBatch(
                            await workspacePost(
                              `/imports/${batch.id}/rows/${row.id}`,
                              body,
                              session.csrf_token,
                              parseImport,
                            ),
                          );
                          setConsent(false);
                          setSynthetic(false);
                        })
                      }
                    />
                    <button
                      className="button button-primary"
                      disabled={
                        busy ||
                        row.excluded ||
                        row.errors.length > 0 ||
                        !synthetic ||
                        !consent ||
                        !session.can_use_live
                      }
                      onClick={() =>
                        void action(async () => {
                          const result = await workspacePost(
                            `/imports/${batch.id}/rows/${row.id}/plan`,
                            {
                              synthetic_confirmed: synthetic,
                              consent_confirmed: consent,
                            },
                            session.csrf_token,
                            parseCreatedRun,
                          );
                          setMessage(
                            `Row ${row.row_number}: ${result.status.replaceAll("_", " ")}. Review its linked request.`,
                          );
                          setMessageTone(runFeedbackTone(result.status));
                          setBatch(
                            await workspaceGet(
                              `/imports/${batch.id}`,
                              parseImport,
                            ),
                          );
                        })
                      }
                    >
                      {busy
                        ? "Working…"
                        : `Prepare plan for row ${row.row_number}`}
                    </button>
                  </>
                )}
              </article>
            ))}
          </div>
          <p>
            No batch model loop or bulk approval. A failed row does not change
            other row outcomes.
          </p>
        </>
      )}
    </section>
  );
}
