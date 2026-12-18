# Day 08 — Evaluation and regression evidence

Status: VERIFIED (Day 8; later release gates remain open)
Date: 2026-12-18
Tickets completed: D8.1, D8.2, D8.3, D8.4

## What we did and why

Froze 22 synthetic scenarios, added typed policy scores, and ran replay separately
from an actual eight-call comparison of two prompt versions. This establishes
observed planner outcomes while preserving failed calls and infrastructure boundaries.

`backend/app/evals/scoring.py` loads the corpus and scores schema/semantics.
`runner.py` performs guarded developer-only evaluation, reserves PostgreSQL quota,
writes observations immediately, and retains usage metadata. `planner_v2.md` adds
an explicit proposal checklist; runtime planning still defaults to v1.

## How to run and actual evidence

See [evaluation.md](../evaluation.md) for commands, artifacts, denominators,
latencies, tokens, prompt hashes and limitations. D8.1 focused tests passed 38.
D8.2 focused tests passed 35; Ruff and format checks passed (77 files), and
Linux-target mypy passed (49 source files). One existing FastAPI telemetry warning
remains. These are focused checks; the full regression gate is D8.3.

Live v1 accepted 2/4 calls and retained two unavailable failures. Live v2 accepted
4/4 calls. Nine preflight cases per prompt did not invoke the provider. Replay
retained two exact-match errors and made no model calls. Database inspection
confirmed eight usage rows, two revoked sessions and zero scoped business rows.

## Failures and security review

Initial local live launch refused the hosted DATABASE_URL before any calls.
The explicit test target then used the existing isolated-test URL guard. An initial
incorrect password-helper import was corrected before calls. A test assertion
incorrectly expected the v2 prompt heading to be absent; it now checks that the
selected version's content is sent. No test was weakened around business policy.

The D8.1 commit's staged whitespace check exposed CRLF in new fixture files.
D8.2 normalizes them to LF without changing the normalized corpus digest.
No secrets, business writes, deployments, pushes or billing changes occurred.
Quota and usage metadata were retained. Unknown usage on failed calls is not zero.

## Concepts and interview preparation

- Why separate cohorts? Intake, injected policy and infrastructure tests do not
  measure generated model quality.
- Why report failures? Dropping unavailable calls would inflate apparent success.
- Why no broad prompt claim? Four calls per prompt, repeated normalized facts and
  ordered execution cannot establish generalization or a causal improvement.
- Why preserve quota records? Failed calls can consume provider allowance too.

## Exit gate and next step

D8.1-D8.4 verified. Day 8's measured evaluation, safety/recovery regression and
local logging gates pass. Next ticket is D9.1; it has not started. Suggested next
commit: `feat: add safe structured workflow telemetry`.

## D8.3 verification and correction

D8.2 was committed as `6726173` at the owner's request; no push occurred.
The full PostgreSQL/MCP suite passed 98 tests in 95.56 seconds, with the existing
telemetry warning. Backend Ruff/format/mypy and all frontend quality checks passed;
the production export required a permission-approved rerun after `spawn EPERM`.
The generated tracked TypeScript cache was restored to its pre-check content.

Fixed two tests whose cleanup deleted every global quota row. Test reservations
now use isolated synthetic time windows. A new fixture proves unrelated global
rows survive both tests. The focused pair passed before the full suite ran.

The earlier D8.2 final focused run used the old cleanup, so its global quota rows
were already missing when D8.3 inspected the database. Eight evaluation usage rows,
two revoked sessions and zero scoped business rows remain. The historical ledger
gap is documented in evaluation.md; no missing reservation was invented or restored.
No new inference or application-policy changes occurred in D8.3. Synthetic effects
within the regression suite followed existing isolated approval fixtures; no
hosted/private employee run was approved or resumed.

## D8.4 logging and final Day 8 gate

D8.3 was committed as `4d01f47` at the owner's request; no push occurred.
Added `backend/app/core/logging.py`, integrated generated request IDs and explicit
run/step events into the API, graph, planner usage, coordinator, verifier and MCP
client/server. No payloads or arbitrary exception text enter application JSON logs.
MCP stays on stderr; Uvicorn raw URL access logs are suppressed. See
[observability.md](../observability.md) for fields, correlation and limits.

The full backend suite passed 102 tests in 89.93 seconds with the existing telemetry
warning. Ruff/format passed (80 files), Linux-target mypy passed (50 source files).
Frontend lint, Prettier, typecheck and permission-approved production export passed.
The generated tracked TypeScript cache was restored to its original content.

Initial checks found a handler typing error, fixed with a typed handler subclass.
The first real-MCP assertion could not capture the SDK's inherited stderr handle;
an isolated helper now captures both streams reliably. The helper initially failed
strict UUID parsing from a Python dict, then passed using the JSON validation API.
The test database separation guard remains active in that helper. The corrected
focused five-test set passed; the final five logging/lifecycle tests also passed
after safe Uvicorn formatter refinements. Failures were retained as failures until
their corrected reruns passed.

No extra live inference, external tracing, deployment or billing change occurred.
Historical quota loss remains documented; it does not change the retained live
observations, unknown usage or sample-size limitations. D8.4 changes remain uncommitted.
