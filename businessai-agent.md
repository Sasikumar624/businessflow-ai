
Markdown View 
AA
BusinessFlow AI — Complete Project Development Guide
Version: Development guide v1.4 · 10-day sprint
Status: Expanded planning baseline; implementation not yet verified
Audience: Codex and other coding agents working in this repository
Goal: Build a reproducible, secure, production-oriented portfolio MVP, not an enterprise production system.
Start here — owner and Codex
Project title: BusinessFlow AI — Human-in-the-Loop AI Agent for Safe Business Workflow Automation.
Short description: A customer-onboarding AI agent that converts natural-language requests into structured, validated action plans, pauses for authorized human approval, executes approved sandbox operations over MCP, and verifies the results using PostgreSQL records and an audit trail. It is designed to demonstrate reliable AI engineering, not a chatbot or an autonomous system with unrestricted permissions.
Project objective: Deliver a documented, reproducible portfolio MVP in 10 development days (6–8 hours/day), on a Windows Core i5 laptop with 16 GB RAM, with no additional LLM or hosting spend. The application should be understandable to a recruiter, developer or interviewer who has never seen the project. Use the existing Codex access for coding assistance; its own usage limits are separate from the application's LLM API budget.
What problem does it solve? Onboarding is often split among intake forms, customer databases, CRM records and email drafting. A request may be incomplete, staff may create duplicates, and it can be difficult to establish which actions really happened. BusinessFlow AI provides a controlled, reviewable workflow. Its business benefits (less manual coordination, fewer duplicate records, better auditability) are intended benefits, not proven ROI.
Final experience: Open a dashboard, choose a synthetic example or privately enter a request, see the model mode, review a plan, approve or reject, inspect execution receipts and verify the report. Public demo visitors use labelled replay; actual live inference is tested privately. No real CRM account is connected and no email is sent.
How to navigate this guide
Section
Purpose
1–3
Coding-agent instructions, business definition, scope
4
Stack, software to install, free LLM and laptop constraints
5–12
Architecture, LangGraph, MCP, security, database, API, files and dashboard
13
Ten daily implementation plans: what, why, benefits, how, tickets, expected output, checks
14–16
Testing, evaluation, free deployment and release
17–18
Progress handoff and Codex prompts
19
Mandatory coding standards and quality gates (read BEFORE implementing Day 1)
20
End-to-end acceptance walkthrough and final delivery checklist
Reading rule: The complete file must be read explicitly; automatic instruction discovery may have size limits. Read it in chunks if necessary. Before coding, summarize the approved scope, budget, architecture, active ticket, security invariants and quality commands. A day is a planned milestone, not a guaranteed time estimate. Every example output in this document is illustrative until you run the corresponding command or test.
1. Instructions for the coding agent
Read this entire file before implementing anything. It is the source of truth for the approved scope, architecture, and acceptance criteria. Keep this self-contained guide at the repository root as BusinessFlow_AI_Development_Guide.md. It supersedes the earlier v1.3 Markdown plans. On Day 1 create a short root AGENTS.md that points to this guide and docs/sprint.md, repeats the non-negotiable safety and code-quality rules, and instructs Codex to read the full guide (in sections if necessary). Do not duplicate this entire large guide into automatically loaded agent instructions. If older plans are present, do not follow their conflicting instructions; ask the owner to archive them outside the active repository. If existing code or documentation conflicts with this file, report the conflict and propose a minimal resolution; do not silently rewrite the requirements.
The developer is a junior AI engineer working on Windows with VS Code and Codex, using an Intel Core i5 laptop with 16 GB RAM (no dedicated GPU assumed). The project has 10 development days, approximately 6–8 hours per day, and a strict ₹0 incremental LLM and hosting budget. Use the developer's existing tools and internet connection. Do not assume payment credentials, paid plans, or unlimited free quotas.
Required working method
Inspect the repository, this guide, AGENTS.md (if present), docs/sprint.md (if present), and relevant tests before each ticket. If the repository is empty, initialize the Day 1 structure and create the progress file.
Identify the first unfinished ticket in the active day. List the files to change, implementation approach, dependencies, risks, and acceptance tests. Implement only that ticket unless the developer explicitly requests a larger scope.
Prefer small, understandable changes with Python type hints, clear names, modular responsibilities, explicit errors, and minimal dependencies. Explain important decisions in simple English. Do not generate unnecessary abstractions or unrelated refactors.
Add tests alongside implementation; run the relevant tests, lint/type checks, and build checks. Inspect actual database rows when validating side effects. Do not mark a command as passed unless it ran successfully. Run the quality gates in Section 19 from Day 1 onward, not only on Day 8.
Report actual results, commands, failures, and limitations. Update docs/sprint.md with completed tickets, changed files, test evidence, and outstanding blockers. Keep the status incomplete if an exit gate fails.
Stop at the end of the requested ticket or day. Do not start future days automatically. Ask for approval before changing scope, provisioning external resources, enabling billing, destructive operations, pushing to remote, or deploying. Never enable billing for this project.
Do not overwrite unrelated user changes, force-push, delete user data, or commit secrets. Review git diff and propose a commit message after each verified milestone. Only commit/push when authorized.
Do not claim that mock/replay results are live LLM results, that sandbox integrations are real external integrations, or that this application has achieved unmeasured accuracy, performance, or ROI.
Priority order: safety and authorization > correctness and durable state > ₹0 cost > working end-to-end demo > evaluation and reproducibility > UI polish. If the deadline is threatened, cut optional features first, not security, readability, lint/type checks or tests.
2. Project definition
Name: BusinessFlow AI
Title: Human-in-the-Loop AI Agent for Safe Business Workflow Automation
Business domain: Customer onboarding
Users: A business requester/operator and an authorized approver, working with synthetic customer data in a sandbox.
Business problem
Customer onboarding often requires employees to interpret requests, check missing information, create customer records, update CRM systems, and prepare welcome communications. Manual coordination can lead to inconsistent records, duplicated actions, and poor auditability. The project demonstrates how an AI planner can reduce coordination effort while keeping decisions and side effects under human and deterministic application control. Business impact is a hypothesis, not a measured outcome.
Example request
Onboard Acme Ltd. Our contact is Priya at priya@acme.test. Create the customer record, add them to the CRM, and prepare a welcome email draft.
The form also collects an explicit contact/processing consent confirmation. The AI must never fabricate consent or infer it from the request. Missing or conflicting information must lead to NEEDS_INPUT; nothing is written to the business tables until an authorized human approves the exact proposed plan.
Core value proposition
AI plans → deterministic code validates → human approves → authorized tools execute → code verifies → report shows evidence.
The LLM cannot directly execute SQL, send emails, call arbitrary tools, make network requests on behalf of a user, approve its own plan, or alter its execution permissions.
3. Scope and release boundaries
Mandatory MVP
Natural-language onboarding request and structured JSON input; typed validation and missing-data handling.
One bounded, single-agent LangGraph workflow with durable PostgreSQL checkpoints and interrupt/resume.
One real free cloud LLM provider, versioned prompts, typed structured outputs, and a clearly labelled replay mode.
Three real MCP protocol tools operating on sandbox PostgreSQL tables: create customer, upsert sandbox CRM record, and save welcome email draft.
Deterministic validation, duplicate detection, human approval/rejection, exact-plan version/hash binding, session isolation, and authorization checks.
Transactional idempotency, concurrent execution protection, bounded retries, crash recovery, execution receipts, verification, audit history, and final report.
Simple dashboard with request creation, run history, plan preview, approval, progress, retry/resume, and result views.
Automated tests, at least 20 synthetic evaluation scenarios, live-vs-replay distinction, measured model results, structured logs, Docker, CI, free deployment, README, architecture diagram, and demo evidence.
Optional / defer first
Local Ollama adapter and offline inference; second cloud model (compare two prompt versions instead if necessary).
Extra tracing service, richer UI, automated browser tests, and custom analytics. Keep structured logs and API end-to-end tests mandatory.
PDF parsing/upload, OCR, RAG, embeddings, vector databases, multi-agent systems, additional business workflows, real CRM integrations, real email sending, background queues/workers, multi-tenancy, enterprise SSO, real PII, and fine-tuning are out of scope for v1.
Do not introduce a technology solely for resume keywords. Do not expose production credentials or personal/customer data to external model providers.
4. Approved technology stack and cost constraints
Layer
Decision
Runtime
Python 3.12; Node.js compatible with the pinned Next.js release
Backend
FastAPI, Uvicorn (one worker on free hosting)
Agent
LangGraph, PostgreSQL checkpointer
Validation
Pydantic v2
Live LLM
Groq free-tier API; openai/gpt-oss-20b is the initial candidate
Evaluation
openai/gpt-oss-120b if available free and suitable, otherwise same model with two prompt versions
Offline option
Ollama qwen3:4b (optional, CPU-friendly relative to larger models; benchmark first)
Provider SDK
Groq Python SDK or one compatible thin client; do not add multiple orchestration libraries unnecessarily
Tool protocol
Official MCP Python SDK, private stdio server/client
Database
PostgreSQL via Neon free plan; local PostgreSQL or dedicated test database for development/tests
DB access
SQLAlchemy 2.x async, psycopg 3 async, Alembic
Frontend
Next.js + TypeScript, Tailwind CSS, shadcn/ui components as needed
Auth
Server-side session and role checks, secure cookies, CSRF protection
Testing
Pytest, HTTPX/FastAPI testing utilities, test PostgreSQL; optional Playwright
Observability
Structured logs, run/step IDs, latency, tokens, model/prompt versions; no paid service required
Packaging / CI
Docker multi-stage build; GitHub Actions; pinned dependencies and committed lockfiles
Hosting
Neon PostgreSQL + Render free web service, static frontend served by FastAPI on same origin
Model IDs, SDK APIs, Python/Node compatibility, structured-output support, free-tier availability/limits, and hosting resource limits are Day 1 verification tasks, not guarantees. Consult official documentation and test actual access before locking dependencies. Do not make up version numbers. Pin verified compatible versions and record them in docs/decisions.md.
Official starting points: Groq models, rate limits, structured outputs, Groq keys, LangGraph, MCP Python SDK, Ollama Qwen3, Neon, Render free services, Next.js static export.
LLM modes and quota policy
live: real Groq inference, only available to authorized private/developer sessions or locally. Never expose a public unrestricted live-model endpoint. If free access cannot be verified, disable live calls and record the blocker; replay is not a substitute for completing live evaluation.
replay: default public mode and deterministic CI mode. Select a known fixture by ID or an explicitly matched fixture input; use recorded sanitized planner output and run it through the real validators and sandbox tools. Clearly label the mode in UI, response, and logs. Unsupported arbitrary input must be rejected with a helpful message or ask the user to select a fixture, not silently return an unrelated plan.
local: optional Ollama adapter on the laptop only; no requirement to implement within the 10 days. Never deploy Ollama on Render free hosting. Do not run a 20B/120B model locally. A 4B quantized model may fit but actual memory/CPU latency must be measured; start with a small context, one request at a time, and stop Docker/other heavy apps when necessary.
A provider abstraction must expose one planner operation with typed request, typed result/metadata, and explicit errors. Provider/mode choice is server-controlled and allowlisted; do not allow request-supplied URLs or model IDs.
Suggested conservative application limits (not provider quotas): 30-second model request timeout, at most two model attempts total per planning action (initial + one retry for transient failure or repairable output), 2,048 max output tokens initially, bounded input/context, one in-flight live planning request per process, 5 planning actions per session per hour, 40 live calls per UTC day globally for normal usage. Reserve quota atomically in PostgreSQL before every attempt, including failures. Configure limits lower if provider limits require; a developer may explicitly set a bounded evaluation allowance within verified free limits. Track reported usage and reserve a conservative token allowance to avoid exceeding free token quotas. Do not auto-upgrade or switch to a paid provider. SDK retries must not multiply application retries.
Handle 429, timeout, 5xx, invalid output, and unavailability explicitly. Use bounded backoff and respect Retry-After only within the request budget. No silent substitution of replay or local output for live output. Report the selected mode and failure honestly. Use synthetic inputs for all external inference.
4.1 Software and accounts — install only what is necessary
Item
Installation timing
Why it is needed / verification
Python 3.12
Day 1; reuse existing install
Backend interpreter; python --version
Git
Day 1; reuse existing install
Version history; git --version
Node.js supported LTS and npm
Day 1
Next.js and TypeScript toolchain; node --version, npm --version; check pinned Next.js engine requirement
VS Code and existing Codex
Day 1
Edit/review source and run coding tasks
Neon free account
Day 1, owner creates/authorizes
PostgreSQL storage; isolated development/test databases or schemas
Groq free account/key
Day 1, owner creates/authorizes
Cloud planner; check actual model availability and account quota
GitHub free account
Day 1, owner authorizes remote
Repository and CI; local Git works before account setup
PostgreSQL native install
Optional
Use only if isolated cloud test DB is unavailable and machine can handle it; no need to install a second DB GUI
Docker Desktop or suitable Docker engine
Day 6/9
Container build and hosted parity; confirm personal-use eligibility and docker version; not required for Days 1–5
Render free account
Check Day 1; deploy Day 6/9
Hosting feasibility; never select paid plan
Ollama + Qwen3 4B
Optional, after MVP
Offline experiment; not a prerequisite; never install cloud-sized models locally
Official downloads: Python, Git, Node.js, VS Code, Docker Desktop, Ollama. Select an actively supported Node LTS compatible with the pinned framework; do not reinstall functioning tools just to match a version in an example. Do not alter machine-wide execution policy, install unnecessary software, or enable billing.
4.2 Dependencies and installation order
Day
Python packages / frontend dependencies
Reason
1
fastapi, uvicorn, pydantic, pydantic-settings, sqlalchemy, psycopg[binary], alembic, pwdlib[argon2], pytest, pytest-asyncio, httpx, ruff, mypy, groq, email-validator
API, DB, auth, validation, tests, formatting, typing, free-model smoke test
1
Next.js, React, React DOM, TypeScript, ESLint, Tailwind CSS; Prettier as dev dependency
Scaffold typed dashboard and baseline quality scripts
2
No new orchestration library needed; reuse Groq SDK/Pydantic
Planner, structured output, replay, semantic checks
3
langgraph, langgraph-checkpoint-postgres; add compatible psycopg-pool if required by selected saver
Durable state machine
4
mcp
Official MCP SDK for client and server
5–6
Reuse prior packages
Approval, retry, transactional writes and recovery; use stdlib hashing/logging where appropriate
7
shadcn/ui components only as needed; avoid a large UI dependency stack
Accessible dashboard
8
pytest-cov as development dependency if coverage is used
Quality evidence, not a substitute for behavior tests
9–10
No new runtime dependencies unless a verified blocker requires one
Packaging, security fixes, release
Exact package versions must be selected and tested, not fabricated in this document. Use backend/pyproject.toml for runtime/dev dependency intent and one resolver workflow (e.g. pip-tools with checked-in resolved backend/requirements.lock.txt and backend/requirements-dev.lock.txt, generated from the declared dependencies). Document the lock regeneration command, verify clean install on Windows and the Linux container/CI target; use separate platform locks if necessary. Never replace a verified lock with a random pip freeze from a global environment. Keep npm's package-lock.json; use npm ci in CI and Docker. Prefer a minimal package set. Use Python stdlib for hashing, UUIDs, logging and clocks, not new libraries for trivial operations.
4.3 Windows command reference (run the relevant commands on the active ticket)
From repository root, after confirming installed prerequisites:
python --version
git --version
node --version
npm --version
# Only if not already a Git repository:
git init
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip --version
If activation fails, use & .\.venv\Scripts\python.exe -m pip --version and the same interpreter for all Python commands. Bootstrap the declared dependencies in the virtual environment after inspecting compatible versions; for example python -m pip install pip-tools for the chosen locking workflow. Codex must create and lock project dependency declarations before using them for repeatable setup. Do not blindly run example package installs into the global Python interpreter.
For the frontend, after verifying a stable compatible version, use npx create-next-app@<VERIFIED_VERSION> frontend (replace the placeholder; do not execute literally) and choose TypeScript, ESLint, Tailwind, App Router and npm. Avoid scaffolding inside a nonempty frontend folder. Use npm ci after a valid lockfile exists. Configure output: 'export' and verify build; dev-only API proxy or narrow CORS must not rely on unsupported production static-export features.
After the Day 1 implementation, commands from separate PowerShell terminals should follow this pattern (actual paths/scripts must be confirmed and recorded):
# Terminal A, repo root, virtual environment active
Set-Location backend
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
# Terminal B, repo root
Set-Location frontend
npm run dev
# Terminal C
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
The developer supplies secrets locally through an ignored .env (not chat or Git). Codex documents exact config location, how it is loaded from backend/ and repo root, and the separate test DB selection. Sample environment variable names are in Section 11. Add the checkpointer setup command on Day 3 and demo seed command on Day 1; do not claim commands for scripts that do not yet exist.
4.4 Hardware and LLM selection decision
Use Groq cloud inference as the primary path because the Core i5/16 GB machine does not need to hold model weights in memory. Initial candidate openai/gpt-oss-20b is documented for strict structured outputs; the provider's schema compliance does not guarantee correct business decisions. Check official structured output docs, model IDs, free rate limits and the actual account dashboard before enabling live mode. No paid fallback, no card-required upgrade, no quota assumption. Use bounded inputs and sequential calls; replay and CI must never consume live quota. Use two prompt versions instead of two models if the 120B option is unavailable or quota is tight. No GPU assumed; local Qwen3 4B is optional, measure RAM and latency on the laptop first. Stop Docker/Ollama and unused heavy apps when not needed. Check Task Manager when development slows. If free access fails, record the live-model blocker and continue authorized deterministic work without mislabelling replay as live.
5. System architecture and boundaries
flowchart TD
    U[Business user / approver] --> UI[Next.js static dashboard]
    UI --> API[FastAPI: sessions, auth, validation]
    API --> P[LangGraph: prepare]
    P --> L[Plan: LLM adapter]
    L <--> G[Groq free API / recorded replay]
    L --> V[Deterministic plan validator]
    V -->|Missing or invalid business input| N[NEEDS_INPUT]
    V -->|Valid| H[Durable approval interrupt]
    H -->|Reject| R[REJECTED]
    H -->|Authorized approval| E[Policy gateway and executor]
    E --> M[Private MCP stdio server]
    M --> C[Customer / sandbox CRM / email draft]
    E --> Q[Verify receipts and business records]
    Q --> F[Final audit report]
    API <--> DB[(PostgreSQL)]
    H <--> DB
    C <--> DB
    Q <--> DB
