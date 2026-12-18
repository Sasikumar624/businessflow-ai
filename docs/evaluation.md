# Evaluation baseline v1

D8.1 is verified; Day 8 is incomplete. No model comparison has run against this corpus.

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

D8.2 must implement the opt-in runner and compare identical frozen inputs with
two approved free models or prompt versions. Keep replay separate, retain failures,
record first-attempt versus repaired validity, model/prompt/mode, actual attempts,
latency, usage (unknown when unavailable), error codes and corpus digest. Report
denominators explicitly. Do not include preflight, injected or infrastructure cases
in model-call accuracy. Do not report unrun latency, p95, token usage or billed cost
as measured. Verify free entitlement and bounded quota before calls; no paid fallback.

D8.3 owns the full PostgreSQL/MCP/security/recovery regression rerun. D8.4 owns
structured logging correlation. Neither gate is passed by this baseline.
