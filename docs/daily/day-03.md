# Day 03 — LangGraph orchestration

Status: VERIFIED
Date: 2026-12-16
Tickets completed: D3.1, D3.2, D3.3

## What we did

- Added `backend/app/agent/state.py` and `graph.py` for serializable run state and explicit prepare, plan, and validate nodes. Valid plans stop at `WAITING_APPROVAL`; incomplete requests stop at `NEEDS_INPUT`; safe planner and policy errors stop at `FAILED`.
- Added PostgreSQL checkpointer lifecycle and stable run UUID thread IDs in `backend/app/agent/checkpoints.py`. The graph stores a canonical SHA-256 plan hash bound to run, version, normalized request/consent, and ordered plan.
- Added `scripts/checkpoint_setup.py`; it requires `--target test` or `--target local`. The settings guard requires an isolated test DB or loopback local DB.
- Expanded `backend/app/services/runs.py` with locked pre-execution version transitions, correction/replan, and checkpoint reads authorized against active session and run ownership before the saver is accessed.
- Added graph, PostgreSQL service, and separate-process persistence coverage in `backend/tests/`.

## Why we did it

The planner needs explicit routing and saved state so a run can be corrected and recovered without trusting old plan data or exposing another session's checkpoint. Planning ends before approval or business effects; human approval and tool execution remain later milestones.

## Benefit and concepts learned

The run UUID is the stable LangGraph thread ID. The `runs` table remains the authoritative status/version record, while PostgreSQL checkpoints store the orchestration cursor and plan metadata. A replan clears derived state, increments the version, and generates a new digest. Database row locks prevent two planning requests from claiming the same run version at once.

## How we implemented it

1. `prepare` validates explicit intake, extracts only supported natural-language fields, checks consent/completeness, and calls the injected scoped duplicate lookup.
2. `plan` calls the injected, server-selected provider operation. It rejects a mode mismatch and records sanitized planner metadata.
3. `validate` applies deterministic semantic policy and hashes the canonical run/version/request/plan payload.
4. `plan_or_replan_run` authorizes and locks the run, commits `PLANNING` and a new version, then invokes the graph outside the state-transition transaction. It commits the final run status and failure metadata afterward.
5. `read_run_checkpoint` verifies the active session and run association before querying the graph saver, then verifies owner, scope, and version in the restored state.

No graph node performs business-table writes or executes MCP tools. Approval is not implemented yet.

## How to run and verify it

From repository root, initialize only the isolated test checkpoint schema:

```powershell
backend\.venv\Scripts\python.exe scripts\checkpoint_setup.py --target test
```

From `backend`, run the complete backend checks:

```powershell
.venv\Scripts\python.exe -m ruff check app migrations run_api.py tests ..\scripts\checkpoint_setup.py
.venv\Scripts\python.exe -m ruff format --check app migrations run_api.py tests ..\scripts\checkpoint_setup.py
.venv\Scripts\python.exe -m mypy app run_api.py ..\scripts\checkpoint_setup.py
.venv\Scripts\python.exe -m pytest -o addopts= -q -p no:cacheprovider
.venv\Scripts\python.exe -m compileall -q app tests ..\scripts\checkpoint_setup.py
```

The test suite uses synthetic fixtures and the explicitly configured `businessflow_ai_test` PostgreSQL database. It includes missing-input correction, version/hash invalidation, terminal-state conflict, cross-session denial before checkpoint access, and a write/exit/read test using separate Python processes.

## Actual outputs and evidence

- `checkpoint_setup.py --target test` completed successfully and was run twice to verify repeatable setup.
- Backend suite: **36 passed**, with one existing FastAPI telemetry deprecation warning.
- A first Python process wrote a replay plan and exited; a second process restored matching status, run/thread IDs, version, plan hash, mode, model, and prompt version.
- Service tests confirmed correction from `NEEDS_INPUT` to `WAITING_APPROVAL`, same-run replan from version 2 to 3 with a changed hash, denial of another session before checkpoint lookup, and rejection of a terminal run's replan.
- No live model call or customer/CRM/outbox write occurred. Test run/session/checkpoint rows were cleaned up.

## Code quality and security review

- Ruff lint passed; formatting passed for 53 files; mypy passed for 35 source files; Python compilation passed; `git diff --check` passed.
- Checkpoint setup is explicit-target only. The read service checks active session/principal and run ownership before accessing checkpoint data. The graph stops before approval and execution.
- One dependency warning remains: FastAPI imports the deprecated OpenTelemetry logging module. It did not fail tests.

## Bugs, blockers and limitations

- No HTTP run route exists yet; the internal run service is exercised directly in PostgreSQL integration tests. API wiring is later dashboard/API work.
- There is no approval interrupt or execution node yet; those remain future tickets.
- The checkpoint setup uses the checkpointer library's own migrations; no application Alembic revision was needed.

## Interview preparation

- **Why use both `runs` and LangGraph checkpoints?** The run row is authoritative for lifecycle and version checks; the checkpoint stores the resumable graph state.
- **How does replan invalidate an old plan?** It locks the run, increments its version, clears derived graph fields, and produces a new hash over the approved data and ordered plan.
- **How are checkpoint reads isolated?** The service validates the active session and run association before asking the saver for the run UUID thread, then verifies scope and version in the returned state.
- **What does the process test prove?** A second Python process can restore the state from PostgreSQL after the writer process exits; it does not prove an HTTP endpoint or approval flow.

## Day exit gate and next step

Day 3 exit gate: **VERIFIED**. The graph produces a persisted plan boundary, missing input routes safely, process-level checkpoint restoration works, cross-session checkpoint access is denied, and no business effects occur before approval.
Next ticket: D4.1, add the sandbox business/receipt/approval/claim schema. It has not started.
