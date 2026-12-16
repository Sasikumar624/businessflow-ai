# BusinessFlow AI — Sprint Progress

- Baseline: `businessai-agent.md` v1.4
- Active day: 3
- Next ticket: D3.1 (not started)
- Overall status: IN_PROGRESS
- Last verified commit: none

| Day | Status | Evidence / blocker |
|---|---|---|
| 1 | VERIFIED | D1.1–D1.5 verified. Groq synthetic structured output passed; static export, local memory budget, and current Render/Neon free-tier feasibility were checked. |
| 2 | VERIFIED | D2.1–D2.4 and Day 2 exit gate verified. Synthetic live plan passed semantic validation with ordered expected actions. |
| 3 | NOT_STARTED | D3.1 is next. |
| 4 | NOT_STARTED | |
| 5 | NOT_STARTED | |
| 6 | NOT_STARTED | |
| 7 | NOT_STARTED | |
| 8 | NOT_STARTED | |
| 9 | NOT_STARTED | |
| 10 | NOT_STARTED | |

## Ticket log

- Ticket ID: D1.1
- Status: VERIFIED
- Files changed: `.gitignore`, `AGENTS.md`, `docs/sprint.md`, `docs/decisions.md`
- Commands actually run: environment version/path checks; `git init`; `git status --short --branch` and `git diff --check` initially failed on Git's dubious-ownership safeguard; reran both as `git -c safe.directory=E:/businessflow-ai ...`; checked whitespace and ignore rules; checked Groq account limits; attempted one local API request and HTTPS diagnostics; submitted one synthetic request in Groq Playground.
- Results: Python 3.12.10, Git 2.53.0.windows.1, Node 24.13.0, npm 11.6.2. Safe-directory Git status succeeded and showed the new files as untracked; `git diff --check` returned clean. `.env` is ignored and `.env.example` is explicitly not ignored. Groq Playground returned the exact synthetic JSON for `openai/gpt-oss-20b` and showed 121 ms latency. See `docs/decisions.md` for details.
- DB/LLM/deployment evidence (sanitized): Authenticated Groq Console Billing → Plans showed Free, $0, Current Plan. Allowed-model list includes `openai/gpt-oss-20b`; limits shown are 30 RPM, 1,000 RPD, 8,000 TPM, and 200,000 TPD. Groq Playground inference passed. The user's first authenticated API request hit the 80-token cap; the retry with 1,024 tokens and low reasoning returned the expected strict JSON and reported 230 total tokens. Response model metadata and latency were not captured. No DB or deployment check was made.
- Decisions / limitations: Repository initialized locally. The user-provided guide is named `businessai-agent.md`; retain that filename as the source of truth for now. Git commands need a per-command safe-directory override because of workspace ownership; no global Git setting was changed. Free plan and model permission are confirmed. No billing settings were changed.
- Next action: D1.1 through D1.3 are verified. D1.4 is the first unfinished ticket; D1.5 feasibility checks remain open.

## Ticket log — D1.2

