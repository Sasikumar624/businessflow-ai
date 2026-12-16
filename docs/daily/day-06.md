# Day 06 — Execution reliability and recovery

Status: IN_PROGRESS  
Date: 2026-12-16  
Tickets completed: D6.1, D6.2, D6.3; D6.4 local container portion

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

D6.4 is still blocked. A free Neon PostgreSQL project was created in Singapore, and a Render web service is live on the $0 Free plan in Singapore at `https://businessflow-ai-qmp9.onrender.com`. The first deploy failed because GitHub `main` lacked the local Day 6 Dockerfile; after commit `909378d` was pushed, the automatic deploy succeeded. Render has `APP_ENV=production`, `LLM_MODE=replay`, `DATABASE_TARGET=hosted`, and `DATABASE_URL`. The configured URL points to a loopback local PostgreSQL host, so the Render service cannot reach it. Hosted `/health` returned `healthy`; `/ready` returned HTTP 503, and runtime logs record `Database readiness check failed: OperationalError`. No Alembic upgrade output appeared in the latest runtime logs. Replace the URL with the Neon direct connection string, then run the hosted migration and verify DB/MCP. No billing setting changed.

To support the required hosted schema setup, `DATABASE_TARGET=hosted` now explicitly permits TLS-protected Neon hosts only. Alembic takes a PostgreSQL transaction-level advisory lock during hosted upgrades. Local and isolated test targets retain their existing guards. This path passed Ruff and mypy; the hosted migration itself has not run.

## Interview preparation

- **How does a fence stop a stale worker?** Every claim takeover increments a monotonic counter; each MCP write checks the counter and owner-token hash inside its transaction.
- **How are tool effects made idempotent?** A unique run/version/step receipt and effect row commit in the same PostgreSQL transaction; a retry returns the matching saved receipt.
- **What happens after a crash?** An authorized request takes over an expired lease, reconciles started attempts, skips steps with valid receipts, and continues the same immutable plan.
- **When is a run complete?** Only after deterministic code finds all expected receipts and confirms each referenced customer, CRM row, and draft matches the approved arguments.

## Day exit gate and next step

D6.1–D6.3 and the local container build/health check are verified. The hosted smoke portion of D6.4 remains blocked because Render cannot connect to the configured `DATABASE_URL` and the startup migration has not run. Correct the Neon URL/SSL settings and Render Docker command, then verify DB readiness, MCP subprocess, and host memory. Day 6 stays **IN_PROGRESS** while a gate is blocked. Stop before Day 7. Commit: `909378d feat: add reliable execution and crash recovery`.
