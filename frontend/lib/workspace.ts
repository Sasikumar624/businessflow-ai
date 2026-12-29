import { requestJson } from "./api";

export interface Profile {
  industry: string;
  requirements: string;
  preferred_language: string;
  notes: string;
}
export interface Task {
  id: string;
  title: string;
  description: string;
  due_date: string | null;
  status: string;
  completion_note: string;
  revision: number;
  overdue: boolean;
}
export interface Customer {
  archived?: boolean;
  id: string;
  company_name: string;
  contact_name: string;
  contact_email: string;
  created_at: string;
  revision: number;
  profile: Profile;
  open_tasks: number;
  completed_tasks: number;
  workflow_status: string;
  partial_completion: boolean;
}
export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
export interface WorkspaceRun {
  run_id: string;
  company_name: string;
  requester: string;
  status: string;
  mode: string;
  kind: string;
  created_at: string;
  plan_version: number | null;
  failure_code: string | null;
}
export interface Template {
  id: string;
  version: number;
  builtin: boolean;
  definition: {
    name: string;
    description: string;
    instructions: string;
    actions: string[];
    tasks: Omit<Task, "id" | "revision" | "overdue">[];
    expected_version: number;
  };
}
export interface ImportRow {
  id: string;
  row_number: number;
  revision: number;
  values: Record<string, string>;
  errors: string[];
  excluded: boolean;
  run_id: string | null;
  run_status: string | null;
  can_retry_planning: boolean;
}
export interface ImportBatch {
  id: string;
  filename: string;
  created_at: string;
  rows: ImportRow[];
}
export interface Draft {
  id: string;
  recipient: string;
  subject: string;
  body: string;
  status: string;
  run_id: string;
}
export interface Comparison {
  version: number;
  previous_version: number | null;
  hash: string;
  is_current: boolean;
  decision: string | null;
  reason: string | null;
  changes: { field: string; kind: string; before: unknown; after: unknown }[];
}

export function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("The service returned an invalid workspace response.");
  return value as Record<string, unknown>;
}
export function string(value: unknown): string {
  if (typeof value !== "string")
    throw new Error("Expected text in workspace response.");
  return value;
}
export function number(value: unknown): number {
  if (typeof value !== "number" || !Number.isFinite(value))
    throw new Error("Expected a workspace count.");
  return value;
}
function boolean(value: unknown): boolean {
  if (typeof value !== "boolean") throw new Error("Expected a workspace flag.");
  return value;
}
function nullable(value: unknown): string | null {
  return value === null ? null : string(value);
}
export function array<T>(value: unknown, parse: (item: unknown) => T): T[] {
  if (!Array.isArray(value)) throw new Error("Expected a workspace list.");
  return value.map(parse);
}
export function parseProfile(value: unknown): Profile {
  const r = record(value);
  return {
    industry: string(r.industry),
    requirements: string(r.requirements),
    preferred_language: string(r.preferred_language),
    notes: string(r.notes),
  };
}
export function parseTask(value: unknown): Task {
  const r = record(value);
  return {
    id: string(r.id),
    title: string(r.title),
    description: string(r.description),
    due_date: nullable(r.due_date),
    status: string(r.status),
    completion_note: string(r.completion_note),
    revision: number(r.revision),
    overdue: boolean(r.overdue),
  };
}
export function parseCustomer(value: unknown): Customer {
  const r = record(value);
  return {
    id: string(r.id),
    company_name: string(r.company_name),
    contact_name: string(r.contact_name),
    contact_email: string(r.contact_email),
    created_at: string(r.created_at),
    revision: number(r.revision),
    profile: parseProfile(r.profile),
    open_tasks: number(r.open_tasks),
    completed_tasks: number(r.completed_tasks),
    workflow_status: string(r.workflow_status),
    partial_completion: boolean(r.partial_completion),
    archived: boolean(r.archived),
  };
}
export function parseRun(value: unknown): WorkspaceRun {
  const r = record(value);
  return {
    run_id: string(r.run_id),
    company_name: string(r.company_name),
    requester: string(r.requester),
    status: string(r.status),
    mode: string(r.mode),
    kind: string(r.kind),
    created_at: string(r.created_at),
    plan_version: r.plan_version === null ? null : number(r.plan_version),
    failure_code: nullable(r.failure_code),
  };
}
export function parsePage<T>(
  value: unknown,
  parse: (item: unknown) => T,
): Page<T> {
  const r = record(value);
  return {
    items: array(r.items, parse),
    total: number(r.total),
    limit: number(r.limit),
    offset: number(r.offset),
  };
}
export function parseTemplate(value: unknown): Template {
  const r = record(value),
    d = record(r.definition);
  return {
    id: string(r.id),
    version: number(r.version),
    builtin: boolean(r.builtin),
    definition: {
      name: string(d.name),
      description: string(d.description),
      instructions: string(d.instructions),
      actions: array(d.actions, string),
      expected_version: number(d.expected_version),
      tasks: array(d.tasks, (v) => {
        const t = record(v);
        return {
          title: string(t.title),
          description: string(t.description),
          due_date: nullable(t.due_date),
          status: string(t.status),
          completion_note: string(t.completion_note),
        };
      }),
    },
  };
}
export function parseImport(value: unknown): ImportBatch {
  const r = record(value);
  return {
    id: string(r.id),
    filename: string(r.filename),
    created_at: string(r.created_at),
    rows: array(r.rows, (value) => {
      const row = record(value),
        values = record(row.values);
      return {
        id: string(row.id),
        row_number: number(row.row_number),
        revision: number(row.revision),
        values: Object.fromEntries(
          Object.entries(values).map(([k, v]) => [k, string(v)]),
        ),
        errors: array(row.errors, string),
        excluded: boolean(row.excluded),
        run_id: nullable(row.run_id),
        run_status: nullable(row.run_status),
        can_retry_planning: boolean(row.can_retry_planning),
      };
    }),
  };
}
export function parseComparison(value: unknown): Comparison {
  const r = record(value);
  return {
    version: number(r.version),
    previous_version:
      r.previous_version === null ? null : number(r.previous_version),
    hash: string(r.hash),
    is_current: boolean(r.is_current),
    decision: nullable(r.decision),
    reason: nullable(r.reason),
    changes: array(r.changes, (value) => {
      const c = record(value);
      return {
        field: string(c.field),
        kind: string(c.kind),
        before: c.before,
        after: c.after,
      };
    }),
  };
}
export const emptyProfile: Profile = {
  industry: "",
  requirements: "",
  preferred_language: "English",
  notes: "",
};
export async function workspaceGet<T>(
  path: string,
  parse: (value: unknown) => T,
): Promise<T> {
  return parse(
    await requestJson<unknown>(
      `/api/v1/workspace${path}`,
      (_v): _v is unknown => true,
    ),
  );
}
export async function workspacePost<T>(
  path: string,
  body: object,
  csrf: string,
  parse: (value: unknown) => T,
  method: "POST" | "PATCH" | "DELETE" = "POST",
): Promise<T> {
  return parse(
    await requestJson<unknown>(
      `/api/v1/workspace${path}`,
      (_v): _v is unknown => true,
      {
        method,
        headers: { "X-CSRF-Token": csrf },
        body: JSON.stringify(body),
      },
    ),
  );
}
export function parseCreatedRun(value: unknown): {
  run_id: string;
  status: string;
  failure_code: string | null;
  missing_fields: string[];
} {
  const r = record(value);
  return {
    run_id: string(r.run_id),
    status: string(r.status),
    failure_code: nullable(r.failure_code),
    missing_fields: array(r.missing_fields, string),
  };
}
