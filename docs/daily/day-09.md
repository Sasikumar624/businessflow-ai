# Day 09 — Packaging and release hardening

Status: IN_PROGRESS
Date: 2026-12-18
Tickets completed: D9.1, D9.2 (local verification; remote CI unobserved)

## What we did and why

Committed D8.4 as `c48ca58` at the owner's request. Replaced the backend-only
Dockerfile with a frontend build, Python wheel build and non-root Python runtime.
The dashboard is now part of the same image as its API. Added a resolved Linux
runtime lock, static serving after API routes, boundary tests and a read-only
container smoke script. No hosted service was changed.

## Implementation and concepts

`npm ci` uses the existing frontend lock; pip-tools resolves the runtime lock from
declared intent. Only wheels/runtime code and static output reach the final stage.
The pinned base digests and dependency versions constrain image rebuilds. One
Uvicorn worker serves both API and exported files; private MCP still uses stdio.
Static routing never converts an unknown API endpoint into dashboard HTML.

## Actual verification

See [deployment.md](../deployment.md) for the final image digest, commands and HTTP
results. Docker build and default startup passed against disposable PostgreSQL.
HTTP health/readiness/dashboard/assets passed, unauthenticated auth returned 401,
and unknown API returned JSON 404. Real MCP discovery returned the three tools
without invoking them. Runtime checks confirmed non-root/replay and absence of
build tools, test tools, Groq key and project env files. `pip check` passed.

Linux regression: 104 passed in 49.16 seconds, one existing telemetry warning.
Windows static tests: 2 passed. Ruff check/format passed (83 files), Linux-target
mypy passed (52 files). Frontend static export passed inside the Linux build.
Idle app memory was about 116 MiB; no peak/hosted performance claim is made.

## Bugs, boundaries and security

Started the stopped installed Docker engine. Fixed a Windows path-separator/API
boundary failure and a packaged static-directory error revealed by real HTTP smoke.
Corrected smoke-script typing/formatting before final checks. Kept test tools in a
separate disposable verification layer, not the production image.

All DB effects were isolated synthetic tests with existing approval fixtures;
final business-table counts were zero. Removed the task containers, database
volume and network. Existing project data and evaluation history were untouched.
No live inference, deployment, push, billing change or D9.1 commit occurred.
Windows/development locks and CI remain D9.2; remote verification remains later.

## Interview preparation

- Why stages? Node and dependency-building work stay outside the runtime image.
- Why API-first routing? Unknown API requests must retain their JSON/auth contract.
- Why Linux tests? Native wheels and transitive dependencies can differ from Windows.
- Why separate checkpoint setup? Library-owned schemas need explicit setup, not
  request-handler mutations.

## Exit gate and next action

D9.1-D9.2 locally verified; Day 9 remains incomplete. Next is D9.3, with no
hosting changes started. Suggested commit: `ci: enforce platform locks and replay quality gates`.

## D9.2 — Reproducible dependencies and CI

Committed D9.1 as `7d7f26c` at the owner's request. Added Linux development and
Windows runtime/development locks, pinned setuptools/pip-tools in declared build/dev
intent, and added `scripts/lock_dependencies.py` for regeneration and drift checking.
The Linux runtime lock remained unchanged.

The four-job workflow now covers locked Linux PostgreSQL tests and lint/format/types,
Windows clean installation/types/import, clean frontend checks and image building
with safe runtime assertions. Replay/live-off/no-key defaults, read-only permission,
timeouts and superseded-run cancellation are explicit. Actionlint validation and
PostgreSQL use verified image digests. No remote run was dispatched or observed.

Clean Windows and Linux installs passed, including dependency consistency, editable
installation and unchanged-lock checks. Full suites passed 104 tests on Windows
(65.46 seconds) and 104 on Linux (51.26 seconds). Linux Ruff/format passed (85 files),
mypy passed (54 files); Windows application mypy passed (51 files). Clean Linux
frontend lint/types/format/export and container build/runtime checks passed.

The initial Windows ensurepip restriction, Linux script formatting failure and local
dotenv import isolation issue were fixed and rerun, without weakening checks.
Existing telemetry/editable/ESLint peer warnings are assessed in [ci.md](../ci.md).
No live inference occurred, and eight earlier evaluation usage rows remain. Removed
the disposable Linux database volume/container/network after zero business-row counts.
No secrets, deployment, push, billing change or D9.2 commit occurred.

## D9.3 — Started; manual hosting handoff pending

Committed D9.2 as `0f83d70` at the owner's request; staged diff check passed.
Prepared [hosting-handoff.md](../hosting-handoff.md) with the exact existing-service
configuration and execution order. No configuration save, schema change, push,
deployment, live inference or business write occurred in this ticket.

Public plan documentation was checked. Account-level plan/settings verification
remains open: no Render/Neon API token or installed connector is available. Native
Chrome navigation reached Render's login redirect; browser-host access was unavailable.
Local configuration points to Neon with required TLS, without disclosing its URL.
Restricted HTTP probes failed; the approved network probe timed out on health then
returned 200 for readiness and root. That is not proof of the new commit being live.

