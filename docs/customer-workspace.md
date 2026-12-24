# Customer workspace

2026-12-24 source update: the working tree now includes saved-intake correction,
owner-bound intake submission identities, retained editors with stale-revision
protection, and complete template task editing. See the dated evidence in
[sprint](sprint.md). Rendered interaction acceptance remains incomplete.
The required application schema is still `0006_customer_workspace`; the owner-approved
hosted migration recorded on 2026-12-22 is historical schema evidence, not proof
that this working tree is deployed. The status paragraph below records the earlier review.

Status on 2026-12-22: local implementation and automated checks pass. Rendered
desktop/mobile acceptance, new live-model acceptance, remote CI, hosted migration and deployment remain
unverified. Local container verification passes.
D9.3 and the project release remain IN_PROGRESS.

## Implemented scope

| Feature | Behavior |
| --- | --- |
| Customer directory | Search company/contact/email; sort; filter workflow or task progress and UTC creation dates; 25-row pagination. |
| Customer record | Profile, requirements, industry, English/Tamil/Hindi preference, notes, tasks, saved drafts and related requests. |
| Persistent ownership | Private operators see their own records after signing in again. Original run attribution and legacy scopes remain intact. Independent private approvers can review private operator work. Demo sessions remain isolated. |
| Profile changes | A typed proposal includes the saved profile and expected revision. Independent approval is required before the MCP tool writes it. |
| Task management | Propose tasks, due dates, TODO/IN_PROGRESS/DONE status and completion notes. Approved updates increment revisions; stale changes fail. These tasks do not replace verified workflow milestones. |
| Approval work | Queue with status/type/mode/date filters, request age, version history, stored field comparison, rejection reason and linked onboarding follow-up. |
| Duplicate review | Match normalized email against the operator's customers across login scopes; flag CSV duplicates; reject duplicate creation again inside the approved transaction. No automatic merge. |
| CSV intake | UTF-8, maximum 1 MiB/50 rows; validate/correct/skip before planning. Explicitly plan each valid row once, then approve each exact plan separately. |
| Templates | Three read-only built-ins and private versioned templates for actions, bounded instructions and initial checklist tasks. Each request snapshots its template version. |
| Overview | Customers, completed onboarding, waiting/missing-input/failed requests, open/overdue tasks and recent activity. Profile/task changes are not counted as completed onboarding. |

The existing saved-plan/draft button also permits read-only completed-plan access.
The dashboard has responsive layout rules, labels, keyboard focus styles, status
messages and bounded table scrolling. Automated checks do not establish full
accessibility compliance or visual acceptance.

## Use the workspace

1. Sign in on `/` as a private operator, then open **Customer workspace**.
2. In **Requests**, choose a template and enter fictional customer details. Use an
   email ending in `.test`, then confirm synthetic data and processing consent.
   Custom intake requires a server-enabled private live session; replay stays
   visibly labelled and uses the existing saved examples.
3. Prepare the proposal and open its exact plan. No customer, CRM, outbox or task
   business record is written during planning.
4. Have a separate authorized approver sign in and open **Approvals** or the
   request's `/?run=<id>` URL. Review the exact version, fingerprint, actions,
   profile/task snapshot and draft. Approve and resume, or reject with a reason.
   A stale version cannot be approved. Signing out an operator no longer removes
   the account's durable ownership; disabled accounts still block execution.
5. Check the report's verification and actual effects. Open **Customers** to find
   the saved customer. Its tabs show the profile, tasks, drafts and related work.
   A partially executed workflow is displayed as partial rather than complete.
6. To update a profile or task, submit a change proposal. The saved values stay
   unchanged until independent exact-plan approval. These proposals are labelled
   human-authored and make no LLM call.
7. Rejected onboarding can start a linked follow-up with fresh consent. Rejection
   remains terminal for the original request. Rejected profile/task proposals can
   be replaced by proposing a new change from the saved customer record.

Email remains **draft only**. There is no SMTP integration, real CRM connection,
automatic email sending, merge, bulk approval or automatic bulk inference.

Refresh and filters retain unsent editor values. Navigation/discard asks before
discarding them; changing customer creates a separate editor. A changed saved
revision blocks an older profile/task edit until it is discarded and reviewed again.
For intake, retry unchanged content with its existing submission identity after
an uncertain response. Use **Start a deliberately new request** for a new identity.
Only the identifier is retained in session storage; entered customer values are not.
Legacy API callers must send `submission_id` themselves to obtain retry deduplication.

For an eligible live Needs information request, open its report to load saved
intake and correction. Contact/instruction changes preserve the original template,
profile, checklist and actions and require fresh synthetic/consent confirmation.
Rejected requests stay terminal. A partially executed request must use authorized
recovery rather than correction. A verified customer step can coexist with a failed
CRM step; Unknown means the available evidence does not establish the effect.

## CSV procedure

Use **Imports** to upload a synthetic CSV. Required columns are `company_name`,
`contact_name`, `contact_email`; optional columns are `industry`, `requirements`,
`preferred_language`, `notes`, `template_id`. Optional blank language/template
values default to English/standard. A custom template ID must belong to you.

```csv
company_name,contact_name,contact_email,industry,preferred_language,template_id
Example Bricks,Demo Contact,contact@example-bricks.test,Manufacturing,English,standard
```

Validation stores bounded staging data and calls no model. Review row errors,
duplicates and template selection; correct or exclude rows. Planning requires
fresh explicit synthetic/consent confirmation and the existing private-live
quota gates. Select individual valid rows deliberately. The row's linked request
is committed before inference; repeating the action returns that request rather
than creating another. Explicit retries are restricted to queued or failed
planning stages. They never retry executed business effects automatically.

