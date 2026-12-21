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
