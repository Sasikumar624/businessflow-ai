# BusinessFlow AI architecture

Source baseline: `a7e4f6c` plus the uncommitted review changes recorded on
2026-12-24. This describes source behavior; it is not deployment or release evidence.
See [sprint evidence](sprint.md) and the [remaining review backlog](project-review-and-improvement-plan.md).

## Components and authority

```mermaid
flowchart LR
    UI[Next.js static dashboard] --> API[FastAPI authentication and typed routes]
    API --> Services[Deterministic services and policy]
    Services --> Graph[LangGraph durable planning and approval interrupt]
    Graph --> Planner[Private quota-bound Groq or labelled replay]
    Services --> Executor[Ordered fenced executor]
    Executor --> MCP[Private MCP stdio process]
    MCP --> DB[(Scoped PostgreSQL business rows and atomic receipts)]
    Graph --> Checkpoints[(PostgreSQL checkpoints)]
    Services --> Verify[Deterministic per-effect verification]
    DB --> Verify
    Verify --> UI
```

The modular monolith owns orchestration. The planner proposes typed data; it cannot
choose arbitrary tools, execute SQL, approve a request, grant roles or send email.
The browser displays server permissions and evidence; it is never an authorization boundary.
Only synthetic data is supported. Public replay uses two packaged fixtures and
does not silently substitute for live inference. Private live calls reserve quota
before every bounded attempt. No paid fallback is configured.

## Request lifecycle

`QUEUED → PLANNING → WAITING_APPROVAL → EXECUTING → COMPLETED` is the happy path.
Incomplete or conflicting intake needs clarification. Rejection is terminal.
Failures retain their stage and partial effects. Run rows are authoritative for
business status; checkpoints hold the orchestration cursor.

`services/runs.py` locks pre-execution transitions, increments the version and
releases the transaction before inference. Successful planning persists a
canonical SHA-256 digest binding the request, consent, ordered plan, run and version.
An independent authorized approver must echo the exact version and digest.
Roles come from stored accounts; an operator cannot self-assign approval rights.

Saved clarification reads authorize the run before checkpoint access, check its
owner/scope/version, and expose typed missing fields and failure information.
Correction uses fresh consent and a locked expected-version check. It preserves
the original workspace/template/action snapshot. It cannot replan partial execution.

Ordinary workspace intake can supply a submission UUID. Its durable request UUID
is derived within the authenticated owner's namespace. A PostgreSQL conflict-safe
insert reserves one run and sanitized payload digest in the same transaction;
the initial version check prevents concurrent retries from starting another plan.
Reusing the identity with different content returns a conflict. Legacy callers
omitting the identity receive a fresh identity and do not gain retry deduplication.
Only this non-secret identifier is retained in browser session storage.

## Effects and recovery

The executor obtains a database lease with a monotonically increasing fence. Each
MCP transaction independently checks the stored approval, exact arguments, scope,
dependencies and current claim. Business mutation and receipt commit together.
Receipt uniqueness binds `(run_id, plan_version, step_id)` and the argument digest.
Repeated authorized calls reuse the receipt; conflicting arguments fail.

The five bounded tools create a customer, upsert a sandbox CRM record, save a
welcome draft, update a profile, or apply a checklist change. Profile/task edits
also require exact-plan approval and revision checks. Outbox status stays DRAFT;
there is no delivery integration.

The deterministic verifier compares each receipt with its expected target and
arguments independently. A later CRM failure does not hide verified customer
creation. Whole-run completion still requires every expected effect to match.
An expired started attempt or timeout without verified evidence is Unknown, not
proof of rollback. Recovery rechecks authorization/claims and reuses committed
receipts before continuing. There is no automatic rollback, deletion or replan
of partial effects, and no cross-system exactly-once claim.

## Trust boundaries and limits

- Opaque sessions, role/ownership checks, CSRF and exact-origin validation protect APIs.
- Typed schemas and deterministic semantics constrain untrusted user/model text.
- Scoped uniqueness, transactions, leases, fencing and receipts protect effects.
- Sanitized telemetry allowlists five tool names and excludes payloads and credentials.
- The runtime image serves static frontend and one API worker; PostgreSQL remains external.
- Application schema requirement remains `0006_customer_workspace`; this batch adds no migration.

The [hosting handoff](hosting-handoff.md) separates historical hosted observations
from the current working tree. Rendered accessibility, current deployment parity,
remote CI and remaining review tickets are open gates. Automated tests do not
establish production readiness, accessibility conformance or measured business ROI.