Storage is bounded to 20 imports and 200 saved template versions per operator;
templates have at most 20 initial tasks, customers at most 200 tasks. The existing
model quota limits remain in force; larger workspace prompts reserve more tokens
before inference and fail closed when the allowance cannot cover them.

## Architecture and authorization

The static Next.js `/workspace` route uses strict runtime response parsers and
same-origin authenticated APIs under `/api/v1/workspace`. HTTP wrappers handle
authentication, role checks, CSRF and contracts; services handle queries and
proposal orchestration. PostgreSQL remains the source of truth; LangGraph retains
its durable approval interrupt and execution flow.

The MCP allowlist now contains five typed tools: `create_customer`, `upsert_crm`,
`draft_welcome_email`, `update_customer_profile`, `apply_onboarding_task`. The last
two execute deterministic human-authored proposals. Every effect still checks
the exact stored plan, independent approval, claim/fencing and arguments inside
the write transaction. The model cannot write SQL, approve, send email or select
arbitrary tools. Profile/task revisions and receipts support later verification
without incorrectly invalidating an earlier approved version.

Existing requests omit absent workspace/change fields from canonical serialization
to retain their hashes. New private logins use account scope; old sessions and
customer scopes are neither rewritten nor transferred to other accounts. Current
authentication is always required even when historical attribution is retained.

## Migration and rollout

`0006_customer_workspace` follows `0005_execution_audit`. It adds customer profile
and revision, optional approval reason, and four tables: `onboarding_tasks`,
`onboarding_templates`, `customer_imports`, `customer_import_rows`. Existing
customers receive an empty profile and revision 1; no business records are
invented. The frozen migration uses explicit SQLAlchemy definitions.

Only the isolated test database and task-created disposable local container
databases were migrated in this work. **The existing hosted
database has not been migrated.** Do not start the new app against that target or
allow an automatic deployment until the exact rollout is approved. Startup
requires the new schema revision. Checkpoint setup is separate and must use the
same explicitly approved target.

For an already configured, independently verified loopback development target,
run from `backend` after selecting `DATABASE_TARGET=local`:

```powershell
.venv/Scripts/python.exe -m alembic upgrade head
```

This command is a procedure, not evidence that your local runtime target has been
migrated. Never use it to infer permission to mutate the hosted target. Review
`.env.example`, [deployment.md](deployment.md) and
[hosting-handoff.md](hosting-handoff.md) before any rollout.

Before a hosted release: complete rendered desktop/mobile/keyboard acceptance;
retain or repeat the passing container smoke checks for the exact reviewed SHA;
review the exact diff; obtain commit/push authorization; observe passing CI for
that SHA; confirm unchanged Free plans; separately approve the named hosted
migration and deployment. Verify readiness and the synthetic operator/approver
flow afterward. No billing or paid fallback is permitted. Do not downgrade a
database containing workspace data without a separately approved recovery plan.

## Observed verification

From `backend`, with replay/live-off/empty-key environment:

- `.venv/Scripts/python.exe -m pytest -o addopts= -q -p no:cacheprovider --tb=short`
  passed **129 tests in 79.38 seconds**, with the existing FastAPI/OpenTelemetry
  deprecation warning. Permission was required for MCP pipes and temporary-schema
  subprocesses. Tests used guarded isolated PostgreSQL and fake/replay inference.
- Ruff lint passed; Ruff format check passed **99 files**.
- `mypy --platform linux app run_api.py ../scripts` passed **64 source files**.

From `frontend`, `npm.cmd run lint`, `typecheck`, `format:check` and the
permission-approved `build` passed. Static export includes `/`, `/_not-found`,
`/workspace`. The migration tests cover empty and legacy disposable schemas,
preservation of a legacy customer and repeated upgrades.

An early full run failed a quota-reservation test double after the new parameter
was added; its contract was corrected. A concurrent legacy-scope test then exposed
an ambiguous session-to-owner lookup; restricting it to operator attribution
fixed the duplicate race. Both tests pass in the final suite.

Native Chrome inventory succeeded, but state capture returned `unknown or expired
node_repl continuation` twice, including after reset. No preview navigation or
visual/keyboard acceptance succeeded. The read-only labelled preview process was
stopped. No live inference, hosted mutation, email, deployment, push or commit was
performed. This evidence does not mark the release complete.


The packaged-runtime smoke initially returned 404 for `/workspace`: Next emits
`workspace.html`, while StaticFiles resolves only directory indexes automatically.
An explicit known-route mapping and regression assertions fixed it. The permanent
container smoke script now checks the workspace, its query reload, all exported
assets and unauthorized workspace access.

Final `docker build --tag businessflow-ai:workspace-local .` passed, manifest
list `sha256:3a1395ae4d72208087b12b0be79d9ea3fd0d189f643a7014f68bfa64e5c4f288`.
A disposable PostgreSQL 17 and app container used synthetic credentials, local-only
migration/checkpoint setup, replay/live-off, a 512 MiB app limit and 0.5 CPU cap.
Health/readiness/root/workspace/query reload/OpenAPI and assets returned 200;
anonymous private APIs returned 401, unknown API 404. The runtime reported UID
10001, no build tools or project environment files. Real MCP discovery returned
exactly the five allowlisted tools with zero invocations. `alembic check` reported
no new upgrade operations; `pip check` reported no broken requirements. Final
customer/CRM/draft/task counts were 0/0/0/0. Only the task-created containers were
stopped; the local image/cache remain. These HTTP/package checks do not establish
rendered UI acceptance or new live-model correctness.
