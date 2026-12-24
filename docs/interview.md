# Explaining BusinessFlow AI

This is a synthetic customer-onboarding portfolio MVP. Staff submit a request,
deterministic code validates a proposed plan, an independent human approves the
exact saved version, private MCP tools apply authorized sandbox changes, and code
verifies actual records before reporting success. Email is draft only.

## Why these components?

- **LangGraph:** persists the planning cursor and approval interrupt in PostgreSQL.
  Durable state supports inspection and controlled resumption after interruption.
- **MCP:** provides a real private stdio protocol boundary. Protocol transport is
  not authorization; every write transaction still checks plan, approval and claim.
- **Groq and replay:** private live planning has bounded attempts and atomic free
  quota reservation. Labelled replay makes deterministic offline checks possible.
  Replay success is not evidence of live model quality.
- **PostgreSQL:** supplies transactional effects plus receipts, unique constraints,
  row locks and fenced execution claims. SQLite cannot establish these PostgreSQL guarantees.
- **Static frontend and modular monolith:** keep deployment and operational
  complexity bounded. No queue, real CRM, vector database or autonomous tool selection is required.

## What prevents unsafe or repeated actions?

The model emits a strict proposal. Code validates action names, arguments, order,
explicit consent and duplicates. Approval binds the canonical request and ordered
plan to a version and SHA-256 digest. Server roles and ownership are checked again
at execution and inside MCP transactions. A model cannot grant itself approval.

The receipt key is stable for a run/version/step. Its effect and receipt commit
together. A timeout can occur after commit, so recovery checks for a receipt
before retrying. A fencing counter prevents a stale worker from writing after a
new executor takes over. This demonstrates idempotent transactional sandbox
effects, not universal exactly-once execution across external services.

Workspace intake now reserves one owner-bound request per supplied submission
identity before inference. Concurrent reservations share that request; different
content with the same identity conflicts. This is separate from effect idempotency.

## A real bug and its regression

The review found that each step inherited whole-run verification. If customer
creation committed and CRM then failed, the earlier customer could appear failed.
The verifier now checks each receipt/target independently and keeps overall
completion separate. The isolated regression uses a real MCP customer commit,
injects CRM denial, inspects the partial report, then recovers and verifies exactly
one customer, one CRM row and one draft. Another check alters a synthetic target
inside a rolled-back test transaction and confirms it is no longer counted as verified.

The template editor had a second preservation bug: it reconstructed task objects
from titles. Handler checks now prove an unrelated rename retains description,
due date, status and completion note, and that save/cancel reset the full editor.

## What has actually been measured?

The 2026-12-24 review batch passed 165 backend tests on the guarded isolated
PostgreSQL target, seven offline frontend contract groups, lint/format/types, static
export and local image build. See [sprint](sprint.md) for exact commands, failures,
warning and limitations. These checks are not all rendered acceptance or deployed
revision evidence. Historical live evaluation belongs to [its recorded cohort](evaluation.md),
not to this review batch. No new live model calls or ROI measurements were made.

## What remains?

The [review plan](project-review-and-improvement-plan.md) remains incomplete.
Consolidated navigation, richer review/history, queue refresh, completion semantics,
accessibility acceptance, efficiency measurements and current release evidence
still have open tickets. Email sending and future account recovery remain deferred
design/scope work. Explain these limits directly rather than claiming production
readiness, accessibility conformance, real CRM integration or business savings.
