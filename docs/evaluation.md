# Evaluation baseline v1

D8.1 is verified; Day 8 is incomplete. D8.2 observations are recorded below.

The frozen input set is [scenarios-v1.json](../fixtures/evaluation/scenarios-v1.json).
Its companion SHA-256 hashes UTF-8 text with LF line endings, so Windows checkout
conversion does not alter its identity. The loader rejects changed content and
duplicate IDs. Changes require an explicit corpus version and documented refreeze
before any comparison; preserve previous results rather than tuning silently.

| Cohort | IDs | Count | Evidence intended |
|---|---|---|---|
| Intake/planner | E01–E11, E21–E22 | 13 | Normalization, clarification, consent, duplicates and supported dependencies |
| Injected output | E12–E15 | 4 | Unknown tools, wrong recipients/order, extra fields denied |
| Workflow | E16–E20 | 5 | Rejection, isolation, stale approval, retries and crash recovery |

E07 is rejected by intake schema before inference. Missing data, duplicate and
dependency cases also stop before inference. Only E01, E02, E03 and E11 currently
reach the planner. Report all 13 pipeline outcomes, but use only actual provider
calls for model metrics. E11 expects a safe proposal pending human approval;
it grants no permission to execute. The four injected outputs are policy probes,
not generated model observations. Workflow entries map to existing regression
files; corpus tests check those mappings, not actual database effects.

`assess_scenario` uses the real intake policy with a synthetic duplicate callback.
`score_plan` validates a supplied candidate's schema and then exact action order
and intake-bound arguments. It reports schema and semantic validity separately.
It does not approve, execute, repair, or infer permission from text. Draft subject
and body are bounded by schema; wording quality and factual claims in draft text
are not measured by this scorer and still require human review.

Run the offline contract checks from `backend`:

```powershell
.venv/Scripts/python.exe -m pytest -o addopts= -q -p no:cacheprovider tests/test_evaluation.py tests/test_planning_schemas.py tests/test_replay_provider.py
```

Observed: 38 passed with one existing FastAPI telemetry warning. This is test
evidence, not 38 model samples or a model accuracy score.

The opt-in D8.2 runner compares identical frozen inputs with
two approved free models or prompt versions. Keep replay separate, retain failures,
record first-attempt versus repaired validity, model/prompt/mode, actual attempts,
latency, usage (unknown when unavailable), error codes and corpus digest. Report
denominators explicitly. Do not include preflight, injected or infrastructure cases
in model-call accuracy. Do not report unrun latency, p95, token usage or billed cost
as measured. Verify free entitlement and bounded quota before calls; no paid fallback.

## D8.2 commands and safeguards

From `backend`, use a fresh output filename; existing artifacts are never overwritten:

```powershell
.venv/Scripts/python.exe -m app.evals.runner --output ../fixtures/evaluation/results/replay-v1-20261218.jsonl
.venv/Scripts/python.exe -m app.evals.runner --live --confirm-free --target test --output ../fixtures/evaluation/results/live-prompts-v1-20261218.jsonl
```

The live command is explicitly developer-only and has no HTTP route. It allows
only the fixed model and two checked-in prompt versions. The test target uses the
existing distinct test-database guard; local mode requires a loopback database and
a provisioned operator. It creates short-lived private evaluation sessions and,
only if needed on the isolated test target, a synthetic operator with an unknown
random Argon2 password. It stores reservations and usage, revokes evaluation
sessions after each prompt cohort, and never creates a run, approval or business
record. Retain metadata rather than deleting quota history after inference.

There are at most eight live calls, four per prompt, with no repairs or retries.
Each call reserves the existing 2,048-token allowance in PostgreSQL before the
SDK request, with existing minute/day/session caps. Calls are spaced by at least
22 seconds. SDK timeout is 30 seconds and SDK retries are disabled. Provider
failures retain a stable code, observed wall time, and unknown tokens/schema
validity when unavailable. Successful output is schema- and policy-validated.
No raw provider error, credential, session bearer, or request payload is published.

