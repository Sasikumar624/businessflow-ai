# Day 04 — MCP server and sandbox tools

Status: IN_PROGRESS  
Date: 2026-12-16  
Tickets completed: D4.1

## What we did

- Added PostgreSQL models for immutable run plans, approvals, execution claims, sandbox customers, sandbox CRM records, draft email outbox rows, step attempts and tool receipts in `backend/app/db/models.py`.
- Added Alembic revision `0004_sandbox_execution_schema` with foreign keys, status/hash checks, scope-aware business uniqueness, attempt bounds and receipt idempotency uniqueness. Updated Alembic autogeneration to leave LangGraph-owned checkpoint tables to the checkpointer's setup API.
- Updated the database readiness revision and added PostgreSQL migration/schema tests in `backend/tests/test_execution_schema.py`.

## Why we did it

The upcoming MCP server needs a database boundary that can bind each effect to a stored plan and approval, prevent duplicate scoped customers, and return the same receipt for a repeated tool step. The draft outbox stores content only and has no send operation.

## Benefit and concepts learned

Database unique constraints arbitrate concurrent duplicate requests; application checks alone cannot do that safely. A receipt key and argument digest identify the exact effect associated with a plan step. Execution claim fencing data gives later tool handlers a place to reject stale workers. These tables do not by themselves grant permission to execute.

## How we implemented it

1. Persisted a canonical normalized request, ordered JSON plan, 32-byte plan digest, provider mode and model/prompt metadata per run/version.
2. Bound approval decisions to a run/version and limited each plan to one effective decision row.
3. Added a per-run execution lease row with a hashed owner token, expiry and monotonic fencing counter.
4. Scoped customer email uniqueness and CRM uniqueness to the server-assigned sandbox scope. The outbox requires `DRAFT` status and is unique per run/version/step.
5. Added bounded attempt-cycle constraints and unique receipt keys for run/version/step and idempotency key.
6. Kept migration targeting explicit. Applied the migration to the isolated `test` database and guarded loopback `local` database.

## How to run and verify it

From `backend`, set an explicit safe target before migration commands:

```powershell
$env:DATABASE_TARGET='test'
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m alembic current
.venv\Scripts\python.exe -m ruff check app\db\models.py app\db\session.py migrations\versions\0004_sandbox_execution_schema.py tests\test_execution_schema.py
.venv\Scripts\python.exe -m ruff format --check app\db\models.py app\db\session.py migrations\versions\0004_sandbox_execution_schema.py tests\test_execution_schema.py
.venv\Scripts\python.exe -m mypy app
.venv\Scripts\python.exe -m pytest -o addopts= -q -p no:cacheprovider
```

## Actual outputs and evidence

- Migration upgrade completed on both `businessflow_ai_test` and the guarded local development database. Repeating the test-target upgrade completed without another revision; both `alembic current` checks reported `0004_sandbox_execution_schema (head)`.
- The focused schema integration tests passed: the eight expected tables were present, and PostgreSQL rejected a duplicate customer email in the same scope.
- Full backend suite: **38 passed**, with one existing FastAPI telemetry deprecation warning.
- Ruff lint and formatting passed for the five changed Python files. Mypy passed for 33 application source files.
- `python -m alembic check` reported no new upgrade operations after excluding the four separately managed LangGraph checkpoint tables.
- A read-only count query after testing found zero rows in customers, CRM, outbox, approvals, claims, attempts and receipts. No live inference, email, deployment or billing action occurred.

## Code quality and security review

- The migration is additive and targets only explicitly configured test/local databases.
- No tool handlers or public execution endpoint were added. No model-controlled SQL or tool choice exists.
- Business-effect tests use the isolated test DB and a synthetic customer; the test removed its row.
- Final source diff review and `git diff --check` are recorded in `docs/sprint.md` after completion.

## Bugs, blockers and limitations

- An initial migration load found an attempt-history index pointed at a missing `created_at` column. It was corrected to use `started_at`; migration and tests then passed.
- The first Alembic drift check attempted to treat LangGraph's separately managed checkpoint tables as removed. Alembic now excludes those four library-owned tables during name discovery; the follow-up drift check reported no operations.
- A one-off manual read-only count script initially used Windows' default Proactor event loop and Psycopg rejected it. Re-running with the project's SelectorEventLoop succeeded and showed zero rows.
- MCP protocol tools, server-side approval/claim checks, atomic effect-plus-receipt transactions and protocol round-trip tests remain for D4.2/D4.3.

## Interview preparation

- **Why store an immutable run plan?** The approval and execution layers need a durable plan version and digest to compare with the exact actions being authorized.
- **Why enforce uniqueness in PostgreSQL?** The database can reject concurrent duplicates even when two application requests race.
- **What does the receipt guarantee?** It provides a stable identity for a run step and argument digest; the future handler must commit it in the same transaction as the effect.
- **Does creating an approval table approve a run?** No. A trusted service must verify role, version, digest and state before inserting a decision.

## Day exit gate and next step

D4.1 is **VERIFIED**. Day 4 remains **IN_PROGRESS** because D4.2 and D4.3 are not complete. Next: implement the private MCP stdio server/client and typed sandbox tools while keeping execution unavailable outside authorized tests.