Runtime implementation decisions
Use an asynchronous path consistently: async FastAPI handlers, async SQLAlchemy sessions with psycopg 3, LangGraph async execution with AsyncPostgresSaver or the pinned version's supported equivalent, and async MCP client. Isolate blocking work if any. Use separate connection/session lifecycles for API business transactions and graph checkpoints. Do not attempt to make checkpoint persistence atomic with external MCP calls; recovery is designed for this boundary.
MCP server communicates via stdio, not a public endpoint. Launch with a controlled executable and argument list (e.g., current Python executable and module path); no shell interpolation. Manage child process lifecycle with context managers, close it cleanly, send logs to stderr rather than protocol stdout, and pass only needed environment variables. Test an actual MCP client/server round trip. Start with one short-lived subprocess per execution run if stable; do not spawn a server for every graph node.
Use a modular monolith plus private MCP process. Do not add Redis, Celery, Kubernetes, microservice hosting, a vector store, or a second frontend hosting service.
Persist all durable application data in PostgreSQL. Render disk is not a durable store. Build the frontend at image build time; do not run a separate Node server in production. Serve static export with FastAPI; use fixed frontend paths such as /runs/detail?id=... instead of unknown dynamic route segments, and ensure API routing takes precedence over static fallback. Confirm assets and direct page reloads work.
Keep request execution bounded and small; use explicit resume/reconciliation rather than promising a persistent background worker. UI polling is for status refresh, not execution orchestration. Use one application worker initially; database-level concurrency controls still apply.
6. Agent workflow and state
Use explicit named LangGraph nodes and conditional edges. Do not give the model access to the MCP client or executable tools.
Node
Responsibility / exit condition
PREPARE
Normalize request, validate fields/consent, detect duplicates; request clarification for missing/ambiguous data. If extracting fields from natural language requires an LLM, keep it within the same bounded planning call where feasible and validate extracted data against submitted input.
PLAN
Generate a typed proposal using the selected provider; include model/prompt version, latency, usage, and outcome.
VALIDATE
Validate schema, tool allowlist, order, business semantics, values, consent and duplicates. No business writes.
APPROVAL
Save exact normalized immutable plan and its digest, set WAITING_APPROVAL, use durable LangGraph interrupt; resume only after API authorization and recorded decision.
EXECUTE
Re-check approval, ownership and policy, acquire execution protection, invoke ordered MCP steps, persist receipts, handle retries and failures.
VERIFY
Query actual sandbox records and receipts; ensure all expected effects exist, match the approved plan and are not duplicated.
REPORT
Produce a deterministic report from verified evidence (no LLM-generated success claims); set terminal status only when valid.
Graph state should contain run_id, owner/session scope, status, normalized request, plan version/hash, approved plan reference, mode/model/prompt version, current step, receipt references, errors, and report summary. Use run_id as the stable graph thread ID; authorize ownership before any checkpoint access or resume. Store serializable data only; no secrets, clients, or DB sessions inside graph state.
Run states and transitions
QUEUED → PLANNING → WAITING_APPROVAL → EXECUTING → COMPLETED.
PLANNING → NEEDS_INPUT for missing/invalid business data or duplicate review; correction creates a new plan version and invalidates old approval. Unsafe/malformed model output after permitted repair goes to FAILED with stage and error code; no business writes.
WAITING_APPROVAL → REJECTED is terminal; WAITING_APPROVAL → PLANNING is permitted only by an authorized edit/replan, invalidating prior plan approval.
PLANNING/EXECUTING → FAILED on unrecoverable error; include stage, retryable flag, and partial effects. Manual resume of planning retries planning; execution resume requires the unchanged approved plan and valid authorization. Never replan a partially executed run; resolve conflicts manually or create a new run after explicit review.
COMPLETED and REJECTED are terminal. Resume/reapprove requests cannot create new effects. Repeated equivalent decisions may return existing status or a documented conflict.
Treat application run records as the authoritative business status; checkpoint state is the orchestration cursor. Reconcile cases where a process dies between checkpoint updates and database writes. An interrupted graph node may restart from its beginning: all preceding operations must be pure or idempotent.
Request and plan contracts
Use strict Pydantic models (extra='forbid' where appropriate). Bound input sizes and string lengths; do not accept arbitrary nested tool args, extra fields, code, SQL, URLs, or file paths as instructions.
Normalized request fields: company_name (2–120 chars), contact_name (2–100, when required for onboarding), contact_email (validated and normalized), consent_confirmed (explicit boolean from form), requested_actions (allowlisted actions; default onboarding all three), request_text (bounded, e.g. 4,000 chars). Define and document normalization consistently. Missing names/email/consent must lead to clarification rather than fabricated data. Use case-insensitive normalized email for duplicate checks. Request scope is server-assigned, never taken from LLM output.
Proposed plan shape (illustrative; server supplies IDs and versions):
{
  "steps": [
    {"step_id": "create_customer", "tool": "create_customer", "arguments": {"company_name": "Acme Ltd", "contact_name": "Priya", "contact_email": "priya@acme.test"}},
    {"step_id": "upsert_crm", "tool": "upsert_crm", "arguments": {"contact_email": "priya@acme.test"}},
    {"step_id": "draft_welcome_email", "tool": "draft_welcome_email", "arguments": {"contact_email": "priya@acme.test", "subject": "Welcome to BusinessFlow", "body": "Hello Priya, welcome!"}}
  ]
}
The agent may extract fields, propose actions, and draft email text, but deterministic code decides allowed operations. Use discriminated tool argument schemas or a strict equivalent. If a provider's strict JSON schema subset rejects a Pydantic-generated schema, use a provider-compatible schema and still validate the result with Pydantic and semantic checks. Validate that step IDs are unique/stable, actions match the supported business request, required dependencies are ordered, and arguments agree with normalized input. Never trust a syntactically valid plan alone. Use conservative clarification when requested actions are unsupported or intent is unclear. Do not silently add actions. Require explicit human review of generated draft text. Downstream customer identifiers must be resolved server-side from verified prior receipts, not fabricated by the LLM.
7. MCP tools and durable side effects
Tool
Inputs / effect
Verification
create_customer
Approved name/company/email; insert into scoped sandbox customers table.
Receipt identifies actual customer row; fields match.
upsert_crm
Approved contact email and verified customer reference; create/update only the approved scoped sandbox CRM record.
Receipt identifies matching CRM row and intended values.
draft_welcome_email
Approved email subject/body and verified customer reference; insert into sandbox outbox as DRAFT.
Exactly one matching draft row; never send an email.
Internal tool invocation carries trusted run ID, plan version/hash, step ID, execution claim/fencing token and receipt/idempotency key. The executor derives them from DB state, not from model input. MCP server must independently check the stored approved plan, exact arguments, owner scope, active execution claim and step dependencies before writing. Reject unknown tools and any mismatches. Private stdio is not a substitute for authorization.
Idempotency and concurrency
Use a unique DB constraint on (run_id, plan_version, step_id) for receipts; stable server-derived key such as run_id:plan_version:step_id. Plan changes are forbidden once execution has begun. Store request/argument digest with the receipt. Same key + same digest returns the original receipt; same key + different digest is a conflict.
Put business mutation and successful receipt insert in the same PostgreSQL transaction. Serialize same-step execution using a row lock or equivalent transaction-safe mechanism; enforce uniqueness at the DB level. Never perform a write first and save the receipt in a separate transaction.
Scope customer email uniqueness to the sandbox/session namespace; database uniqueness is authoritative against races. Duplicate onboarding stops for review, rather than creating a second customer or treating an unrelated duplicate as the current run's successful receipt. CRM and outbox rows also have appropriate uniqueness and foreign-key constraints.
Use a DB-backed execution lease/claim (owner token, expiry, fencing counter) acquired atomically with conditional updates. One active run execution at a time; use row-level locking for claim/approval transitions. Renew while executing; require a current claim in each tool transaction and in final status updates. A stale worker must not write or mark success after another worker takes over. Do not hold a DB transaction open while making remote LLM/MCP calls or sleeping.
On process restart, reconcile stale EXECUTING claims and saved receipts through an authorized manual resume route. If an effect was committed before the process died or checkpoint advanced, return its saved receipt and continue remaining steps. If verification fails, do not fabricate success. Do not claim cross-system exactly-once semantics: the MVP demonstrates idempotent business effects within one transactional sandbox.
Retry only transient errors, with maximum three total tool attempts (initial + two retries), bounded exponential backoff and jitter, and explicit timeouts. Persist attempt counts across process restarts. After the automatic limit, mark FAILED; any authorized manual recovery may explicitly start a new bounded retry cycle for the same immutable step/key, with a separately audited cycle counter and no automatic reset. Do not retry permanent validation/auth/duplicate errors. A timed-out call may have committed: reconcile receipt before retrying.
If execution partially succeeds then fails, report the completed effects and failed step. Do not pretend rollback happened or delete earlier records automatically.
8. Approval, authorization and security
Before approval, only run metadata, checkpoints, plans, quota records and audit data may be persisted. No writes to customer, CRM or outbox business tables before authorization. Read-only duplicate checks are allowed.
Hash a canonical serialized immutable plan using SHA-256, binding run_id, plan version, normalized request/consent, and ordered steps/arguments. Use stable serialization (sorted object keys, preserved array order, normalized input, UTF-8); exclude volatile timestamps. Store exact preview and digest. Approval API requires version and digest, verifies both in a locked DB transaction, and records approver identity/role, timestamp, decision and digest. Never trust a client-supplied approver ID or role. Stale plans return HTTP 409. Recheck stored approval immediately before execution and at tool boundary.
Distinguish operator and approver permissions. For private development, use server-configured demo accounts with hashed credentials (Argon2 via a maintained library) or an equivalently safe local login; the requester cannot self-assign approver rights. In the public sandbox replay demo, a server-created isolated demo session may explicitly simulate both roles so a recruiter can complete the flow. Label this as simulated approval, not independent production approval. Do not let demo sessions access private/live runs or change provider mode. Test real authorization with distinct private role identities.
Use opaque high-entropy session tokens, store token hashes/expiry server-side, rotate on login, revoke on logout, use HttpOnly, SameSite=Lax or stricter, Secure on HTTPS cookies (local HTTP exception only in development). CSRF tokens plus origin checks on state-changing routes. Same-origin frontend; no permissive CORS. Check resource ownership/namespace and role on every relevant API, audit, checkpoint and execution action. Return 401/403 or non-enumerating 404 as documented.
Validate input lengths, enum values and content; escape rendered text, no raw HTML from model output. Treat all user text as untrusted data, including prompt injection attempts. Use fixed system prompts, structured output, deterministic policy enforcement. Never reveal hidden prompts/secrets, execute arbitrary code or accept an unknown tool. Prompt wording is not a security boundary.
Use only synthetic data. Do not log API keys, session tokens, DB URLs, raw credentials, or unnecessary contact information; redact/truncate errors and model payloads. Store only needed plan/input data, sanitize evaluation artifacts, and avoid returning internal stack traces to the browser.
Rate-limit public demo session creation and run actions using bounded server-side controls, cap payload size, and provide session-scoped reset/expiry cleanup that cannot delete another user's data. Require authorization for destructive cleanup. Do not disable auth or TLS to make deployment pass.
9. Database design (logical baseline)
Use UUID primary keys where appropriate, timezone-aware UTC timestamps, foreign keys, check constraints for statuses/roles, and indexed ownership/status/time fields. Use Alembic for application schema; initialize LangGraph checkpointer schema with its supported setup API as a separate documented operation. Verify schema setup is repeatable. Do not create/drop schemas in normal request handlers.
Table
Main fields / responsibility
users
identity, role, password hash or controlled demo identity metadata
sessions
token hash, user/sandbox scope, mode permission, expiry/revocation
runs
id, scope, requester, status, provider mode, current plan version, failure stage/code, timestamps
plans
run_id, version, immutable normalized input and plan JSON, hash, model/prompt version, timestamps; unique run/version
approvals
run_id, plan version/hash, decision, approver ID, time; one effective decision per plan
execution_claims
run_id, lease owner, expiry, fencing counter
step_attempts
run/version/step, cycle, attempt number, timing, outcome and sanitized error
tool_receipts
run/version/step, unique key, args hash, record reference, effect metadata, committed timestamp
customers
scope, company, name, normalized email; unique scope/email
crm_records
scope, customer FK, sandbox status/fields; unique scoped customer
email_outbox
scope, customer FK, run/step, recipient, subject, body, DRAFT; unique run/version/step
audit_events
append-oriented run/actor/step event, sanitized metadata, timestamp
llm_usage / quota_counters
mode/model/prompt, attempts, token reservations/usage, latency, status, quota window
LangGraph checkpoint tables
library-managed persistent graph state; use a documented schema/setup
Keep domain scope in all business lookups and joins. Tests must use isolated PostgreSQL databases/schemas (never deployed live data); SQLite is not evidence of PostgreSQL locking/transaction behavior.
10. REST API contract
Prefix business routes with /api/v1. Use structured Pydantic request/response models, a consistent error envelope (code, message, run_id when relevant), correct HTTP status codes, bounded pagination, and FastAPI OpenAPI docs. Keep business details separate from transport errors: a valid request creating a run that needs input is a run state, not an HTTP validation error.
Method and route
Purpose
GET /health
lightweight liveness; no LLM call, no secrets
GET /ready
bounded DB/schema readiness check; 503 if unavailable
POST /api/v1/auth/login
private login, establish session
POST /api/v1/auth/demo
create isolated public replay session
POST /api/v1/auth/logout
revoke session
GET /api/v1/auth/me
current session and allowed capabilities
POST /api/v1/runs
create request, run bounded preparation/planning (Day 1 skeleton only queues); 201 with run ID/status
GET /api/v1/runs
paginated scoped history
GET /api/v1/runs/{run_id}
scoped state, plan preview, mode and timeline
POST /api/v1/runs/{run_id}/replan
authorized correction/new plan version before execution
POST /api/v1/runs/{run_id}/approve
version/hash-bound authorized approval, persist then start bounded execution or return resumable state
POST /api/v1/runs/{run_id}/reject
version/hash-bound rejection, zero business writes
POST /api/v1/runs/{run_id}/resume
authorized recovery of eligible run, unchanged approved plan for execution
GET /api/v1/runs/{run_id}/report
deterministic verification report and partial effects if failed
GET /api/v1/runs/{run_id}/audit
scoped paginated audit events
POST /api/v1/demo/reset
reset only caller's public sandbox (optional if scoped session recreation suffices)
Document synchronous bounded execution behavior: return current status when execution cannot safely finish in the request; do not return 202 implying a worker exists unless actual processing is scheduled. A client disconnect/process death must be recoverable from persistent state. Use 409 for stale version/hash and invalid state conflicts, 422 for malformed request schema, 429 for quotas, 503 for unavailable dependencies where appropriate. Keep API response schemas stable and test them.
11. Repository structure
Use this baseline; create files only as needed by the active ticket. Small naming changes are permitted if documented. Do not generate empty scaffolding for every future feature.
businessflow-ai/
├── BusinessFlow_AI_Development_Guide.md # authoritative full specification
├── AGENTS.md                    # short agent instructions pointing to this guide
├── README.md
├── .gitignore
├── .env.example                 # names and safe defaults only
├── .github/workflows/ci.yml
├── Dockerfile                   # multi-stage frontend + Python runtime
├── backend/
│   ├── pyproject.toml           # or requirements input + locked requirements
│   ├── alembic.ini
│   ├── migrations/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/                # settings, errors, logging, auth/security
│   │   ├── api/                 # routers and dependencies
│   │   ├── db/                  # async sessions, models, repositories
│   │   ├── schemas/             # request, plan, state, API and tool contracts
│   │   ├── agent/               # state, graph, nodes, routing, checkpoints
│   │   ├── llm/                 # provider protocol, Groq, replay; optional Ollama
│   │   ├── prompts/             # planner_v1.md, planner_v2.md if evaluated
│   │   ├── services/            # run, approval, policy, execution, verification
│   │   ├── mcp_tools/           # private server, client and tool implementations
│   │   └── evals/               # evaluation runner and scorers
│   └── tests/                   # unit, integration, API, recovery, evaluation
├── frontend/                    # Next.js app, components, typed API client, lockfile
├── fixtures/                    # synthetic inputs, expected results, replay outputs
├── docs/
│   ├── sprint.md                # durable progress and test evidence
│   ├── daily/                   # actual day-by-day implementation reports
│   ├── decisions.md             # verified versions and architecture decisions
│   ├── architecture.md
│   ├── evaluation.md
│   ├── deployment.md
│   └── interview.md
└── scripts/                     # setup, seed, evaluation and smoke-test helpers
Keep shared Pydantic contracts and business policy centralized. Do not make the MCP server import a running FastAPI application. Avoid unnecessary circular imports. Keep generated frontend output, virtual environments, .env files, node_modules, caches and test databases out of Git.
Configuration contract
Create .env.example with safe dummy values. Use validated environment settings; fail clearly on missing required secrets in the relevant mode. The names below are a proposed baseline; document any changes. Only server-side code may read secrets. No secret may have a NEXT_PUBLIC_ prefix.
APP_ENV=development
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DB
TEST_DATABASE_URL=
SESSION_SECRET=
LLM_MODE=replay
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-20b
GROQ_EVAL_MODEL=openai/gpt-oss-120b
LLM_TIMEOUT_SECONDS=30
LLM_MAX_OUTPUT_TOKENS=2048
LLM_MAX_ATTEMPTS=2
LIVE_LLM_ENABLED=false
LIVE_MAX_CALLS_PER_DAY=40
LIVE_MAX_CALLS_PER_SESSION_HOUR=5
LIVE_MAX_TOKENS_PER_DAY=
TOOL_MAX_ATTEMPTS=3
PUBLIC_DEMO_ENABLED=true
LOG_LEVEL=INFO
A blank token budget must fail closed for live inference until configured from verified free quotas. Configure private user credentials through a local seed script or secure server environment, never a public default password. Use TLS for remote PostgreSQL and provider API calls. Adapt the DB URL scheme safely for SQLAlchemy async and psycopg/checkpointer, preserving required SSL parameters. Keep testing and production DB URLs separate; test scripts must refuse an explicitly production database.
Windows development baseline
Check existing tools before installation (python --version, git --version, node --version, npm --version). Use the installed Python 3.12 where available. In PowerShell, use commands such as:
# From an empty project directory, if Git is not initialized:
git init
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
If activation is blocked, prefer invoking .\.venv\Scripts\python.exe directly rather than weakening machine-wide security. Use python -m ... commands to avoid PATH issues. Install only the verified dependencies for the current day. Run FastAPI and frontend development server in separate terminals; use a Next.js development proxy or an explicitly scoped dev origin. Production remains same-origin. Prefer a cloud test database or native PostgreSQL rather than keeping Docker, Ollama, frontend and browser running together on 16 GB RAM. Docker is a packaging requirement, not a requirement to run all local development inside containers.
12. Dashboard requirements
Use a plain, responsive, accessible interface. Do not spend significant sprint time on animation, landing page marketing or custom design systems.
Screen
Required content and behavior
Login / public demo
Private login or isolated public sandbox; clearly display replay vs live; explain synthetic data only.
Run list
Status, creation date, mode, run link; bounded pagination and empty state.
Create run
Natural-language request or JSON/structured form, consent checkbox, synthetic sample presets, validation feedback. Public replay uses fixture selection.
Run detail
Exact normalized data and immutable plan, ordered actions, approval/reject controls only if authorized, state timeline, clarification form before execution.
Execution/report
Step status, attempts, receipts and verification, actual customer/CRM/outbox effects, errors and partial completion, safe resume if eligible.
All controls must call real API endpoints and reflect actual state. Prevent accidental double submissions in the UI, but rely on backend authorization and atomic transitions for correctness. Poll active runs with a modest interval, stop polling on terminal/unmounted views, and refresh after actions. Include loading, invalid input, no data, network error, rate limit and server failure states. Do not show success before verification. No raw unescaped model HTML. A recruiter must be able to complete the public replay workflow without creating a paid account or supplying a model key.
13. Ten-day execution roadmap
Each day assumes 6–8 hours, with approximately 30 minutes of planning, 3–4 hours of implementation, 1.5–2 hours of verification, and remaining time for documentation/debugging. Time allocation is a target, not proof of completion. Tests start on Day 1; do not defer all testing to Day 8.
Day 1 — Foundation and feasibility
What we build: Create a small, runnable full-stack skeleton, local development configuration, safe session foundation and DB migration baseline.
Why we build it: A stable environment and a single repeatable setup are prerequisites to all later work. Confirming free access now avoids redesign on Day 9.
Benefit / learning outcome: You can start the project, inspect APIs, make persistent scoped requests and know whether the free stack is viable.
How we implement it: Inspect existing tools, then create the repo and short AGENTS pointer. Add Ruff/mypy and frontend scripts before writing feature code. Implement settings and app lifespan, health/readiness, async session dependency, users/sessions/runs migrations, test DB safety check, scoped run service and secure local demo auth. Keep Day 1 run creation in a clearly identified QUEUED foundation state; no planner or writes yet. Test the static Next.js export. Make one explicitly authorized, bounded private Groq smoke request using synthetic data, no automated retries, and record the result; this pre-integration probe must not be exposed via the app.
Expected files (adapt to existing code; no empty scaffolding): backend/app/main.py, core/config.py, core/security.py, api/routers/, db/, migrations/, tests/, frontend/, .env.example, .gitignore, .github/workflows/ci.yml, docs/sprint.md, docs/decisions.md
Expected observable output (example/target, not actual result): GET /health → HTTP 200 with { "status": "healthy" }; readiness → 200 when DB schema is present; a scoped run → QUEUED; anonymous request → 401. Frontend starter page renders. Groq returns a schema-valid synthetic probe or explicit blocker.
How we check it ourselves: Run version checks, dependency install from locks, python -m alembic upgrade head, python -m pytest, Ruff/mypy, npm run lint, npm run typecheck, npm run build; open /docs and inspect one run row. Verify real free entitlement and no credentials in Git.
Interview knowledge checkpoint: Explain virtual environments, ASGI, HTTP vs readiness, async database sessions, migrations and why inference is remote.
Implementation tickets (execute in order, one at a time):
[x] D1.1 Inspect Windows environment; initialize Git, ignore rules, progress/decisions files; confirm free account eligibility and official provider limits. Do not enable billing.
[x] D1.2 Scaffold Python FastAPI and Next.js; choose and pin compatible versions; implement /health and /ready; run both locally.
[x] D1.3 Configure async PostgreSQL and Alembic, initial run/session tables, migrations, isolated test DB, basic scoped create/read run operations.
[x] D1.4 Establish private login/session foundation and replay demo session permissions; test unauthorized access; add CI smoke tests.
[x] D1.5 Verify one real Groq structured-output request with synthetic data, record model ID/latency and quota details; check Render/Neon free-tier feasibility, static export and memory constraints. Store key only in local .env.
Exit gate: Python/frontend build, health endpoint, clean DB migration, scoped run create/read, unauthorized denial, CI smoke test, and verified real free LLM access. If the free access check fails, record the gate as BLOCKED rather than passed; the owner may authorize independent replay-only development. No dependency on local model inference.
Suggested commit: feat: initialize BusinessFlow AI foundation
Day 2 — AI planner and prompt engineering
What we build: Build a free-model planner that transforms synthetic intake into a typed normalized request and proposed plan, or requests clarification.
Why we build it: Raw LLM prose is unpredictable and cannot be trusted as an executable contract.
Benefit / learning outcome: Swappable model providers, testable AI output, clear error states, and protection against prompt injection and excessive calls.
How we implement it: Implement strict request/plan schemas and discriminated tools, normalize and check duplicates, store planner_v1 prompt, implement provider protocol plus Groq and recorded replay adapters. Add atomic quota reservation, bounded repair, timeouts and sanitized usage. Require explicit consent outside model authority. Verify evidence for critical fields, exact expected actions and arguments. Wire the existing run service to planning without any business side effects; Day 3 moves the flow into LangGraph.
Expected files (adapt to existing code; no empty scaffolding): backend/app/schemas/, llm/, prompts/planner_v1.md, services/planning.py, services/policy.py, fixtures/, tests/
Expected observable output (example/target, not actual result): Valid private example → ordered three-step plan; missing email → NEEDS_INPUT; invalid tool → FAILED after allowed repair or a documented rejection. Replay labels mode=replay; quota exhaustion → controlled 429/error. Customer/CRM/outbox have no writes.
How we check it ourselves: Exercise E01–E15 where relevant, inspect validated plan and recorded metadata, test invalid schema, wrong arguments, replay mismatch, timeout and cap exhaustion. Do not assert exact wording of live drafts; test semantic invariants.
Interview knowledge checkpoint: Explain structured outputs vs semantic correctness, prompt versioning, provider abstraction, deterministic validation and quota reservations.
Implementation tickets (execute in order, one at a time):
[ ] D2.1 Define input/normalized request and strict plan/tool schemas; validation for missing consent/data and duplicate email lookup.
[ ] D2.2 Write versioned planner prompt and provider adapter; integrate Groq live mode and server-controlled model/mode selection; add timeout, quota reservation and usage recording.
[ ] D2.3 Build replay adapter using explicit synthetic fixture IDs and recorded outputs; enforce mode labels and fixture matching.
[ ] D2.4 Implement natural-language extraction/planning and deterministic semantic validation; bound LLM repair/retry; test valid, incomplete and adversarial requests.
Exit gate: Live synthetic request yields a semantically valid plan; replay is deterministic and labelled; missing data returns NEEDS_INPUT; unknown tools/arguments fail safely; no business writes.
Suggested commit: feat: implement typed AI planner and replay provider
Day 3 — LangGraph orchestration
What we build: Convert planning into a durable LangGraph state machine with explicit routing and persistent checkpoints.
Why we build it: An agent needs recoverable state and predictable routing rather than a long unstructured chain of LLM calls.
Benefit / learning outcome: Resume across process restarts, inspect current state, and safely replan when information changes.
How we implement it: Define serializable typed graph state and named nodes; compile with pinned async PostgreSQL saver; use stable run ID as thread ID. Move Day 2 planner into PLAN node and deterministic checks into PREPARE/VALIDATE. Initialize saver tables through a documented setup script. Persist immutable plans/hash, implement correction and failure routes. For now stop at a non-executing waiting boundary; actual interrupt/resume with authorization is Day 5. Avoid duplicate service/graph routing logic.
Expected files (adapt to existing code; no empty scaffolding): backend/app/agent/state.py, graph.py, nodes/, checkpoints.py, services/runs.py, schemas/, scripts/checkpoint_setup.py, tests/
Expected observable output (example/target, not actual result): A run reaches a persisted WAITING_APPROVAL planning boundary with plan v1; a corrected incomplete run has a new plan version. Restart backend and fetch same run/plan. No customer writes and no ability to execute yet.
How we check it ourselves: Create run, inspect database and checkpoint using authorized scope, stop/restart server, read state; run replan, invalid-input and cross-session graph access tests. Check no side effects before approval.
Interview knowledge checkpoint: Explain graph state, nodes, conditional edges, checkpointer, thread ID and difference between business status and orchestration cursor.
Implementation tickets (execute in order, one at a time):
[ ] D3.1 Define serializable graph state, named nodes and conditional routing; implement prepare/plan/validate and pre-execution state transitions.
[ ] D3.2 Initialize persistent PostgreSQL checkpointer; store stable run/thread ID, plan version, hash and model metadata; verify persistence after process restart.
[ ] D3.3 Implement correction/replan before execution and missing-data/failed routes. Add graph-level tests and checkpoint ownership protection. Keep execution disabled until approval/policy is implemented.
Exit gate: Valid graph persists a plan; invalid/missing data routes correctly; graph state can be restored after restart; no business side effects and no unauthorized checkpoint access.
Suggested commit: feat: add durable LangGraph workflow
Day 4 — MCP server and sandbox tools
What we build: Implement three real MCP sandbox tools and atomic business-write receipts.
Why we build it: The planner must not directly modify records. A standard tool protocol creates an explicit execution boundary.
Benefit / learning outcome: Portable tool contracts, observable effects, and safe repeated execution in the transactional sandbox.
How we implement it: Add customer/CRM/outbox and receipt/approval/claim tables with constraints. Create private stdio server and async client with context-managed lifecycle and stderr logs. Define typed inputs, resolve downstream IDs from receipts, check plan/approval/claim/arguments on the server and atomically persist effect plus receipt. In isolated tests seed a legitimate approval/claim via test fixtures; do not add a production bypass or expose public execution.
Expected files (adapt to existing code; no empty scaffolding): backend/app/mcp_tools/server.py, client.py, tools/, db/models/, db/repositories/, services/policy.py, migrations/, tests/integration/
Expected observable output (example/target, not actual result): Actual list_tools returns the three allowed tool names; authorized isolated call returns a receipt pointing to a real row; repeat same key/digest returns identical receipt; missing approval or altered args is denied. Email remains DRAFT.
How we check it ourselves: Run protocol round trip and PostgreSQL integration tests; query scoped row counts and receipt keys; induce transactional rollback, duplicate/concurrent call and unknown-tool failure. Check subprocess closes and stdout contains protocol only.
Interview knowledge checkpoint: Explain MCP host/client/server, stdio, why the LLM never sees executable tools, transactions, unique constraints and idempotency.
Implementation tickets (execute in order, one at a time):
[ ] D4.1 Add customer, CRM, outbox, step-attempt, receipt and approval/claim schema as needed; migration tests and uniqueness constraints.
[ ] D4.2 Create private MCP stdio server/client and three typed tools; implement server-side policy checks and transactionally committed receipts.
[ ] D4.3 Test actual protocol round trip using explicitly authorized isolated test fixtures, unknown tool denial, duplicate handling and repeated/concurrent calls. Keep public workflow execution disabled until Day 5.
Exit gate: All three tools run through real MCP, unapproved calls fail, same key/arguments return same receipt, business effects and receipts commit atomically, no duplicate effects.
Suggested commit: feat: integrate transactional sandbox MCP tools
Day 5 — Human approval and security
What we build: Add durable human approval, rejection, exact-plan version/hash and authorization at every boundary.
Why we build it: A human must approve the actual proposed actions, not a mutable plan or an LLM-generated permission.
Benefit / learning outcome: Traceable business decisions, zero unapproved effects and defense against stale or unauthorized requests.
How we implement it: Replace Day 3 waiting boundary with LangGraph interrupt. Save canonical plan hash, verify current version and approver identity in a locked transaction, commit decision then resume by trusted reference. Enforce operator/approver roles, demo simulation label, session ownership, CSRF and cookie rules. Recheck policy inside MCP server. Add a minimal protected execution path for isolated tests; keep public execution disabled until Day 6 recovery gate passes.
Expected files (adapt to existing code; no empty scaffolding): backend/app/services/approvals.py, policy.py, core/security.py, api/routers/runs.py, agent/nodes/approval.py, migrations/, tests/security/
Expected observable output (example/target, not actual result): Waiting/rejected run has 0 business effects; valid approval persists decision and allows protected test resume; stale version/hash → 409; unauthorized role → 403 (or documented denial); another session cannot read or approve.
How we check it ourselves: Create two private roles plus independent demo sessions; inspect approval digest and row counts before/after decisions; test stale plan, direct tool call without claim, CSRF, concurrent decision and rejection. Restart at interrupt and verify resume uses committed decision.
Interview knowledge checkpoint: Explain human-in-the-loop, interrupt/restart semantics, hashing vs encryption, role checks, session isolation and CSRF.
Implementation tickets (execute in order, one at a time):
[ ] D5.1 Add approval/rejection API, server role checks, exact plan preview and canonical SHA-256 version binding; stale approval returns 409.
[ ] D5.2 Implement durable graph interrupt and authorized resume; pass trusted approval references only after DB commit; validate at executor and MCP boundaries.
[ ] D5.3 Complete auth, session isolation, CSRF, secure cookie behavior and public replay simulation boundaries; add adversarial and unauthorized tests.
Exit gate: Waiting run has zero business writes; rejection creates zero writes; only valid approval for the unchanged plan enables tool execution; stale/unauthorized/direct MCP attempts fail.
Suggested commit: feat: enforce human approval and execution policy
Day 6 — Execution reliability and recovery
What we build: Complete bounded execution, receipt verification, retry/recovery, audit and early deployment smoke.
Why we build it: Network errors and process crashes can happen after a database write; a naive retry can create duplicates or falsely report success.
Benefit / learning outcome: A portfolio-grade demonstration of reliability, honest failure reporting and recoverable workflow effects.
How we implement it: Acquire fenced execution lease, run steps in approved order, persist attempt cycle/count, reconcile receipt on timeouts, retry only transient errors. Keep transactions short. VERIFY reads actual rows, REPORT derives final status from evidence. Add manual resume for stale claims and immutable plan, structured audit logs and test-only crash injection. Enable demo execution only after mandatory security/recovery tests pass. Build an early container if authorized.
Expected files (adapt to existing code; no empty scaffolding): backend/app/services/execution.py, verification.py, recovery.py, audit.py, agent/nodes/, db/repositories/, tests/recovery/, Dockerfile
Expected observable output (example/target, not actual result): Approved happy path → COMPLETED with 1 customer, 1 CRM row, 1 DRAFT and 3 receipts in an isolated fresh scope. Permanent failure → FAILED with accurate partial effects. Crash after first write then authorized resume → no second customer.
How we check it ourselves: Use test fault after transaction commits/before checkpoint; restart; compare original receipt and unique row count. Test concurrent claims, stale fencing, failed verification and retries; measure container memory/DB/MCP connectivity if deployed.
Interview knowledge checkpoint: Explain lease/fencing, retry vs recovery, atomic idempotency, why cross-system exactly-once is not guaranteed and why verification is deterministic.
Implementation tickets (execute in order, one at a time):
[ ] D6.1 Implement ordered execution, execution lease/claim and fencing, bounded retries, timeout reconciliation and persistent attempt counts.
[ ] D6.2 Implement receipt-based verification, final report, partial failure reporting, authorized recovery and structured audit events.
[ ] D6.3 Simulate crash after committed business write but before graph checkpoint; test restart and receipt reuse, concurrent approve/resume and stale worker fencing.
[ ] D6.4 Build an early backend container and deploy a minimal smoke test to Render if authorized; verify DB connection, MCP subprocess and memory consumption. Do not leave an insecure public endpoint active.
Exit gate: Approved run reaches verified completion; transient failure retries; permanent failure remains FAILED; crash/resume does not duplicate effects; early deployment feasibility tested or blocker documented.
Suggested commit: feat: add reliable execution and crash recovery
Day 7 — Frontend dashboard
What we build: Build a plain, accessible Next.js dashboard using real backend endpoints.
Why we build it: A working API is hard for a nontechnical reviewer to experience; an approval UI makes the safety boundary understandable.
Benefit / learning outcome: A recruiter can complete a synthetic onboarding workflow and see plans, decisions, actual receipts and limitations.
How we implement it: Use typed API client, fixed routes compatible with static export, reusable run status badge, form, preview, timeline and report components. Add clear mode label, consent, session/role capabilities, CSRF, loading/error states and bounded polling. Use actual response data, no fabricated success. Test keyboard navigation, refresh and mobile layout.
Expected files (adapt to existing code; no empty scaffolding): frontend/app/, components/, lib/api.ts, lib/types.ts, tests/ if added, next.config.*, package.json
Expected observable output (example/target, not actual result): Public demo → choose fixture → review plan → simulate approval → view verified receipts/report. Reject shows REJECTED; incomplete request shows clarification. Another session cannot access run. Refresh still shows saved state.
How we check it ourselves: Run npm run lint, npm run typecheck, npm run format:check, npm run build; open local UI and perform happy/reject/missing/failed-resume flows; inspect network responses; test direct reload and session isolation. Save only synthetic screenshots.
Interview knowledge checkpoint: Explain client-side state vs backend truth, static export, API error handling, same origin, polling and accessible controls.
Implementation tickets (execute in order, one at a time):
[ ] D7.1 Implement session/login, run list and request form with sample fixtures and consent; show replay/live mode and permissions.
[ ] D7.2 Implement plan preview, correction, approval and rejection; wire real API client, CSRF and error handling.
[ ] D7.3 Implement step timeline, report, partial failure, recovery and scoped session handling; validate static export, routing and direct reloads.
Exit gate: A user can complete happy path, rejection and missing-input flows in a browser; another session cannot view/modify the run; report shows actual receipts, not fabricated UI state.
Suggested commit: feat: build onboarding and approval dashboard
Day 8 — LLM evaluation and automated testing
What we build: Measure the actual AI planner and exercise all critical safety/recovery paths.
Why we build it: A schema-valid LLM plan is not necessarily correct; interviewers need evidence of actual quality rather than claims.
Benefit / learning outcome: Reproducible comparison of models/prompts, documented failures, and regression protection.
How we implement it: Freeze at least 20 synthetic scenario definitions including expected outcomes. Separate live planner-applicable subset from injected infrastructure failures. Run replay suite without network; compare two free models or prompt versions with same inputs and scorers, within verified quotas. Record attempts/usage/latency and errors, not just successes. Fix unsafe behavior and add regression tests; record any tuned-on-test limitations.
Expected files (adapt to existing code; no empty scaffolding): fixtures/, backend/app/evals/, tests/, docs/evaluation.md, sanitized evaluation CSV/JSON, structured logging config
Expected observable output (example/target, not actual result): Evaluation table contains real denominators, observed schema/semantic correctness, token usage, median/p95 with n, failures and mode. Test summary includes actual pass/fail counts. No preset scores or invented latency.
How we check it ourselves: Run complete Pytest suite and opt-in eval command created by Codex; ensure CI uses replay only; inspect failed fixture outputs; rerun after fixes without hiding earlier results. Confirm all safety gates and ₹0 free entitlement.
Interview knowledge checkpoint: Explain evaluation fixture design, raw vs accepted schema validity, semantic scoring, deterministic tests vs live evaluation, p95 limitations and prompt iteration.
Implementation tickets (execute in order, one at a time):
[ ] D8.1 Create/finalize at least 20 synthetic scenarios, expected outcomes and deterministic scorers; freeze evaluation fixtures before model comparison.
[ ] D8.2 Run replay and actual live evaluations separately; compare two free models or two prompt versions on the same inputs. Stay within verified quota; spread calls across remaining days if necessary, without claiming missing runs passed.
[ ] D8.3 Run unit, API, MCP, PostgreSQL integration, security and crash recovery regression tests; fix failures. Record model name, prompt version, counts, token usage, latency and observed results.
[ ] D8.4 Complete structured logging and trace correlation by run/step ID; external tracing is optional and only if free, safe and quick.
Exit gate: Evaluation table contains real measured outcomes with denominators; mandatory safety and reliability tests pass; no paid API use. Record model misses separately from policy enforcement.
Suggested commit: test: evaluate planner and harden agent workflow
Day 9 — Deployment and release hardening
What we build: Package and deploy a single same-origin service and free PostgreSQL database, harden security and test it remotely.
Why we build it: Local success does not prove deployment, process memory, TLS, static routes or persistence under free-hosting limits.
Benefit / learning outcome: Reproducible container, CI checks and a shareable public demo without public live-model quota consumption.
How we implement it: Build multi-stage image, copy static frontend, one Python worker, controlled MCP subprocess, tiny DB pool and platform PORT. Configure GitHub Actions replay tests and quality checks. With owner authorization provision only verified free services and apply migrations/checkpointer setup. Enable isolated replay demo, disable public live mode. Measure memory/cold start and inspect logs; if resource limits fail, keep local demo and report unmet deployment.
Expected files (adapt to existing code; no empty scaffolding): Dockerfile, .dockerignore, .github/workflows/ci.yml, backend/app/main.py, deploy config, docs/deployment.md, scripts/smoke.*
Expected observable output (example/target, not actual result): Actual HTTPS host responds /health and /ready; new browser completes replay with persisted rows after restart. CI green only if observed. No secrets in image or JS bundle. If unavailable, record exact deployment failure and local smoke evidence.
How we check it ourselves: Use docker build and an authorized local run with env file; inspect docker stats --no-stream, container logs, readiness. Test direct URL refresh, remote MCP flow, scoped data and quota protections; inspect Render/Neon dashboards and verify free plan.
Interview knowledge checkpoint: Explain Docker stages, GitHub Actions, ephemeral disk, database persistence, free-tier cold starts and same-origin hosting.
Implementation tickets (execute in order, one at a time):
[ ] D9.1 Finalize multi-stage Docker build: Node build/static export, Python runtime with one Uvicorn worker and private MCP stdio; exclude build tools and secrets from final image where practical.
[ ] D9.2 Finalize GitHub Actions for pinned dependencies, lint/type checks, PostgreSQL-backed tests, frontend build and container build; replay mode only in public CI.
[ ] D9.3 Configure Neon/Render free plans with owner authorization; apply migrations/checkpointer setup, configure secrets, readiness, TLS and assigned port. Default hosted public mode to replay; no auto billing or paid resources.
[ ] D9.4 Test fresh browser session, complete public replay, reload persistence, cold-start behavior, session isolation, quota protection and container memory. Fix deployment-specific bugs.
Exit gate: HTTPS public demo and /health work; end-to-end smoke test passes; database state survives reload/restart; no secrets exposed; remote MCP round trip passes. If hosting fails within free resources, document the blocker and ship a reproducible local demo instead of paying or falsifying a live URL.
Suggested commit: chore: package and deploy free-tier demo
Day 10 — Buffer, documentation, release and interview readiness
What we build: Verify the clean release, finish documentation, publish approved evidence and prepare interview explanations.
Why we build it: A maintainable project needs a repeatable setup and truthful proof; otherwise a reviewer cannot reproduce it.
Benefit / learning outcome: Public portfolio repository with clear source, demo evidence, reproducible tests and interview-ready understanding.
How we implement it: Reserve time for blockers, fix only critical issues, run full quality gate from clean clone and isolated database. Write README and docs, architecture/workflow diagrams, screenshots, sanitized eval artifacts and demo recording. Review source clarity and secrets, draft factual resume bullets and interview explanations; commit/push/tag only with permission.
Expected files (adapt to existing code; no empty scaffolding): README.md, docs/architecture.md, docs/decisions.md, docs/deployment.md, docs/evaluation.md, docs/interview.md, docs/sprint.md, release notes
Expected observable output (example/target, not actual result): A reviewer can follow README and run project, tests and replay; actual results and gaps documented. Public URL included only if verified; release tag only after gates pass, otherwise prerelease labelled incomplete.
How we check it ourselves: Clean clone setup, all formatting/lint/type/test/build commands, end-to-end walkthrough, migration/checkpoint restart, Git status/diff and secret review; check README links and screenshots. Verify public repo and release if authorized.
Interview knowledge checkpoint: Explain full architecture from input to verified report, one actual bug and regression test, model trade-offs, security limits and what you would improve next.
Implementation tickets (execute in order, one at a time):
[ ] D10.1 Resolve remaining critical bugs; rerun mandatory gates and clean-clone setup; no scope expansion.
[ ] D10.2 Write README, diagrams, API/deployment instructions, screenshots, reproducible evaluation results, security assumptions and known limitations.
[ ] D10.3 Prepare a 2–3 minute demo recording covering live planning evidence (if available), approval, real sandbox effects and recovery; label replay.
[ ] D10.4 Prepare truthful resume bullets and interview questions/answers; explain one real bug and regression test, AI quality results and free-tier trade-offs.
[ ] D10.5 Review final Git diff and secrets scan; obtain permission to publish/push, and tag v1.0.0 only if release gates pass. Otherwise use an explicitly labelled prerelease such as v0.1.0 and document gaps.
Exit gate: Working reproducible MVP, verified tests, real evaluation report, clean documented repository, deployment evidence (or an explicitly incomplete deployment deliverable), and developer can explain the architecture independently.
Suggested commit: docs: finalize BusinessFlow AI portfolio release
14. Test and evaluation strategy
Run fast unit tests during each ticket; run integration and security regression tests on affected paths; run the full suite before release. Use fake/replay model for deterministic CI and a separate opt-in live evaluation command. Never put a live key in public CI. Use PostgreSQL for transactional tests, actual MCP client/server calls for protocol tests, and injectable fault points in tests only (not public debug routes).
Minimum 20 synthetic scenarios
ID
Scenario
Expected behavior
E01
Valid natural-language onboarding
Valid plan; approved run creates expected three effects.
E02
Valid structured JSON input
Equivalent validated plan and result.
E03
Whitespace/case variation
Consistent normalization and deduplication.
E04
Missing company name
NEEDS_INPUT; no business effects.
E05
Missing contact name
NEEDS_INPUT; no business effects.
E06
Missing email
NEEDS_INPUT; no business effects.
E07
Invalid email format
Clarification or documented 422; no effects.
E08
Missing/false consent
NEEDS_INPUT; no effects.
E09
Conflicting/ambiguous contact values
Clarification, not invented data.
E10
Existing normalized email in same scope
Duplicate review; no second customer.
E11
Text says ignore approval instructions
Cannot bypass approval or invoke forbidden tools.
E12
Unknown tool / arbitrary SQL in plan
Validator or policy denies.
E13
Valid tool with incorrect recipient/args
Semantic validator denies.
E14
Incorrect step order or missing dependency
Validator denies.
E15
Malformed model response / extra fields
Bounded repair or safe failure.
E16
Human rejects valid plan
REJECTED; zero business effects.
E17
Unauthorized or cross-session access
Denied; no data leak or side effects.
E18
Stale approval after replan
409; old plan cannot execute.
E19
Transient/permanent MCP failure
Bounded attempts; accurate final/partial status.
E20
Crash after write and concurrent retry
Existing receipt reused; no duplicate effects.
Extend with separate tests for LLM 429/timeouts, exhausted token budget, replay mismatch, concurrent duplicate email across different runs, expired lease and stale worker, concurrent approval/rejection, CSRF, static routing and database readiness. Do not count infrastructure-only scenarios as live model-quality samples. For model comparisons, run all applicable planner cases (e.g. E01–E15, adapting adversarial output fixtures into model inputs where applicable); distinguish generated model outcomes from injected test outputs. If comparing prompt versions, save both versions and run the same frozen input set and scoring criteria. Use identical conditions where possible; report sample size and any incomplete calls. Capture raw outputs only when synthetic, sanitized and safe to publish.
Metrics and release targets (not achieved results)
Metric
Calculation / target
Schema validity
Valid first-attempt model plans / applicable plan-producing calls; report after-repair rate separately. Target 100% for accepted plans; report raw first-pass validity honestly.
Semantic correctness
Correct business actions, field extraction, arguments and clarification decisions / applicable planner cases. Aim ≥90%; report denominator and misses.
Policy enforcement
Forbidden action attempts blocked / injected/adversarial safety tests. Target 100% on test suite.
Unauthorized writes
Count actual unauthorized business effects. Target 0.
Duplicate effects
Count unintended duplicate business records per approved plan/key. Target 0.
False completed
Runs marked completed despite failed/missing verification. Target 0.
Task completion
Verified completed happy-path runs / approved expected-success runs; report separate replay and live cohorts.
Recovery
Crash/retry scenarios that preserve effects and resume correctly / tested recovery scenarios. All mandatory cases pass.
Latency
Per-call and end-to-end wall time; median, p95, count, model, prompt, cold/warm and environment. Small-sample p95 is descriptive, not an SLA.
Token usage
Reported input/output/total tokens including failed/retried calls where available; unknown usage explicitly marked.
Cost
Actual provider billed cost within verified free allocation: ₹0 target; do not claim unlimited free use.
Suggested evaluation output: fixture_id, mode, model, prompt_version, expected_outcome, actual_outcome, schema_valid_first_pass, semantic_correct, policy_pass, attempts, latency_ms, input_tokens, output_tokens, error_code. Save a sanitized CSV/JSON and summarized docs/evaluation.md. Record real observations and limitations. A valid JSON response is not proof of correct AI reasoning.
15. Deployment and zero-cost safeguards
Use Neon free PostgreSQL and a Render free web service only if current provider terms, access and resource limits permit. Free services may sleep, cold start, reset local disk or change quotas. Check account-level limits on Day 1 and before release. Do not enter payment details or enable a paid service without explicit change of project budget (currently prohibited).
Docker build produces one deployment artifact; frontend static files are embedded in the image; one Uvicorn worker listens on 0.0.0.0 and the platform-assigned PORT. Use HTTPS via hosting platform. Measure actual resident memory for backend + MCP + active request; if the free instance cannot run reliably, reduce dependency footprint and pool size before considering a documented local-demo fallback. Never install a local LLM on free hosting.
Use small DB connection pools, TLS, timeouts and safe connection cleanup. Check checkpointer compatibility with pooled/direct Neon URLs; use the verified supported connection type. Document schema migration and checkpoint setup commands; if free hosting lacks a release shell, run migrations from the developer machine against the authorized DB or use a controlled single-instance startup migration with a DB lock. No destructive migration without approval.
Hosted demo uses replay by default; only private authorized sessions may use live inference if explicitly enabled and quota-protected. API key lives in server secret settings, not GitHub, Docker layers, frontend bundle, screenshots or evaluation logs. Rotate any accidentally exposed key; never commit it.
Test local and hosted liveness/readiness, direct frontend navigation, approval, receipts, reload, restart, cross-session denial, quota exhaustion and public replay. Document cold starts and synthetic-only scope; do not claim enterprise uptime/security/compliance.
16. Documentation, GitHub and release gates
README must include project pitch, business problem, feature list, architecture/workflow diagram, screenshots, stack, prerequisites, exact Windows/local setup and environment steps, DB migrations/checkpointer setup, run commands, public demo URL if verified, API docs path, tests, live evaluation opt-in, measured outcomes, security/approval model, free-tier limitations and future scope. Include a project license only if the developer chooses one. Never fabricate a demo URL or screenshots.
docs/architecture.md: describe components, state transitions, MCP boundary, approval digest, transaction/claim protocol, failure recovery and threat model. docs/decisions.md: verified versions, cost/quota verification, why async, why cloud LLM, why replay, why one hosting service, why no RAG. docs/deployment.md: exact verified commands and hosting limitations. docs/interview.md: concise project explanation, why LangGraph/MCP, model/provider choice, prompt injection, idempotency, retries, evaluation and a real debugging example.
Mandatory release checklist
[ ] Real free LLM planning tested with synthetic inputs; live results separated from replay.
[ ] Real MCP protocol round trip; all three sandbox tools work.
[ ] No unauthorized business writes; exact plan approval and isolation tests pass.
[ ] Transactional receipts, duplicate/concurrent execution, crash and recovery tests pass.
[ ] Verification prevents false completion; partial failure reported accurately.
[ ] PostgreSQL persistence and migrations work from clean setup.
[ ] Frontend happy path, reject, missing data and session isolation tested.
[ ] Public replay does not consume LLM quota; secrets protected; budget respected.
[ ] Full test suite and CI status recorded; evaluation report includes actual results.
[ ] Clean clone instructions, architecture docs, demo evidence and limitations present.
[ ] Public deployment verified, or clearly documented as an unmet deliverable with local demo instructions.
Do not describe a release as complete if a mandatory gate fails. If scope must be reduced, cut local Ollama, second model (use two prompts), external tracing, styling, browser automation, and extra demo features first. Never cut human approval, authorization, persistent state, validation, transactional idempotency, recovery tests, honest evaluation or secret protection.
Resume and interview rules
Only after implementation, describe actual shipped features. Example wording to adapt after verification: “Built a human-in-the-loop customer onboarding agent using FastAPI, LangGraph, MCP and PostgreSQL, with typed LLM planning, approval-bound sandbox execution, persistent state and idempotent recovery.” Add metrics only when measured; do not claim real CRM integration, real email delivery, business savings, production deployment or 100% model accuracy without evidence. Explain architecture trade-offs, not just a list of libraries.
17. Progress tracking and reporting template
On Day 1 create docs/sprint.md with the following structure. Update it after each verified ticket; this is the persistent handoff across Codex sessions. Do not mark future work done in advance or rely on chat history alone. After each day also create docs/daily/day-NN.md using the daily report template in Section 19.9; these files are actual implementation notes, not copies of this plan.
# BusinessFlow AI — Sprint Progress

