# Day 09 — Packaging and release hardening

Status: IN_PROGRESS
Date: 2026-12-18
Tickets completed: D9.1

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

D9.1 verified; Day 9 remains incomplete. Next is D9.2. Suggested commit:
`build: package dashboard and API in a locked multi-stage image`.