- Status: VERIFIED
- Files changed: `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/main.py`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/next.config.ts`, `frontend/postcss.config.mjs`, `frontend/eslint.config.mjs`, `frontend/tsconfig.json`, `frontend/.prettierignore`, `frontend/app/layout.tsx`, `frontend/app/page.tsx`, `frontend/app/globals.css`, `docs/decisions.md`, `docs/sprint.md`
- Commands actually run: inspected installed package versions; `npm config get offline`; `npm view next@16.5.1 version --offline=false --fetch-retries=0 --fetch-timeout=8000`; started `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` from `backend`; called `/health` and `/ready`; stopped Uvicorn; `python -m compileall -q backend/app`; parsed `frontend/package.json`, `frontend/tsconfig.json`, and `backend/pyproject.toml`; `npm install` (user environment); `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm run build` and `npm run build -- --webpack`; `npm run dev -- --hostname 127.0.0.1 --port 3000`.
- Results: installed Python environment has FastAPI 0.163.2 and Uvicorn 0.54.0. `/health` returned HTTP 200 with `{"status":"healthy"}`. `/ready` returned HTTP 503 with `database_not_configured`, as intended before D1.3. Metadata parsing and Python compilation passed. The user successfully installed frontend dependencies and generated `frontend/package-lock.json`. Lint, formatting, and TypeScript checks pass. Both dev startup and production build stop with Node `spawn EPERM`; build compilation itself succeeded before the child-process failure.
- DB/LLM/deployment evidence (sanitized): No database or deployment work in D1.2. Frontend dependencies were resolved and installed locally, producing the lockfile.
- Decisions / limitations: `/ready` remains not-ready until the database check exists. `package-lock.json` now exists. The app runtime and static output remain unverified because Next.js cannot spawn its worker process in this command environment (`EPERM`). Ruff is pinned but unavailable in the current Python environment; mypy and pytest were not run. No tests were added or run.
- User-reported follow-up: The user started the Next.js dev server successfully and then reported `npm run build` also completed successfully in their local PowerShell environment. These local results clear the D1.2 runtime/build blocker; the command runner itself still reports `spawn EPERM`.
- Next action: D1.2 and D1.3 are verified. D1.4 is next.

## Ticket log — D1.3

- Status: VERIFIED
- Files changed: `backend/pyproject.toml`, `.env.example`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/db/base.py`, `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/services/runs.py`, `backend/run_api.py`, `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/script.py.mako`, `backend/migrations/versions/0001_initial_sessions_runs.py`
- Commands actually run: inspected the project guide's database and isolation requirements; checked installed SQLAlchemy/Alembic/psycopg/Pydantic versions; confirmed PostgreSQL 17 is running; checked the local PostgreSQL CLI paths; compiled backend and migration Python files; parsed `pyproject.toml`; imported ORM metadata; checked database URL presence without displaying values; user installed the backend package in `backend/.venv`; applied Alembic revision `0001_initial_sessions_runs` to both `businessflow_ai` and `businessflow_ai_test`; started `python run_api.py`; called `/health` and `/ready`; ran a scoped create/read acceptance check against the isolated test DB and cleaned up its synthetic session/run rows; checked Ruff/mypy availability; attempted `pip install -e ".[dev]"` in the command runner.
- Results: both isolated databases now have the initial sessions/runs schema. The user reports backend editable installation succeeded. `GET /health` returned `{"status":"healthy"}` and `GET /ready` returned `{"status":"ready"}` against the local development database. The scoped service created a `QUEUED` run, read it under its owner session, denied a read under a different session, and removed all temporary rows. Readiness initially exposed the Windows Psycopg/Proactor event-loop incompatibility; `run_api.py` now selects the Uvicorn SelectorEventLoop factory on Windows, while non-Windows keeps asyncio's default. The root `.env` values were not displayed.
- Decisions / limitations: run access is scoped in the service layer to a trusted server session; no unauthenticated HTTP run route was added before D1.4 establishes session authentication. Migration commands require explicit `DATABASE_TARGET=local` or `test`; local migrations are restricted to loopback hosts, and test migrations require a distinct URL whose database name includes `test`. Psycopg documents that its async driver cannot use Windows' default ProactorEventLoop and requires a SelectorEventLoop: https://www.psycopg.org/psycopg3/docs/advanced/async.html. The selector loop does not support asyncio subprocess creation; the later MCP stdio process design must account for this Windows constraint. No automated test suite was added or run.
- Next action: D1.3 is verified. D1.4 is the next ticket; stop before implementing it until requested.

## Ticket log — D1.4

