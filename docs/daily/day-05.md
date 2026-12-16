# Day 05 — Human approval and security

Status: IN_PROGRESS
Date: 2026-12-16
Tickets completed: D5.1, D5.2, D5.3

## What we did

Added immutable plan persistence, a protected plan preview, version/hash-bound approve and reject routes, and a durable approval interrupt/resume path. The API records who decided and when. Resume does not start execution yet.

## Why we did it

An approver must see and authorize the exact normalized request and ordered actions that the executor will later validate. A plan that changes after review must not reuse the earlier decision.

## Benefit and concepts learned

The preview and decision are tied by a canonical SHA-256 digest and plan version. Row locks serialize concurrent decisions. A distinct private approver identity is required; a requester cannot approve their own plan, and public demo sessions cannot inspect private runs.

## How we implemented it

1. `plan_or_replan_run` recomputes the digest from the graph result and writes a `RunPlan` snapshot with the current version in the same database commit as `WAITING_APPROVAL`.
2. `GET /api/v1/runs/{run_id}/plan` returns the stored request, ordered steps, digest, mode and planner metadata after deterministic semantic and digest checks.
3. Approve/reject routes require exact Origin, session CSRF, a private approver role distinct from the requester, the current run version and the exact digest. They lock the run/plan, save the decision, and reject duplicate or stale decisions with HTTP 409.
4. Rejection sets the run to `REJECTED`. Approval is saved while the run remains `WAITING_APPROVAL`.
5. The graph checkpoints at an approval interrupt. The resume service verifies the current plan, active requester and independent approver, committed approval, and pending checkpoint. It commits before passing a server-built reference through LangGraph `Command(resume=...)`.
6. The resume endpoint reports `WAITING_APPROVAL` and `execution_started=false`. MCP rechecks active, distinct approver identity at its write boundary. No tool is invoked by resume.
7. D5.3 adds adversarial auth and replay-boundary tests for expired/revoked/tampered sessions, caller-supplied roles, cross-session CSRF, production cookie flags, demo scope separation, unauthorized plan reads, untrusted origins, and approved direct tool calls without an execution claim.

## How to run and verify it

From `backend` in PowerShell:

```powershell
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_approvals.py tests/test_run_planning.py --tb=short
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_agent_graph.py tests/test_approval_resume.py --tb=short
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe -m mypy app
```

The test DB must be the configured isolated PostgreSQL test target. Approval tests seed synthetic accounts and a synthetic Acme plan, then verify preview, stale hash conflict, durable approval, rejection and demo denial.

## Actual outputs and evidence

- Focused approval and planning integration tests: **5 passed** against isolated PostgreSQL.
- Focused durable graph/resume, approval and planning tests: **13 passed** against isolated PostgreSQL; the resume test closed and reopened the Postgres checkpointer before consuming the committed approval.
- Focused auth/approval/no-claim security tests: **22 passed** against isolated PostgreSQL.
- Ruff lint: passed. Ruff emitted access-denied warnings while scanning temporary build/cache directories.
- Ruff format check: passed, 63 files.
- Mypy: passed, 40 source files.
- Full backend suite after D5.3: 63 tests ran; 57 passed and 6 MCP stdio tests failed because subprocess pipe creation returned Windows `PermissionError` / `WinError 5` in this command environment. The direct policy test for an approved plan without an execution claim passed and observed zero sandbox effects. An initial D5.1 run exposed a run-planning fixture cleanup issue from persisted plans; cleanup was fixed and the focused planning test passes.
- `git diff --check`: passed. Temporary synthetic approval fixtures from the first failed run were removed by username prefix from the isolated test database; no development database business rows were targeted.
- No model request or business-table write was made by the approval API tests; no email, deployment or billing action occurred.

## Code quality and security review

Plan JSON is revalidated against deterministic semantics and the canonical digest before display or decision. The API trusts the server session role, never a client-supplied approver ID. Approve/reject mutations require both Origin and session-bound CSRF validation. The MCP execution boundary remains unchanged and still requires current approval plus a valid execution claim.

## Bugs, blockers and limitations

Approval resume consumes the durable interrupt but does not change the run to `EXECUTING` or invoke MCP; Day 6 adds the execution coordinator. The complete suite cannot verify MCP stdio behavior here because subprocess pipe creation is denied by the Windows command environment. An existing run-planning fixture needed explicit deletion of persisted `RunPlan` rows and now does so.

## Interview preparation

- **Why hash the plan?** SHA-256 binds the decision to canonical request data, step order and arguments so changed plans cannot reuse approval.
- **Why persist the preview?** The approver must review the same immutable snapshot later checked by the MCP executor.
- **Why require a separate approver?** It prevents the requester from granting their own business actions.
- **Why leave approved runs waiting after resume?** The interrupt consumes the committed decision and records its reference; execution starts only when the later execution coordinator verifies claims and begins tool steps.

## Day exit gate and next step

D5.1–D5.3 are implemented and their focused tests pass. Day 5 remains IN_PROGRESS because six MCP stdio protocol tests fail to start subprocess pipes in this command environment, so the full Day 5 exit gate is blocked. Rerun the suite in an environment that permits Windows subprocess pipes before starting D6.1. Suggested commit after the Day 5 gate: `feat: enforce human approval and execution policy`.