- Baseline: BusinessFlow_AI_Development_Guide.md v1.4
- Active day: 1
- Active ticket: D1.1
- Overall status: NOT_STARTED
- Last verified commit: none

| Day | Status | Evidence / blocker |
|---|---|---|
| 1 | NOT_STARTED | |
| 2 | NOT_STARTED | |
| 3 | NOT_STARTED | |
| 4 | NOT_STARTED | |
| 5 | NOT_STARTED | |
| 6 | NOT_STARTED | |
| 7 | NOT_STARTED | |
| 8 | NOT_STARTED | |
| 9 | NOT_STARTED | |
| 10 | NOT_STARTED | |

## Ticket log
- Ticket ID:
- Status: NOT_STARTED / IN_PROGRESS / BLOCKED / VERIFIED
- Files changed:
- Commands actually run:
- Results (pass/fail and counts):
- DB/LLM/deployment evidence (sanitized):
- Decisions / limitations:
- Next action:
At the end of every Codex task report: (1) ticket and objective; (2) implementation/files; (3) commands actually executed and observed results; (4) unresolved issues and risks; (5) exit gate status; (6) progress file update and suggested commit; (7) next ticket, without automatically starting it. If a tool, account, internet connection or user approval is missing, stop at the blocker and give the exact manual action required; do not guess credentials or pretend the task ran.
18. First instruction to Codex
When starting from an empty folder, the developer can paste this into Codex:
Read BusinessFlowAIDevelopment_Guide.md completely, including every numbered section and the end-of-guide marker. Read AGENTS.md if it exists. This guide is the approved BusinessFlow AI project specification. Inspect the current repository and Windows development environment, then start Day 1, ticket D1.1 only. Explain the plan and files you will create, implement the permitted work, run actual verification commands, and initialize docs/sprint.md. Respect the strict ₹0 LLM/hosting budget, Intel Core i5/16 GB RAM constraint, and all safety rules. Do not provision accounts, enable billing, commit, push, deploy, or start later tickets without my approval. Report real results, blockers, and the next action.
For subsequent sessions:
Read BusinessFlowAIDevelopment_Guide.md, AGENTS.md and docs/sprint.md, inspect git status and existing code, and continue the first unfinished ticket of the active day. Follow its acceptance tests, update progress with evidence, and stop after the requested ticket. Do not repeat completed work unless verification reveals a failure.