The owner requested step-by-step instructions; D9.3 remains IN_PROGRESS pending
manual sign-in, exact-target review, CI and deployment authorization/verification.


## Owner-requested workflow fixes; deployment still incomplete

Added private synthetic customer intake/correction, clearer replay and approval
instructions, automatic plan/report opening, saved draft access, and sanitized
provider failure categories. See [user-guide.md](../user-guide.md) and the D9.3
sprint audit entry. No email delivery was added; independent exact-plan approval
remains required before sandbox business effects.

The full Windows backend suite passed 112 tests in 53.48 seconds (one existing
telemetry warning). Backend lint/format/types and frontend lint/types/format/export
passed. The hosted page was observed in replay as an approver; local browser
preview navigation was denied, so rendered-form acceptance remains open. No new
live calls, hosted configuration changes, deployment, push, billing or commit.
D9.3 and the release remain IN_PROGRESS.

## Review and local commit preparation — 2026-12-21

Reviewed the pending synthetic-intake and workflow changes at the owner's request;
no critical defect found. Backend Ruff check/format and mypy passed (86 formatted
files; 54 typed source files). Frontend lint, formatting, types and static export
passed. The full isolated PostgreSQL/MCP suite passed 112 tests in 49.28 seconds
after permission was granted for subprocesses and temporary files. The initial
sandbox run failed on those restrictions; it was not counted as a pass. The
frontend build similarly required a permitted rerun after worker `spawn EPERM`.
The existing telemetry deprecation warning remains. No live inference occurred.
See the dated sprint entry for exact commands and remaining D9.3 gates.

Committed the reviewed source as `decb19b`, then continued D9.3 with read-only
checks. The latest observed remote CI run for `9ce5c4d` failed Linux and Windows
lock-drift steps; frontend passed and container was skipped. A scratch-copy
Windows lock regeneration passed unchanged with network permission, so the remote
failure cause remains unverified. CI log download requires authenticated access
(HTTP 403). Both Render health/readiness probes failed with `WebException` even
on the permitted rerun. No new passing CI, healthy host or deployed SHA is claimed.
The next step is authenticated CI-log inspection and hosted account verification;
push/deploy/configuration changes still require explicit owner authorization.

The subsequent lock-drift investigation reproduced Linux's extra initial blank
line and Windows CRLF-to-LF drift. Removed the blank line and added a scoped Git LF
checkout rule for the four locks. Native Windows and disposable Linux lock checks
then passed unchanged. A fresh disposable Git checkout with Windows autocrlf
enabled preserved LF bytes for all four files. Package pins and strict drift
checks were preserved. See [ci.md](../ci.md) for the actual reproduction details;
remote rerun and the exact Windows hosted failure log remain outstanding.

## Passing CI and next deployment gate — 2026-12-21

Read-only API checks now confirm run `50743500725` passed all four jobs for
`8b188f1cfc84a2f0f44e6c917d6d3acf11f4bb54`. This resolves the remote CI gate;
the older failures above are historical. Continued D9.3 and updated the hosting
handoff to this exact candidate, already available on GitHub. Browser inspection
failed with an expired-session error and both permitted hosted health probes
failed with `WebException`. Free-plan/settings/deployed-SHA checks remain open.
No configuration save, schema mutation, deployment or business write occurred.
The deployment plan is ready for account verification and explicit owner approval.

## Existing Render account inspection — 2026-12-21

Continued D9.3 with a clean starting source worktree. Native Chrome read-only
inspection now confirms the existing Render service is Docker/Free on branch
`main`. Its Live and last-successful-deploy reference is `9ce5c4d`, rather than
the prepared passing candidate `8b188f1`. This dashboard observation does not
establish current health/readiness. The environment page contains the expected
six variable names, with values masked; no values were revealed or changed.
Render/Neon plugins were found in the directory but are not installed. The browser
host was unavailable; native access worked, with two user-input interruptions.
Neon Free-plan and remaining settings checks remain open. No deployment, schema
command, configuration save, secret export, live inference or business effect.
Only hosting/sprint/daily evidence documentation changed; application checks were
not rerun for these documentation edits. D9.3 remains IN_PROGRESS, awaiting the
remaining account review and explicit authorization for the documented plan.

## Saved draft and dashboard usability fixes — 2026-12-21

Owner demonstrated a completed live run (one customer, CRM row and draft; three
receipts/attempts; zero emails sent), then found saved-plan access failed. The
preview API rejected COMPLETED runs despite the report offering a view button.
Added scoped read access for completed plans. The new regression reproduced 409
before the fix; the focused approval/run API suite then passed 11 tests, including
terminal mutation denial and unrelated-demo isolation. Backend Ruff and mypy passed.

