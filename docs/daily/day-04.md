# Day 04 — MCP server and sandbox tools

Status: VERIFIED
Date: 2026-12-16  
Tickets completed: D4.1, D4.2, D4.3

## What we did

- Added PostgreSQL models for immutable run plans, approvals, execution claims, sandbox customers, sandbox CRM records, draft email outbox rows, step attempts and tool receipts in `backend/app/db/models.py`.
- Added Alembic revision `0004_sandbox_execution_schema` with foreign keys, status/hash checks, scope-aware business uniqueness, attempt bounds and receipt idempotency uniqueness. Updated Alembic autogeneration to leave LangGraph-owned checkpoint tables to the checkpointer's setup API.
- Updated the database readiness revision and added PostgreSQL migration/schema tests in `backend/tests/test_execution_schema.py`.
- Added `mcp==2.3.0`, the official MCP server/client modules, strict invocation/receipt contracts, and transactional handlers for customer creation, sandbox CRM upsert, and email draft creation.
- Added real Windows stdio integration coverage in `backend/tests/test_mcp_tools.py`, including approved execution and denial when exact-plan approval is absent.
- Extended the protocol integration tests for identical retries, changed arguments, concurrent duplicate calls, and an unknown MCP tool name.

## Why we did it

The MCP server needs a database boundary that can bind each effect to a stored plan and approval, prevent duplicate scoped customers, and return the same receipt for a repeated tool step. The draft outbox stores content only and has no send operation. Each server-side call rechecks persisted authorization so a client or model cannot provide a run ID, approval, claim or arbitrary operation as tool arguments.

## Benefit and concepts learned

Database unique constraints arbitrate concurrent duplicate requests; application checks alone cannot do that safely. A receipt key and argument digest identify the exact effect associated with a plan step. Execution claim fencing rejects stale workers. MCP stdio uses the official JSON-RPC protocol, with stdout reserved for protocol frames and logs sent to stderr. Windows needs different event loops for the Psycopg database child and the subprocess-launching MCP client, so the client owns a dedicated Proactor-loop thread. These tables do not by themselves grant permission to execute.

## How we implemented it

1. Persisted a canonical normalized request, ordered JSON plan, 32-byte plan digest, provider mode and model/prompt metadata per run/version.
2. Bound approval decisions to a run/version and limited each plan to one effective decision row.
3. Added a per-run execution lease row with a hashed owner token, expiry and monotonic fencing counter.
4. Scoped customer email uniqueness and CRM uniqueness to the server-assigned sandbox scope. The outbox requires `DRAFT` status and is unique per run/version/step.
5. Added bounded attempt-cycle constraints and unique receipt keys for run/version/step and idempotency key.
6. Kept migration targeting explicit. Applied the migration to the isolated `test` database and guarded loopback `local` database.
7. Bound the MCP subprocess to one invocation using server-provided environment context; the model-facing tool schema contains business fields only. The server verifies the exact canonical plan, active operator/approver sessions, stored approval digest, claim token hash/fence and step dependencies inside the transaction.
8. Inserted the sandbox effect, successful attempt record and receipt inside one SQLAlchemy transaction. CRM and draft customer IDs are resolved from the preceding tool receipts.
9. Exercised retry and concurrency behavior through the real MCP protocol. Identical retries returned the same receipt; concurrent identical calls left one effect/receipt/attempt. Changed plan arguments and an unregistered MCP tool were denied without writes.

## How to run and verify it

From `backend`, set an explicit safe target before migration commands:

```powershell
$env:DATABASE_TARGET='test'
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m alembic current
.venv\Scripts\python.exe -m ruff check app migrations run_api.py tests ..\scripts\checkpoint_setup.py
.venv\Scripts\python.exe -m ruff format --check app migrations run_api.py tests ..\scripts\checkpoint_setup.py
.venv\Scripts\python.exe -m mypy app run_api.py ..\scripts\checkpoint_setup.py
.venv\Scripts\python.exe -m pytest -o addopts= -q -p no:cacheprovider
```

## Actual outputs and evidence