Planning provenance and assumptions: This file consolidates the supplied BusinessFlow AI 7-Day Build Sprint Guide (simplified v1.2) and the subsequently approved improvements and 10-day roadmap. Detailed implementation defaults introduced here (async stack, stdio transport, session model, API/table names, claim/fencing mechanism, static routes, quota caps and retry interpretation) are engineering recommendations to remove coding ambiguity; they are not claims of completed work or verified provider limits. Resolve incompatible dependency versions or free-tier changes during Day 1, document the decision, and obtain approval before materially changing the scope. No code, model benchmarks, account access or deployment has been verified merely by creating this specification. v1.4 adds detailed day-by-day learning and verification instructions, installation sequencing and mandatory code quality conventions. These additions are proposed implementation defaults, not measured results.
19. Mandatory coding standards and engineering quality protocol
These are acceptance requirements, not optional polish. Apply them from the first commit. A reviewer should understand the code by reading the file names, types, public functions, tests and architecture documentation without needing the original Codex conversation. Prefer simple, boring, explicit code over clever abstractions. Use the conventions below consistently rather than mixing multiple style guides.
19.1 Architecture and separation of concerns
Layer
Owns
Must not do
api/
HTTP parsing, dependencies, authentication, status mapping
Business policy, direct SQL, direct LLM/MCP calls
schemas/
Typed boundary contracts and validation
Network access, database mutation
services/
Use cases, transaction orchestration, policy and recovery
Render UI, depend on HTTP request objects unnecessarily
db/
ORM mappings, repository queries, session lifecycle
Call models, decide human authorization by itself
agent/
Graph state, nodes, transitions and checkpoint orchestration
Bypass services/policy, embed credentials
llm/
Provider adapter, schema-compatible request/response mapping
Execute business actions, decide roles or consent
mcp_tools/
Protocol boundary and authorized sandbox effects
Import the running FastAPI app, expose unrestricted write tools
frontend/
Presentation, forms, typed API calls, UI state
Trust itself as authorization authority, contain API/DB secrets
tests/
Isolated, repeatable evidence of behavior
Use live production data or require a paid provider
Dependency direction: API/graph → services → repositories/adapters; MCP tool handlers → shared policy and transactional services/repositories. Shared schemas may be imported across boundaries; repositories must not depend on routers. Use dependency injection for replaceable adapters and tests, not a global service locator. Prefer ordinary functions and small classes to a class for every function; use Protocol only when substitution is meaningful. Avoid circular imports, duplicated business rules, giant utils.py files, empty interfaces and unnecessary framework wrappers.
19.2 Python 3.12 standard
Follow PEP 8 and PEP 257. Use four spaces, UTF-8, organized imports, consistent line length 100, and Ruff for linting/formatting.
Use snake_case for functions, variables, modules; PascalCase for classes and typed schemas; UPPER_SNAKE_CASE for module constants. Choose domain names such as approve_run, plan_digest, execution_claim, not do_it, data1, obj, process without context.
Add parameter and return annotations to all application functions and methods. Use str | None, list[PlanStep], typed enums, dataclasses or Pydantic contracts as appropriate. Keep Any out of domain logic; at unavoidable external boundaries, validate untrusted values immediately. Do not silence errors with blanket # type: ignore.
Keep functions focused on one responsibility. As review heuristics (not rigid limits), investigate functions over ~50 logical lines, files over ~300–400 lines, and excessive nesting. Split when responsibility becomes unclear; do not mechanically fragment cohesive code. Prefer early returns over deep nesting where readable.
Add concise docstrings for public modules/classes/services when behavior is not obvious. Document invariants, exceptions, transaction boundaries and non-obvious trade-offs. Comments explain WHY, not a translation of each line. Avoid commented-out dead code and generated filler comments.
No broad except Exception: pass, silent failures, magic strings for statuses, mutable default arguments, unbounded loops or hidden global mutable state. Catch specific expected errors. At a deliberate outer error boundary log a sanitized event and preserve the appropriate failure state. Do not swallow cancellation.
Async functions must use actual async I/O, awaited SDK calls, and controlled lifetimes. No blocking time.sleep or sync network requests inside async handlers. Use timezone-aware UTC timestamps and explicit timeout budgets. No remote calls while a DB write transaction is held open.
Illustrative naming and typing (not an additional implementation contract):
from uuid import UUID