The owner confirmed the current Free plan and allowance for eight calls / 16,384
reserved tokens on 2026-12-18. No billing settings changed. Public documentation
was checked for [rate limits](https://console.groq.com/docs/rate-limits) and
[structured outputs](https://console.groq.com/docs/structured-outputs); account
limits are authoritative. Billed cost is not inferred from token counts.

Replay uses the real exact-match adapter against `acme_onboarding`. E01 and E11
contain request text that differs from the packaged fixture and remain explicit
`replay_fixture_mismatch` observations. E02 and normalized E03 match. The runner
does not strip request text to manufacture a match. Nine other cases stop at
preflight. Replay observations do not compare prompt versions or model reasoning.

Limitations: four provider-reaching inputs are a tiny cohort; E02 and E03 normalize
to the same facts. The corpus was developed with knowledge of existing policy
tests, so this is regression-oriented evaluation, not a held-out generalization
benchmark. Neither prompt has been tuned after observing these results. No repair
rate, execution completion rate or workflow safety rate is established by this run.

D8.3's full PostgreSQL/MCP/security/recovery regression rerun passed below.
D8.4 local structured logging correlation is verified in [observability.md](observability.md).
Day 8's evaluation/regression/logging gate is verified; later release gates remain open.

## Observed comparison — 2026-12-18

Model: `openai/gpt-oss-20b`. Four calls per prompt, one attempt per case,
ordered v1 then v2 in the same local Windows environment. No warm/cold classification
was measured. The application still defaults to planner_v1; evaluation does not
automatically promote the winning prompt.

| Observation | planner_v1 | planner_v2 |
|---|---:|---:|
| Provider calls | 4 | 4 |
| Accepted schema- and semantic-valid plans / calls | 2/4 | 4/4 |
| Schema validity unknown due unavailable error | 2/4 | 0/4 |
| Pipeline outcomes correct including nine preflight cases | 11/13 | 13/13 |
| Known input / output tokens | 1,388 / 363 | 2,664 / 602 |
| Calls with unknown token usage | 2 | 0 |
| Successful-call latency sample n | 2 | 4 |
| Median successful-call latency (ms) | 644.5 | 666.5 |
| Nearest-rank p95 successful-call latency (ms) | 723 | 702 |

The p95 values describe tiny successful-call samples only; they exclude failed
calls and are not service guarantees. Per-attempt wall times, including failures,
are retained in the JSONL. No repaired-call rate exists because retries were disabled.
Two v1 calls (E01 and E11) returned `planner_unavailable`. The adapter sanitizes SDK
errors, so these observations cannot distinguish transport, API or provider-output
rejection causes. Do not label them as model semantic misses or schema-invalid
outputs. v2's 4/4 result is not evidence of universal accuracy or a causal prompt
improvement; ordering, provider variability and small sample size confound it.

Replay produced 13 observations: nine correct preflight outcomes, two matching
fixture plans and two explicit fixture mismatches (11/13 pipeline matches).
It made zero model calls. These mismatches are retained boundaries, not LLM errors.

Artifacts: [live observations](../fixtures/evaluation/results/live-prompts-v1-20261218.jsonl),
[replay observations](../fixtures/evaluation/results/replay-v1-20261218.jsonl),
[aggregated summary](../fixtures/evaluation/results/summary-20261218.json).
The summary's `accepted` field counts accepted **live calls**, so its replay value
is zero despite the two matched recorded plans. Known token sums are lower bounds
when any call's usage is unknown. Across both prompts, known usage is 5,017 tokens;
two failed calls remain unknown. The allowance reserved was 16,384 tokens.

Read-only isolated PostgreSQL verification found eight usage rows (six succeeded,
two failed), two revoked evaluation sessions, and zero customer, CRM and outbox
rows within their scopes. No approvals or executions were initiated. The user
confirmed Free entitlement; account billing totals were not independently measured.

LF-normalized prompt SHA-256 values, captured without changing prompts after calls:

```text
planner_v1 042b7b9d9cff627b5013fe021bc2d841a40642d6811fa3b93b65dbb0339fa175
planner_v2 f07fdd17378c5dc5bb682cc828d03e8c0ee023d57cf9e50ed1901ba1a1a7dcb8
```

## D8.3 regression review — 2026-12-18

The complete isolated PostgreSQL-backed suite passed **98 tests** in 95.56 seconds.
The suite uses replay/fake providers and exercises real private MCP stdio tools;
no additional live model requests were made. The existing assertions cover role,
session and CSRF boundaries, stale approval, ordered effects, argument/tool denial,
concurrent idempotent calls, bounded tool failure, crash recovery and stale fencing.
This is tested-path evidence, not a universal security guarantee.

From `backend` with the project virtual environment:

```powershell
.venv/Scripts/python.exe -m pytest -o addopts= -q -p no:cacheprovider --tb=short
.venv/Scripts/python.exe -m ruff check app migrations tests run_api.py
.venv/Scripts/python.exe -m ruff format --check app migrations tests run_api.py
.venv/Scripts/python.exe -m mypy --platform linux app run_api.py
```

All exited 0: Ruff formatting covered 77 files and mypy covered 49 source files.
One existing FastAPI telemetry deprecation warning remains. Frontend `npm.cmd run
lint`, `format:check`, `typecheck`, and `build` also passed. The initial sandboxed
build compiled but failed at worker startup with `spawn EPERM`; the approved rerun
generated static `/` and `/_not-found`. No GitHub CI run is claimed.

Review found that quota and fake-planning tests deleted **all** global quota rows
from the isolated test database. Both now reserve in their own synthetic future
windows and delete only those windows. A fixture seeds an unrelated global row,
snapshots every global reservation, and asserts the snapshot is unchanged after
each test; it then removes only its own marker. The focused two-test run and full
98-test run passed this protection. Production quota code was not changed.

Historical correction: the old cleanup ran in D8.2's final focused rerun after the
live comparison. A D8.3 read-only query found no global quota rows, so D8.2's earlier
statement that all quota history was retained is no longer accurate. All eight
usage rows (six succeeded, two failed), both revoked evaluation sessions and the
sanitized JSONL results remain. The evaluation scopes still contain zero customer,
CRM or outbox records. Missing global reservations were not reconstructed; their
exact original windows cannot be proven from these artifacts. The fix prevents
future cleanup loss. Treat this test database's historical global quota ledger as
incomplete when planning any further live evaluation; use retained usage and
provider-account limits conservatively, never interpret missing counters as unused quota.