- Migration upgrade completed on both `businessflow_ai_test` and the guarded local development database. Repeating the test-target upgrade completed without another revision; both `alembic current` checks reported `0004_sandbox_execution_schema (head)`.
- The focused schema integration tests passed: the eight expected tables were present, and PostgreSQL rejected a duplicate customer email in the same scope.
- Full backend suite: **38 passed**, with one existing FastAPI telemetry deprecation warning.
- Ruff lint and formatting passed for the five changed Python files. Mypy passed for 33 application source files.
- `python -m alembic check` reported no new upgrade operations after excluding the four separately managed LangGraph checkpoint tables.
- A read-only count query after testing found zero rows in customers, CRM, outbox, approvals, claims, attempts and receipts. No live inference, email, deployment or billing action occurred.

### D4.2 actual evidence

- The official MCP 2.3.0 package and dependencies installed into `backend/.venv`; the pin is recorded in `backend/pyproject.toml`.
- Real stdio `list_tools` returned the three expected tool names. The authorized synthetic flow created one customer, one CRM row, one `DRAFT` outbox row, three receipts and three successful attempt records.
- A fixture without an approval was denied with `execution_not_authorized` and left customer, receipt and attempt rows absent.
- Full backend suite after D4.2: **40 passed**, one existing FastAPI telemetry deprecation warning. Ruff check passed across app/migrations/tests/scripts, Ruff format check passed for 61 files, and mypy passed for 40 source files.
- Final read-only row counts for all seven sandbox/approval/claim/attempt/receipt tables were zero in both local and isolated test databases after cleanup.

### D4.3 actual evidence

- Focused MCP/PostgreSQL integration suite: **6 passed**, one existing FastAPI telemetry deprecation warning.
- Repeating the approved customer call returned the same receipt and left exactly one customer row, one receipt and one successful attempt.
- Two concurrent calls for the same approved step returned equal receipts and left exactly one customer row, receipt and attempt.
- Changed arguments for the approved step returned `plan_arguments_mismatch`; customer, receipt and attempt counts remained zero.
- A direct official MCP protocol call to unregistered `delete_customer` returned an error; customer, receipt and attempt counts remained zero.
- Full backend suite after D4.3: **44 passed**, one existing FastAPI telemetry deprecation warning. Ruff check passed, Ruff format check passed (61 files), and mypy passed (40 source files). The first sandboxed protocol test run stalled on local child-process restrictions; its approved rerun completed successfully.

## Code quality and security review

- The migration is additive and targets only explicitly configured test/local databases.
- No tool handlers or public execution endpoint were added. No model-controlled SQL or tool choice exists.
- Business-effect tests use the isolated test DB and a synthetic customer; the test removed its row.
- Final source diff review and `git diff --check` are recorded in `docs/sprint.md` after completion.

## Bugs, blockers and limitations

- An initial migration load found an attempt-history index pointed at a missing `created_at` column. It was corrected to use `started_at`; migration and tests then passed.
- The first Alembic drift check attempted to treat LangGraph's separately managed checkpoint tables as removed. Alembic now excludes those four library-owned tables during name discovery; the follow-up drift check reported no operations.
- A one-off manual read-only count script initially used Windows' default Proactor event loop and Psycopg rejected it. Re-running with the project's SelectorEventLoop succeeded and showed zero rows.
- An initial stdio integration attempt was blocked by sandboxed Windows child-process creation; the approved command rerun launched the MCP subprocess successfully. The MCP client now performs subprocess IO on a dedicated Proactor loop thread, and the database-owning child uses the Selector loop required by Psycopg.
- No unresolved Day 4 blockers. Public execution is still intentionally unavailable until the later approval and recovery gates are implemented.

## Interview preparation

- **Why store an immutable run plan?** The approval and execution layers need a durable plan version and digest to compare with the exact actions being authorized.
- **Why enforce uniqueness in PostgreSQL?** The database can reject concurrent duplicates even when two application requests race.
- **What does the receipt guarantee?** For an immutable run step, it identifies the committed effect by stable key and argument digest. The handler writes it in the same transaction as the sandbox effect, so a repeated identical call returns the original receipt.
- **Does creating an approval table approve a run?** No. A trusted service must verify role, version, digest and state before inserting a decision.

## Day exit gate and next step

The Day 4 exit gate is **VERIFIED**. All three tools ran over real MCP stdio; exact approval was required; receipts and effects committed together; repeated and concurrent identical calls produced no duplicate effects; changed arguments and unknown tools were denied. Full backend suite: **44 passed**, with one existing FastAPI telemetry deprecation warning. Next: D5.1, the role-checked approval/rejection API. Public execution remains unavailable.