- Status: VERIFIED
- Files changed: `backend/pyproject.toml`, `.env.example`, `backend/app/core/config.py`, `backend/app/core/security.py`, `backend/app/core/errors.py`, `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/api/`, `backend/app/cli.py`, `backend/app/main.py`, `backend/migrations/versions/0002_auth_sessions.py`, `backend/tests/`, `.github/workflows/ci.yml`
- Implemented: server-provisioned operator/approver accounts use Argon2 hashes; session bearer tokens are random and only their SHA-256 hashes are stored. Login rotates/revokes the prior presented session. Cookies are HttpOnly, SameSite=Lax, and Secure in production. Logout requires a session-bound HMAC CSRF token plus exact Origin allowlisting. Demo sessions are isolated, short-lived, replay-only, visibly marked as simulated approval, and limited per client IP. Auth errors are generic and do not expose internal details. A local CLI provisions private accounts without passwords in command arguments. Live mode remains disabled.
- Migration evidence: Alembic revision `0002_auth_sessions` applied successfully to local development and isolated test databases.
- CI/auth smoke coverage added: unauthorized `/me`, private role-derived capabilities, demo replay/simulated-approval flags, CSRF logout denial/revocation, and untrusted Origin denial. The workflow uses an ephemeral PostgreSQL service and runs backend Ruff/mypy/pytest plus frontend checks; it has not been executed in GitHub.
- Checks actually run: Ruff over app/tests/launcher (passed); Python compileall for app/tests/launcher (passed); TOML parse (passed). After the user installed `.[dev]` in `backend/.venv`, Ruff passed, mypy passed (`20 source files`), and pytest passed (`5 passed`) against the isolated test database. The first pytest run exposed an unset explicit 204 status on logout; this was fixed and the full auth suite passed on rerun. Pytest was run with `-p no:cacheprovider` due runner cache-directory permissions. Two dependency deprecation warnings remain from FastAPI telemetry and Starlette's `httpx` TestClient integration.
- Decisions / limitations: no public run routes were added; those require verified session auth and later run API work. Rate limiting is bounded per process and assumes the guide's single-worker deployment. The Windows selector loop used for async Psycopg cannot create asyncio subprocesses; the later MCP stdio implementation must use a compatible process strategy.
- At D1.4 close, the next ticket was D1.5; it is now verified in the following section.

## Ticket log — D1.5

