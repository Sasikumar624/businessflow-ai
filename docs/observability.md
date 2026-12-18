# Local structured logging

Application telemetry is JSON Lines on stderr, using the Python standard library.
No external tracing service, credentials, network exporter or new dependency is used.
API lifespan configures logging; the private MCP entry point configures its own
stderr handler. MCP stdout remains reserved for protocol messages.

HTTP middleware generates a fresh UUID for each request, ignores incoming trace
headers and returns `X-Request-ID` on responses emitted through the middleware.
It logs status and elapsed milliseconds without method, URL, query, headers or body.
An unhandled error logs `http_failed`, re-raises, and resets the request context;
the outer server-generated error response may not include that header.

The request ID flows through async application work via ContextVar. Workflow events
explicitly include the stable run UUID, and tool events include the allowlisted step
ID. Run and step IDs correlate the executor and MCP process; request context is not
transported into the child process. A later resume gets a new request ID with the
same run/step identity. Cycle and attempt numbers distinguish retries. This is
local log correlation, not an OpenTelemetry distributed trace.

| Event | Meaning |
|---|---|
| `http_completed`, `http_failed` | Request outcome and duration |
| `planner_attempt` | Persisted live attempt usage/outcome; linked by request context |
| `planner_result`, `planner_failed` | Typed provider result/error linked to run; result is still an unapproved proposal |
| `execution_claimed`, `execution_failed` | Coordinator claim/failure diagnostic |
| `step_started`, `step_finished` | Durable attempt start and observed outcome |
| `receipt_reused` | Coordinator reused the immutable step receipt |
| `mcp_started`, `mcp_step_committed` | Child context ready / tool transaction completed and receipt returned |
| `mcp_transport_failed` | Sanitized client phase and exception class |
| `verification_finished` | Persisted final verification outcome |

`mcp_step_committed` can also return an already committed idempotent receipt;
it does not imply an additional business write. Logs are diagnostics. PostgreSQL
status, approvals, receipts and the verification report remain the source of truth.

Allowed fields include request/run/step IDs, plan version, cycle/attempt, mode,
model/prompt version, outcome, fixed error code, latency and reported token counts.
Unknown usage is omitted, never converted to zero. Numeric metadata is nonnegative;
UUID and step identifiers are validated and text metadata is bounded. Call sites
must supply server-owned metadata, never request text or exception messages.
Unknown fields, tool arguments, credentials and contact fields are dropped.
The formatter never renders a raw logging message, interpolation arguments or
traceback; legacy application diagnostics use `application_diagnostic` and source.
Uvicorn's raw URL access logger is disabled and its existing diagnostic handlers
use the safe formatter. Third-party SDK/platform logs are separate and are not
claimed to have the application event schema. Do not enable verbose SDK logging.

## Verification — 2026-12-18

Four logging tests prove field redaction, generated IDs, concurrent run/request
isolation and context cleanup after errors. The real-MCP integration test captures
the client and child in a separate process to avoid inherited Windows/SDK pytest
stderr handles. It checks all three correlated step events, real database effects
and receipts, and absence of contact email, draft body and claim token in stderr.
Trusted synthetic invocation context is passed through stdin, not command arguments.
The existing lifecycle warning check explicitly attaches pytest's capture handler
to the application logger because raw propagation to root is disabled.

The full backend suite passed **102 tests** in 89.93 seconds. Focused logging plus
real-MCP checks passed five tests, and a final logging/lifecycle check also passed
five after diagnostic-formatting refinements. Ruff, format check (80 files), and
Linux-target mypy (50 source files) passed. One existing FastAPI telemetry warning
remains. No new inference was performed. Hosting log ingestion, retention and
cross-host aggregation are unverified; no deployment was performed.