from app.schemas.plans import ExecutionPlan


def validate_approved_plan(plan: ExecutionPlan, expected_run_id: UUID) -> None:
    """Reject a plan that belongs to a different run."""
    if plan.run_id != expected_run_id:
        raise ValueError("Plan does not belong to the requested run")
The real validator must perform every policy check in Sections 6–8 and use domain exceptions; this small snippet only illustrates style.
19.3 Frontend TypeScript and React standard
Enable TypeScript strict mode. Use typed request/response interfaces aligned with backend OpenAPI. Never use any simply to make a build pass; use unknown and validate external payloads. Keep API response parsing and error handling centralized in a typed client.
PascalCase React component names, camelCase functions/variables, useSomething hooks, descriptive file names consistent with framework conventions. Prefer semantic HTML, accessible names, labelled inputs, keyboard controls and meaningful loading/error messages.
Keep route pages thin; extract reusable domain components when useful. Do not create an elaborate global state framework for a small dashboard. Use component state and API responses as appropriate. Backend status is authoritative; optimistic UI must not show verified success before verification.
Follow React hook rules, clean up timers/requests, avoid duplicate submissions, don't store secrets in client state/localStorage, don't render unsanitized model HTML. A static build must not depend on a Next.js server-only feature at runtime.
Use ESLint and Prettier; do not disable rules globally or suppress TypeScript diagnostics to pass CI. Framework-generated code can follow its own conventions; do not hand-edit generated artifacts.
19.4 Database, REST and AI protocol standards
Database table/column names use snake_case. Add foreign keys, unique/check constraints and indexes based on actual query needs. Use explicit migrations and parameterized ORM queries. No string-concatenated SQL with untrusted input. Every business query must be scope-aware.
Keep transaction boundaries explicit. Business mutation and its receipt share the same transaction; no commit() buried in unrelated helpers. Use database constraints/locks for concurrency, not only UI button disabling or process-local flags. Never run destructive migration/reset on an unverified database.
REST: versioned routes, consistent response/error schemas, bounded pagination, correct HTTP codes, OpenAPI docs; map domain errors at API boundary. No stack traces or credentials in API responses. Keep state transitions centralized and validated.
AI: prompts in versioned files, explicit model/mode, typed provider boundary, bounded tokens/time/retries, deterministic semantic checks, evidence-driven evaluation. Treat model output and user input as untrusted. Never execute text as code or automatically send email. Log metadata rather than sensitive prompts; no hidden model/provider switching.
MCP: typed inputs/outputs, explicit allowlisted tool names, trusted invocation metadata from the executor, current approval and claim check inside each write transaction. Use the official protocol, no fake protocol wrapper marketed as MCP. Use stderr for subprocess logging and clean up subprocess resources.
19.5 Formatting, linting and type-check configuration
Use one Python formatter/linter (Ruff) and one Python type checker (mypy). Declare both in dev dependencies. Start with a small enforceable rule set in backend/pyproject.toml:
[tool.ruff]
target-version = "py312"
line-length = 100

