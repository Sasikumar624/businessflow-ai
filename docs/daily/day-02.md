# Day 02 — AI planner and prompt engineering

Status: VERIFIED  
Date: 2026-12-16  
Tickets completed: D2.1, D2.2, D2.3, D2.4

## What we did

Added strict onboarding and plan schemas, deterministic request policy, a versioned planner prompt, Groq structured-output adapter, explicit replay fixtures, quota reservations, sanitized usage records, semantic plan validation, and one bounded repair attempt. Added two synthetic replay fixtures and tests. No business execution tools or business-table writes were added.

## Why we did it

Model text and user requests are untrusted. The application needs complete consent-backed input, allowlisted actions, exact field matching, and verified mode labels before any later approval workflow can use a proposed plan.

## Benefit and concepts learned

Provider mode and model selection are server controlled. Replay consumes no model quota and requires both a known fixture ID and an exact normalized input match. Live planning reserves quota before each attempt and accepts only output that passes typed and semantic validation. Consent remains form supplied and is never inferred by the model.

## How we implemented it

`backend/app/schemas/planning.py` defines bounded strict request, normalized request, and discriminated action contracts. `backend/app/services/policy.py` handles conservative natural-language extraction, missing data/consent/duplicate assessment, and plan semantic checks. `backend/app/llm/groq.py` requests strict JSON Schema output and derives stable step IDs from the allowlisted tool discriminator because Groq rejected the original schema with duplicate discriminators. `backend/app/llm/replay.py` loads only fixed fixture IDs and rejects mismatched input. `backend/app/services/planning.py` enforces private live sessions, quota, usage recording, and one repair attempt.

## How to run and verify it

From `backend` with the project virtual environment:

```powershell
python -m ruff check app migrations tests
python -m ruff format --check app migrations tests
python -m mypy app
python -m pytest -q -p no:cacheprovider
```

Replay tests exercise `acme_onboarding` and `northstar_onboarding`. An unknown fixture ID or changed normalized intake raises a stable replay error. Ambiguous/missing text and false consent produce `NEEDS_INPUT`.

## Actual outputs and evidence

- Ruff check passed; Ruff format check passed for 43 files.
- Mypy passed for 29 application source files.
- Pytest passed: 25 tests. Two dependency deprecation warnings remain.
- Live synthetic smoke: `mode=live`, `model=openai/gpt-oss-20b`, actions `create_customer,upsert_crm,draft_welcome_email`, one usage attempt with `SUCCEEDED`. The first live request exposed a Groq strict-schema discriminator error; the corrected schema passed. The smoke's token counts were not captured.
- The isolated test database held the temporary synthetic session and quota/usage records during the smoke; those records were removed afterward. No customer/CRM/outbox operation was called.
- `git diff --check` passed. No secrets were printed or added to source.

## Code quality and security review

Replay is deterministic and labeled. Provider output is parsed with strict Pydantic models, then checked against exact requested actions, order, and normalized values. A repair prompt receives only a fixed error code. Live calls require a non-demo live session, server enablement, and a server-side key. There is no LLM SQL/tool execution path.

## Bugs, blockers and limitations

Groq initially rejected the strict schema because both `step_id` and `tool` matched its discriminator. Removing `step_id` from the provider schema and deriving it from the tool fixed the live smoke. Natural-language extraction recognizes a conservative explicit sentence pattern; other or ambiguous text asks for clarification. Planning is not yet wired to an HTTP endpoint or durable run workflow. Two dependency deprecation warnings remain.

## Interview preparation

- Why validate after strict JSON output? Schema validity does not prove requested actions, dependencies, or contact values are correct.
- How is replay separated from live? Replay requires a known fixture and exact input match, and its result explicitly reports `mode=replay` and a fixture ID.
- How are retries bounded? One repair is allowed after invalid structured or semantic output; each attempt reserves quota and records sanitized usage.
- Why did Groq reject the first schema? It found two candidate discriminator fields; the adapter now uses only `tool` in the provider schema and derives stable `step_id` in application code.

## Day exit gate and next step

Day 2 exit gate: VERIFIED. The synthetic live request produced a semantically valid plan; replay is deterministic and labeled; missing/ambiguous input returns `NEEDS_INPUT`; unknown tools and arguments fail safely; no business writes were performed.

Next ticket: D3.1. It remains unstarted.
