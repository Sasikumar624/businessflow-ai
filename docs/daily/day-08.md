# Day 08 — Evaluation and regression evidence

Status: IN_PROGRESS
Date: 2026-12-18
Tickets completed: D8.1, D8.2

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

D8.1 and D8.2 verified. Day 8 remains incomplete pending D8.3 full regression
and D8.4 logging correlation. Suggested next commit:
`test: add bounded replay and live prompt evaluation`.