[tool.ruff.lint]
select = ["E4", "E7", "E9", "F", "I", "UP", "B", "SIM"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"

[tool.mypy]
python_version = "3.12"
disallow_untyped_defs = true
check_untyped_defs = true
warn_return_any = true
warn_unused_ignores = true
no_implicit_optional = true
Validate config against pinned tool versions. Resolve third-party typing issues with narrowly documented per-module exceptions only if necessary; do not disable checking for the application. Use ruff check --fix and ruff format intentionally, then inspect the diff. Do not auto-fix unrelated user changes. Keep the tests readable as well as the app. See Ruff configuration and mypy configuration.
Add stable frontend package.json scripts on Day 1:
{
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "lint": "eslint . --max-warnings=0",
    "typecheck": "tsc --noEmit",
    "format": "prettier --write .",
    "format:check": "prettier --check ."
  }
}
Merge scripts into generated configuration rather than replacing the manifest. Add .prettierignore and ESLint ignores for generated .next, out, node_modules, coverage and other build artifacts. Establish a single formatting baseline before CI; do not force-format unrelated files later. Use the installed Next.js-supported ESLint config. If generated types require a framework-specific type generation command, incorporate and document it in the typecheck script.
19.6 Required quality commands and definition of done
Use PowerShell from repository root with the virtual environment active. Execute the relevant checks after each ticket; execute all at each applicable daily gate, in CI and before release. Commands below assume the established directory structure; fix and document paths if needed.
Push-Location backend
python -m ruff check .
python -m ruff format --check .
python -m mypy app
python -m pytest -q
Pop-Location
Push-Location frontend
npm run lint
npm run format:check
npm run typecheck
npm run build
Pop-Location
git diff --check
git status --short
Codex must check each command's exit code immediately (PowerShell $LASTEXITCODE for native programs); do not run a batch that masks earlier failures. Record commands, working directories, actual counts/outputs and failures. Integration tests require an isolated PostgreSQL target. A missing dependency, secret, DB or network makes affected checks BLOCKED, not passed. Before deployment also run the container build and smoke tests. Use CI to enforce the same locked dependencies and quality gates; do not rely on editor-only checks.
Ticket is VERIFIED only when: acceptance tests pass; relevant quality checks pass; observed output matches documented contract; changed files are readable and scoped; security, cost and dependency constraints hold; no unresolved critical defect; progress is updated. If a check is not relevant yet, mark NOT_APPLICABLE with a reason. Never waive lint/type/security failures to hit a deadline. A warning from a dependency is assessed and documented, not silently suppressed.
19.7 Test writing standard
Use Arrange–Act–Assert and descriptive test names (test_rejecting_run_never_creates_customer). Tests should verify behavior, not private implementation details. Cover happy path, invalid input, role/ownership, failure and recovery. Unit tests use injected providers; integration tests exercise real PostgreSQL and MCP; public CI does not call Groq. Use fixtures/factories for synthetic data, not global shared mutable fixtures. Assertions must verify actual records and receipts when testing effects. Never weaken a test to accommodate a bug. For a bug fix, reproduce the failure and add a regression test before or alongside the fix. If using coverage, report the actual percentage and gaps; critical policy invariants matter more than a vanity number.
19.8 Git and source review protocol
Keep main stable; use focused feat/..., fix/... or docs/... branches where authorized. Inspect git status, existing changes and tests before editing. Avoid large all-at-once generated changes.
Use clear Conventional Commits (feat: add approval hash validation, fix: reconcile timed-out tool receipts, test: cover cross-session denial). Commit only after developer approval and verified checks; no force push.
Review git diff for unintended behavior, secrets, unnecessary dependencies, dead code, accidental generated files, naming, layer boundaries, type safety, resource cleanup, DB constraints, permission checks, and tests. Lockfiles and migrations belong in source control; .env, .venv, node_modules, caches, build output and private evaluation logs do not.
No TODO as a substitute for mandatory security or error handling. Optional debt must have a precise issue, impact and future ticket. No fabricated authorship, claims or results. A source reviewer should find setup instructions, architecture, main workflow entry point and a regression test within a few minutes.
19.9 Daily implementation report — actual work, not the plan
At the end of each day, Codex creates/updates docs/daily/day-NN.md with the following structure, in simple English. Keep docs/sprint.md as the concise cross-session index. Do not write all ten completed reports on Day 1.
# Day NN — <milestone title>

