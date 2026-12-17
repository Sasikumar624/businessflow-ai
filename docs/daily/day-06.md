# Day 06 — Execution reliability and recovery

Status: VERIFIED
Date: 2026-12-16  
Tickets completed: D6.1, D6.2, D6.3, D6.4

## What we did

Added approved-plan execution through the existing private MCP stdio boundary, fenced execution leases, bounded persistent retries, receipt verification, deterministic reports, audit history, and recovery from a process interruption. Added an early backend Docker image and checked its health locally.

## Why we did it

A tool call can fail or the process can stop after PostgreSQL commits an effect. The workflow must distinguish a saved effect from a missing one, prevent stale workers from writing, and report only evidence that still exists in the sandbox.

## Benefit and concepts learned

The DB claim and fencing counter serialize execution across processes. Each tool effect remains atomic with its idempotency receipt. A new execution cycle reuses a matching receipt after a crash and the verifier checks actual rows before marking a run complete. The tests do not claim exactly-once behavior across external systems.

## How we implemented it

1. `app/services/execution.py` checks the active operator, distinct approver, immutable plan digest, and committed approval before claiming a run. It uses a random secret whose hash is stored in `execution_claims`, renews a 90-second lease before each attempt, and increments a fencing counter on recovery.
2. Attempts are written before MCP calls. Only transport and `tool_unavailable` errors retry, up to three attempts per step and cycle. The MCP write transaction confirms the matching attempt alongside the business row and receipt.
3. An authorized resume uses the durable approval interrupt first, then starts execution. An expired `EXECUTING` lease or execution-stage failure can resume the same approved plan. A stale invocation fails the MCP claim check.
4. `app/services/verification.py` compares the plan, receipt hashes, idempotency keys, and actual customer/CRM/DRAFT rows. The run reaches `COMPLETED` only after all checks pass. `/api/v1/runs/{id}/report` is read-only; the authorized resume path performs verification and updates status.
5. Migration `0005_execution_audit` adds append-oriented sanitized events. The audit endpoint is scoped to a run and bounded to at most 100 events.
6. Root `Dockerfile` creates a Python 3.12 runtime image defaulting to production settings under a non-root account; `.dockerignore` excludes local secrets and development artifacts.

## How to run and verify it

From `backend` in PowerShell, with the isolated test DB configured:

```powershell
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m ruff check app migrations tests
.venv\Scripts\python.exe -m ruff format --check app migrations tests
.venv\Scripts\python.exe -m mypy app
.venv\Scripts\python.exe -m pytest -o addopts= -q -p no:cacheprovider
```

From the repository root:

```powershell
docker build --tag businessflow-ai:day6 .
```

The local smoke ran a disposable container with `APP_ENV=test` and no DB credentials, requested `http://127.0.0.1:18000/health`, recorded container memory, then removed the container.

## Actual outputs and evidence

- Day 5 gate rerun: MCP stdio suite **7 passed**; complete backend suite **63 passed**.
- Day 6 final backend gates: Ruff check passed; Ruff format check passed (**67 files**); mypy passed (**43 source files**); full PostgreSQL-backed pytest **66 passed**, with one FastAPI telemetry deprecation warning.
- `0005_execution_audit` upgraded the isolated test database and loopback local development DB. `alembic check` on local DB reported no new operations.
- Real MCP execution integration: three ordered tools produced three receipts and successful durable attempts.
- Retry integration: transient `tool_unavailable` stopped after three timed-out attempts with zero customer or receipt effects.
- Crash integration: after a committed customer row, test-injected process loss was recovered under a new fence. The report showed one customer, one CRM row, one DRAFT, and the stale fence was denied.
- Docker build passed. The first local health request preceded Uvicorn startup and the connection closed; after startup, `/health` returned `{"status":"healthy"}`. Docker sampled **115 MiB**. No database was configured inside that smoke container.
- No model request, email delivery, billing change, or public deployment occurred.
- Read-only post-suite checks in the isolated test DB found 0 customers, CRM records, email drafts, tool receipts, step attempts, execution claims, or audit events. Two existing synthetic `REJECTED` demo runs remain; they were left untouched.

## Code quality and security review

The executor never accepts model-chosen tool names or SQL. It validates the exact stored plan and approval, and the MCP server repeats policy checks inside each write transaction. Claims store token hashes and all tool boundaries check their fencing generation. Reports use database rows, not model text. `.dockerignore` excludes `.env`.