- Status: VERIFIED
- Groq evidence reused from the already completed synthetic smoke: `openai/gpt-oss-20b` returned schema-valid JSON in the Playground with 121 ms shown latency. The authenticated Console displayed the Free plan at $0 and model limits of 30 RPM, 1,000 RPD, 8,000 TPM, and 200,000 TPD. The user also reported a successful authenticated API response with 230 total tokens. A new request from this command runner failed before an HTTP response because its outbound network path could not reach Groq; it produced no new model, latency, or quota data and was not counted as a pass.
- Hosting feasibility (public plan terms, not account provisioning): Render offers free static sites and web services. Its free web service is 0.1 CPU/512 MB RAM, sleeps after 15 idle minutes and takes about a minute to wake, and has ephemeral local storage. One workspace receives 750 free instance hours per month. Free Render Postgres expires after 30 days, so Neon is the better candidate for persistent project data. Neon currently advertises a $0 Free plan with no credit card, 100 projects, 100 CU-hours/project/month, 1 GB storage/project, 5 GB egress/project, and autoscaling up to 2 CU (~8 GB RAM). No Render/Neon accounts or services were created; account-specific eligibility is unverified.
- Static export: `frontend/next.config.ts` sets `output: "export"`. The current `frontend/out` folder contains 19 files totaling 619,221 bytes (~0.59 MiB). The command-runner `npm run build` compiled successfully but then failed at TypeScript worker startup with `spawn EPERM`; the user previously reported a successful full build in their PowerShell environment. Render static sites have no compute plan/runtime memory allocation.
- Backend memory probe: importing the API used 74.2 MiB working set locally; one synthetic Argon2 hash reached a 138.3 MiB peak working set for a 7-route app. This local Windows single-process probe is below Render's published 512 MB, but does not establish Linux container usage, concurrent hash peaks, or real traffic behavior. Keep the API single-worker and remeasure on the selected host before opening it to users.
- Fit decision: the public free tiers are suitable for a low-traffic synthetic demo with a static Next.js frontend, a small Render FastAPI service, and Neon Postgres. Render cold starts, constrained CPU, external-call traffic limits, and plan/account eligibility remain deployment risks; no service was deployed and no billing settings were changed.
- Sources checked 2026-12-11: [Render free services](https://render.com/docs/free), [Render compute plans](https://render.com/docs/compute-plans), [Neon pricing](https://neon.com/pricing), [Neon Free plan update](https://neon.com/blog/neon-free-plan-1-gb-per-project), and [Next.js static exports](https://nextjs.org/docs/app/guides/static-exports).
- Next action: Day 1 is verified. D2.1 is the next roadmap ticket and has not started.

## Ticket log — D2.1

- Status: VERIFIED
- Files changed: `backend/app/schemas/planning.py`, `backend/app/services/policy.py`, `backend/tests/test_planning_schemas.py`, `backend/app/api/routers/auth.py`, `backend/app/cli.py`, `backend/app/core/config.py`, `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/services/runs.py`, `backend/migrations/versions/0002_auth_sessions.py`, `backend/tests/test_auth.py`, `docs/sprint.md`
- Implemented: strict bounded onboarding and normalized request contracts; discriminated allowlisted plan steps with strict tool-specific arguments; explicit consent/data completeness assessment; lowercase email normalization and server-scope duplicate lookup injection. No customer, CRM, or outbox writes are performed.
- Commands actually run from `backend`: focused Ruff check/format, mypy, and planning tests passed (4 tests); formatted the eight files previously identified by Ruff; full `python -m ruff check .` passed (Ruff emitted access-denied scan warnings for temporary directories); full `python -m ruff format --check .` passed (29 files already formatted); full `python -m mypy app` passed (21 source files); full `python -m pytest -q -p no:cacheprovider` passed (9 tests, with two dependency deprecation warnings). From repository root: `git -c safe.directory=E:/businessflow-ai diff --check` passed.
- Limitations: the current persistence schema has no customer table, so duplicate detection is provided as an injected, scope-aware read-only lookup for a later repository adapter. Email validation uses a conservative ASCII format check and lowercase canonicalization without adding an unverified package dependency. No live LLM call or database side effect was made.
- Next action: D2.1 is verified. D2.2 is the next ticket and remains unstarted.

## Ticket log — D2.2

- Status: VERIFIED
- Files changed: `backend/pyproject.toml`, `.env.example`, `backend/app/core/config.py`, `backend/app/api/routers/auth.py`, `backend/app/api/schemas/auth.py`, `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/app/llm/`, `backend/app/prompts/planner_v1.md`, `backend/app/services/llm_quota.py`, `backend/app/services/planning.py`, `backend/migrations/versions/0003_llm_quota_usage.py`, `backend/tests/test_groq_provider.py`, `backend/tests/test_llm_quota.py`, `backend/tests/test_llm_settings.py`, `docs/decisions.md`, `docs/sprint.md`
- Implemented: versioned prompt; strict Groq JSON Schema adapter with Pydantic revalidation, 30-second SDK timeout, no SDK retries, fixed server model, and token/latency metadata; server-configured private live mode with replay default and demo replay-only; one in-flight live request per process; atomic PostgreSQL per-session/hour and global day/minute request/token reservations; sanitized attempt usage rows. No model-supplied tools or SQL execution exists, and no business writes are performed. Groq key remains server-side in ignored `.env` only.
- Dependency: pinned `groq==1.7.0`, installed in `backend/.venv`; official release page lists v1.7.0: https://github.com/groq/groq-python/releases. Groq structured-output request shape follows the official docs: https://console.groq.com/docs/structured-outputs.
- Database: migration `0003_llm_quota_usage` applied to the explicitly configured local and isolated test databases; local `alembic current` returned `0003_llm_quota_usage (head)`.
- Commands actually run from `backend`: `python -m ruff check app migrations tests` passed; `python -m ruff format --check app migrations tests` passed (39 files); `python -m mypy app` passed (27 source files); `python -m pytest -q -p no:cacheprovider` passed (14 tests, two dependency deprecation warnings). The new quota integration test exercised the session limit and transactional rollback against the isolated PostgreSQL test database. No live provider request was made; the fake-SDK tests verified request schema, model selection, output validation and usage parsing.
- Limitations: live inference remains disabled by default (`LLM_MODE=replay`, `LLM_LIVE_ENABLED=false`). Turning it on requires an authorized private session and both explicit server settings plus the server key. No frontend mode selector or planning API route is added in this ticket. Usage metadata stores the selected fixed model and sanitized outcomes, never prompts, request text or SDK errors.
- Next action: D2.2 is verified. D2.3 is next and remains unstarted.

## Ticket log — D2.3

- Status: VERIFIED
- Files changed: `backend/app/llm/base.py`, `backend/app/llm/errors.py`, `backend/app/llm/groq.py`, `backend/app/llm/replay.py`, `backend/app/fixtures/__init__.py`, `backend/app/fixtures/acme_onboarding.json`, `backend/app/fixtures/northstar_onboarding.json`, `backend/app/services/planning.py`, `backend/pyproject.toml`, `backend/tests/test_groq_provider.py`, `backend/tests/test_replay_provider.py`, `docs/sprint.md`
- Implemented: a fixed allowlist of synthetic fixture IDs, strict fixture schemas, exact normalized request matching, deterministic recorded plan output, and explicit result metadata (`mode="replay"`, fixture ID, fixture model, prompt version, zero latency, unknown token usage). Unknown IDs, fixture file errors, invalid fixture contents and request mismatches return stable replay errors. Replay has no DB/session dependency and cannot write business records or reserve model quota.
- Tests/checks actually run from `backend`: `python -m ruff check app tests` passed; `python -m ruff format --check app tests` passed (38 files); `python -m mypy app` passed (29 source files); `python -m pytest -q -p no:cacheprovider` passed (18 tests, two dependency deprecation warnings). Tests confirm repeat determinism, distinct fixture selection, mode/ID labels, path-like unknown ID rejection and exact input mismatch rejection. No network call was made.
- Next action: D2.3 is verified. D2.4 is next and remains unstarted.

## Ticket log — D2.4

- Status: VERIFIED
- Files changed: `backend/app/llm/base.py`, `backend/app/llm/errors.py`, `backend/app/llm/groq.py`, `backend/app/prompts/planner_v1.md`, `backend/app/services/policy.py`, `backend/app/services/planning.py`, `backend/tests/test_groq_provider.py`, `backend/tests/test_planning_schemas.py`, `backend/tests/test_planning_repair.py`, `docs/daily/day-02.md`, `docs/sprint.md`
- Implemented: conservative natural-language field extraction for the documented onboarding sentence shape; incomplete, ambiguous, unconsented, duplicate and unsupported dependency requests return `NEEDS_INPUT`; strict plan semantics require exactly the requested actions, canonical dependency order, and field values matching the normalized intake. Live output gets at most one repair call, each attempt reserves quota and records sanitized usage. Repair feedback accepts only fixed validation codes. No execution or business-table writes occur.
- Live verification: the first synthetic request reached Groq and exposed a strict JSON Schema rejection because the union had two discriminator fields (`step_id` and `tool`). The provider schema now uses the unique `tool` discriminator and application code derives stable step IDs before Pydantic validation. A subsequent quota-guarded synthetic request returned `mode=live`, model `openai/gpt-oss-20b`, the three ordered expected actions, and one `SUCCEEDED` usage row. The temporary synthetic test session, usage row and quota reservations were cleaned up. The response token counts were not captured in the smoke output.
- Commands actually run from `backend`: `python -m ruff check app migrations tests` passed; `python -m ruff format --check app migrations tests` passed (43 files); `python -m mypy app` passed (29 source files); `python -m pytest -q -p no:cacheprovider` passed (25 tests, two dependency deprecation warnings). From repository root: `git -c safe.directory=E:/businessflow-ai diff --check` passed. No replay or test command called a live model.
- Limitations: natural-language extraction is intentionally conservative and recognizes explicit company/contact/email phrasing; unclear or unsupported text requires structured clarification. There is not yet a planning HTTP endpoint or run persistence wiring; Day 3 handles orchestration.
- Next action: Day 2 and D2.4 are verified. D3.1 is next and remains unstarted.