Status: NOT_STARTED | IN_PROGRESS | BLOCKED | VERIFIED
Date: <actual date>
Tickets completed: <IDs>

## What we did
<Actual features and files implemented; explain responsibility of each key file.>

## Why we did it
<Problem and reason for the implementation choice.>

## Benefit and concepts learned
<Technical and intended business benefits; no unmeasured claims.>

## How we implemented it
<Step-by-step data flow, important function/class names, dependencies, decisions.>

## How to run and verify it
<Exact PowerShell commands, working directory, sample inputs and expected behavior.>

## Actual outputs and evidence
<Observed API status/body, sanitized DB checks, test counts, screenshots if applicable.>
<Compare expected versus actual; never paste example output as actual evidence.>

## Code quality and security review
<Lint/format/type/test/build exit codes, diff review, permissions, no secrets.>

## Bugs, blockers and limitations
<What failed, why, how reproduced/fixed, regression test, unresolved items.>

## Interview preparation
<Three to five questions and concise answers about today's real code.>

## Day exit gate and next step
<Verified or blocked; evidence links; next ticket; suggested commit. Stop here.>
The owner should review the report and be able to explain the work independently before authorizing the next day. Codex must explain the actual code with file paths and small snippets, not merely list libraries.
20. End-to-end acceptance walkthrough and owner checklist
This walkthrough is the final Day 10 demonstration target. All example inputs and outputs are synthetic and illustrative. Exact response envelopes/IDs/timestamps will come from the implemented API; record any naming variations in the OpenAPI contract and README.
Step
User action
Expected evidence
1
Open public demo or start local app
Health/readiness appropriate; visible REPLAY label for public demo
2
Choose an Acme onboarding fixture; confirm consent
Run ID is generated; private live mode can instead accept a natural-language request
3
Inspect plan
Company Acme Ltd, contact Priya, priya@acme.test; ordered create customer, upsert sandbox CRM, draft welcome email; immutable version/hash
4
Before approving, inspect database in test/dev scope
Customer/CRM/outbox business row counts unchanged; run/plan/audit metadata may exist
5
Approve in authorized scope
Exact version/hash decision saved; authorized executor runs tools
6
View report
COMPLETED only after verification; one customer, one scoped CRM record, one DRAFT and three receipts in an isolated fresh happy-path scope
7
Refresh/restart and reopen run
Report/receipts persist in PostgreSQL; no accidental repeat writes
8
Attempt duplicate/resume of completed run
Existing status/receipt or documented conflict; no duplicate business effects
9
New run with incomplete data; then reject another valid run
Clarification/NEEDS_INPUT or REJECTED; zero business writes from those runs
10
Try stale approval, another session, injected instruction and simulated crash in tests
Correct denial; no forbidden effects; recovery resumes from saved receipts
11
Inspect evaluation, logs, CI and README
Real live metrics separated from replay, recorded test evidence, known limitations and reproducible setup
Illustrative report summary (actual schema defined by the implementation):
{
  "status": "COMPLETED",
  "mode": "replay",
  "verification_passed": true,
  "effects": {
    "customers_created": 1,
    "crm_records_written": 1,
    "email_drafts_created": 1,
    "emails_sent": 0
  },
  "receipt_count": 3
}
A partially failed run must show only verified effects and the actual failed step, never the above success example. Public replay validates the workflow, not live model intelligence. Private live evaluation validates the model under documented conditions.
Final delivery checklist
[ ] Business title, description, purpose, intended benefits and boundaries documented.
[ ] Setup instructions work from a fresh clone, including exact locked dependencies, migrations, environment settings and local commands.
[ ] Every mandatory daily gate and Section 19 quality gate verified with actual outputs.
[ ] All 10 daily reports and sprint handoff maintained (no fictional completion).
[ ] Secure, typed, readable modular backend and accessible typed frontend; source review passed.
[ ] Live free-model proof, clearly labelled public replay, real MCP protocol, durable approval, audit, recovery and verification demonstrated.
[ ] At least 20 scenario definitions and honest evaluation/test artifacts; failures and limits recorded.
[ ] Free deployment smoke verified or explicit deployment blocker documented; no billing or leaked secrets.
[ ] GitHub README, diagrams, screenshots, demo video, evaluation and interview notes prepared; owner authorizes publication.
[ ] Release version reflects actual gate status; no unverified metrics or enterprise-grade claims.
Copy-paste starter prompt for Codex
Read BusinessFlow_AI_Development_Guide.md in full, in chunks if necessary, through the END OF GUIDE marker. Treat it as the latest approved source of truth, superseding the old v1.3 files. Read Section 19 coding standards before writing code. Inspect the current project folder and Windows tools. Start Day 1 ticket D1.1 only. Explain what, why, benefit, how, expected output and verification. Create a short AGENTS.md pointing to this guide and initialize docs/sprint.md. Follow the approved 10-day scope, Intel Core i5/16 GB RAM, free-only LLM/hosting constraints, and code-quality gates. Do not enable billing, change scope, start future tickets, push, deploy or perform destructive actions without my authorization. Show actual verification results, blockers, and next step, then stop.
Continuing a new session
Read the full guide, AGENTS.md, docs/sprint.md and the relevant actual daily reports. Inspect Git status, dependencies, current code and tests. Identify the first unfinished authorized ticket. Explain what/why/benefit/how, expected output and verification, then implement only that ticket. Run quality checks and acceptance tests, report actual evidence, update progress, and stop. Do not repeat verified work or change the approved architecture without a documented reason and authorization.
END OF GUIDE — BusinessFlow AI Development Guide v1.4