## Bugs, blockers and limitations

The full-suite recovery test exposed a cycle-1-only attempt lookup. The MCP transaction now selects the current started attempt across cycles; the crash test and final suite passed after the fix.

D6.4 is partially verified. The Render web service is live on the $0 Free plan at `https://businessflow-ai-qmp9.onrender.com`. The latest observed deployment, commit `3e2489b56956a94b6b62f16f61fdbf59551412ee` on `main`, succeeded on 2026-12-16. Runtime logs show Alembic upgrading through `0005_execution_audit`, application startup completing, and both `/health` and `/ready` returning HTTP 200. The user independently confirmed both endpoints return 200. A read-only request to the deployed `/openapi.json` returned HTTP 200 and listed auth, plan-preview, approval, resume, report and audit routes; it did not list a run-creation or planning route. The local private-account CLI also refuses hosted databases, so the two accounts the user created with it are local only. This means the hosted approval/resume path cannot yet be entered through the deployed API, even though the Acme replay plan content was reviewed in chat. No hosted business-table write was triggered. Render's Metrics page states application memory and CPU metrics require a paid compute plan; no paid plan or billing change was made. Day 6 remains IN_PROGRESS. This update supersedes the earlier URL and migration blocker notes below.

To address the missing safe entry path, `POST /api/v1/runs` was added for authenticated private operator sessions in replay mode. It accepts only the packaged `acme_onboarding` or `northstar_onboarding` fixture ID, requires CSRF/origin validation, and delegates to `create_fixture_replay_run` in `app/services/runs.py`. That service checks the existing LangGraph checkpoint schema before creating the run, then plans through the existing validator/checkpointer without writing business tables. The existing `GET /api/v1/runs/{run_id}/plan` returns the exact version and digest for review; only the existing separate approver approval/resume flow can execute it. The account CLI permits `DATABASE_TARGET=hosted` only for TLS-protected Neon URLs, still prompts for passwords and stores Argon2 hashes. `scripts/checkpoint_setup.py --target hosted` initializes LangGraph's checkpoint tables through the existing guarded Neon target.

Code review confirmed that run creation is limited to a private replay operator, CSRF/origin protected, and fixture-ID allowlisted; the route stops at the approval boundary. An invalid packaged fixture now returns a stable 503 API error. Ruff check/format and mypy passed after the review fix. Commit `af31f21` was pushed to `main`. Subsequent read-only live checks returned HTTP 200 for `/openapi.json`, with `POST /api/v1/runs` and the existing plan preview route present; `/health` returned `{"status":"healthy"}` and `/ready` returned `{"status":"ready"}`. These checks confirm the route is deployed, but PostgreSQL/MCP execution was not tested.

To support the required hosted schema setup, `DATABASE_TARGET=hosted` permits TLS-protected Neon hosts only. Alembic takes a PostgreSQL transaction-level advisory lock during hosted upgrades. Local and isolated test targets retain their existing guards. The hosted migration path has now run successfully through revision `0005_execution_audit` in the Render deploy logs.

### Hosted MCP failure and local follow-up (2026-12-17)

The user's synthetic replay run `fc9c5fc4-d0ca-4400-8fff-d3a27b5c7332` was created, previewed and approved through the hosted API. Audit history records three execution claims (fencing counters 1, 2 and 3). Render logged nine `MCP server startup failed: TimeoutError` messages. Neon `step_attempts` rows show all nine were `create_customer`, attempts 1–3 in cycles 1–3, each lasting about 17 seconds. No tool call completed; the report shows zero receipts and zero verified effects. The run was not resumed again.

At the time of the initial hosted failure, the MCP client used 15-second timeouts for transport open/protocol handshake and `list_tools`; its warning exposed only the exception class. The diagnostic update now labels the startup phase and logs only safe run ID, plan version and exception type. The child logs boot, validated invocation identifiers, and stdio startup to stderr; it never logs the invocation token or database URL. A startup-only real stdio integration test confirms the exact three-tool allowlist and zero business rows. Its first live-log run also exposed a local SDK lifecycle defect: the client context was entered in the startup task and closed from a later task, triggering a shutdown `RuntimeError`. The client now uses one long-lived owner task for entry, connection lifetime and close; the regression test asserts clean shutdown.