At the owner's further request, repaired cramped history/plan layout, wrapping,
access-panel alignment, report count readability, keyboard focus/navigation,
synthetic-email guidance and stale plan/report switching. Workflow and technical
audit details use disclosures. Frontend lint, types, formatting and permitted
production builds passed; the first restricted build hit worker EPERM. See sprint
entry for exact commands. Browser AX inspection confirmed updated local controls;
capture failures prevented final rendered/mobile and saved-draft acceptance.
Restart the local backend before retesting its route. No new inference, business
effects, deployment or billing changes by agent. Hosting/release remain incomplete.


## Approved customer workspace extension ? 2026-12-22

Implemented the owner-approved customer workspace expansion locally. See
[customer-workspace.md](../customer-workspace.md) for features, use, authorization,
limits and migration procedure, and [sprint.md](../sprint.md) for actual evidence.
The final backend suite passed 129 tests (79.38s); lint/format/type checks and
frontend static export passed. No new live inference or hosted schema/deployment
change occurred. Chrome capture failed after reset; rendered desktop/mobile and
keyboard acceptance remain open. D9.3 and the release remain IN_PROGRESS.

Final disposable-container verification also passed after an initial `/workspace`
404 exposed the missing static export route mapping. The rebuilt image serves the
workspace/assets, protects private APIs, discovers exactly five MCP tools without
invoking them, passes Alembic drift/pip checks, and leaves zero customer/CRM/draft/
task rows. Only task-created local containers were used and stopped. Browser
acceptance, remote CI and hosted rollout remain open; no new live call occurred.


## Authorized operator registration extension - 2026-12-23

Added Create account on the signed-out dashboard with username/password confirmation
and clear pending-owner-activation guidance. The strict rate-limited backend creates
inactive operators using Argon2 and a conflict-safe insert; no session, approver role
or live-model access is granted by signup. The owner activates a reviewed username
through `docker compose exec app python -m app.cli activate-operator --username name`.
Exact-plan approval remains independent. No schema/dependency changes or email sent.

Verification: initial missing-endpoint regression failed 404 as expected; focused
registration/auth tests passed 27 in 6.54s; full isolated replay suite passed 141 in
81.79s, one existing telemetry warning. Backend Ruff lint/format (101 files) and
Linux-target mypy (65 files) passed. Frontend lint/types/format and permitted static
build passed after restricted TypeScript worker EPERM. Docker rebuilt successfully;
old local DB port conflict was resolved by stopping only that obsolete container.
The updated app is healthy at http://127.0.0.1:3000. Read-only endpoint/OpenAPI and
packaged CLI --help/pip checks passed. No actual hosted signup, activation, live call,
new migration, business workflow, commit, push or deployment by agent.

Browser-host access was unavailable; native Brave navigation was twice interrupted
by detected user input. No rendered signup/mobile/keyboard success claimed. See
[sprint.md](../sprint.md) for exact evidence and [user-guide.md](../user-guide.md) for
usage. Registration automated gates pass; rendered acceptance and overall hosted
release remain IN_PROGRESS. Next is rendered review of this feature, not another
sprint ticket. Suggested commit: `feat: add operator registration with owner activation`.


## Approved staff sign-in tabs - 2026-12-23

Implemented the owner-approved separate Employee / Operator and Approver tabs.
Only Employee offers signup; the owner-activation boundary is retained. Passwords
clear on tab change, tabs support arrows/Home/End, and mismatch/inactive feedback
uses amber guidance. The optional login expected_role is checked against the
stored role after credentials and before touching a session; registration rejects
that field. Employees enter onboarding, approvers enter the approval queue, and
specific request links take priority. Existing sessions/legacy API clients remain
compatible. No database migration or new account permissions.

Observed verification: missing-field regression failed 422 before the change;
focused auth/signup tests passed 43 in 18.46s; full isolated replay suite passed
157 in 186.98s with one existing telemetry warning. Ruff lint/format (101 files),
mypy (65 sources), frontend lint/types/format and final Linux Docker build passed.
Initial lint flagged internal window.location navigation; useRouter fixed it.
Code-level React/handler checks passed tab labels, signup visibility, routing,
request-link priority and keyboard focus/password reset. App healthy; read-only
HTTP/OpenAPI checks passed. See sprint log for exact evidence/image identifier.
Rendered desktop/mobile acceptance remains pending. Existing source work and
generated-file baselines were preserved; no hosted account action, live inference,
new migration, commit, push or remote deployment. D9.3/release remain IN_PROGRESS.
Suggested commit: `feat: separate employee and approver sign-in`.

Final browser review was blocked: browser host unavailable; after native Chrome
selection, Reload was rejected with "Computer Use was not approved to use Google
Chrome." No workaround input attempted, and no new rendered/browser-keyboard
success claimed. Local app remains healthy with the new build; Ctrl+F5 loads it.


## 2026-12-24 review-plan follow-up

The owner-authorized initial correctness batch and actual 165-test, frontend, packaging and browser-blocker evidence are recorded in [sprint](../sprint.md#review-plan-correctness-batch--2026-12-24). The review plan, D9.3 and release remain incomplete. This is a dated follow-up, not completion of the earlier hosting milestone. No new live inference, hosted mutation, email, billing, commit, push or deployment occurred.