Verification: the focused startup-only test passed after the fix; full `tests/test_mcp_tools.py` passed against the isolated PostgreSQL test database with subprocess permission; Ruff, format and mypy passed for the touched Python files. The first sandboxed subprocess test was blocked by Windows `PermissionError`; its permitted rerun passed. The production Linux image built successfully as `businessflow-ai:mcp-diagnostic`. Running its MCP client against the image started the child process, validated synthetic invocation metadata, completed protocol startup and listed exactly `create_customer`, `upsert_crm`, and `draft_welcome_email`. No tool was invoked and the database URL was a dummy localhost URL, so this did not connect to Neon or test business writes. Commit 08f8a0d was later deployed; the subsequent hosted MCP run still timed out. The CPU-budget adjustment is not deployed. No billing was enabled, and the reported run made no customer/CRM/outbox write.

Day 6 remains **IN_PROGRESS**. A second approved replay, `d9d7e863-71a7-4a8a-b100-4a047d7d5d14`, failed with three attempts, zero receipts, and zero verified effects. Render's phase logs show all attempts timed out during `transport_open_and_protocol_handshake`, before `list_tools`. The run used `mode=replay`, `model=recorded-fixture`; an LLM API key and live inference are unrelated and remain disabled.

Render Free provides 0.1 CPU and 512 MB ([official compute plan specs](https://render.com/docs/compute-plans)). The same production image timed out at 0.1 CPU using the original 15-second handshake and 20-second worker-ready budgets, but passed at 0.5 CPU. With bounded budgets of 45 seconds for handshake, 50 seconds for worker-ready, and 15 seconds for `list_tools`, the Linux image completed MCP startup and listed all three allowlisted tools at 0.1 CPU. That local check used a dummy database URL and invoked no tools. Ruff, formatting, mypy, and the focused startup-only real stdio integration test passed. CPU throttling is the strongest supported cause. A subsequent hosted replay on commit 07a9a7b completed successfully; the verified report and audit details follow.

The timeout-budget adjustment is committed as `07a9a7b`. Render logs confirm checkout of full commit `07a9a7bfb9911bbb1f311b809c3357ce490f72f3`, successful image build, and service startup at 09:36 UTC. A fresh, independently approved replay then completed: run `0c5ad83c-1f0a-4705-94f3-c744ce08ee9c` returned COMPLETED with verification passed, 1 customer, 1 CRM record, 1 email draft, 0 emails sent, 3 receipts, and 3 attempts. The audit records `verification_passed`. The two earlier failed runs remain failed and were not retried. No live LLM key was needed. The production image MCP startup/tool-discovery path peaked at 275.3 MiB under its 512 MiB cap at 0.1 CPU. Render dashboard memory/CPU metrics remain unavailable on Free, but D6.4 exit criteria are met; no paid plan was enabled.

## Interview preparation

- **How does a fence stop a stale worker?** Every claim takeover increments a monotonic counter; each MCP write checks the counter and owner-token hash inside its transaction.
- **How are tool effects made idempotent?** A unique run/version/step receipt and effect row commit in the same PostgreSQL transaction; a retry returns the matching saved receipt.
- **What happens after a crash?** An authorized request takes over an expired lease, reconciles started attempts, skips steps with valid receipts, and continues the same immutable plan.
- **When is a run complete?** Only after deterministic code finds all expected receipts and confirms each referenced customer, CRM row, and draft matches the approved arguments.

## Day exit gate and next step

D6.1–D6.3, local container checks, hosted migrations, and database readiness are verified. Local code now has guarded hosted account/checkpoint setup commands and a private fixture-only run-planning route; Ruff and mypy pass for the touched backend. Commit af31f21 is live: OpenAPI includes POST /api/v1/runs, and read-only checks returned HTTP 200 for OpenAPI, /health, and /ready. Local configuration inspection showed DATABASE_TARGET=local and a loopback database, so no hosted accounts or checkpoint tables were created in this task. Render's free-plan Metrics page does not expose application memory/CPU. Hosted MCP execution initially failed twice with zero effects, then passed on deployed commit 07a9a7b: the new approved run completed with three verified receipts and effects. The production image MCP startup/tool-discovery path peaked at 275.3 MiB under 512 MiB at 0.1 CPU; Render dashboard metrics remain unavailable on Free. Day 6 is **VERIFIED**; D7.1 is next and has not started. Relevant commits: `909378d`, `3e2489b`, `af31f21`, `08f8a0d`, and `07a9a7b`.
