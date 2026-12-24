# BusinessFlow AI

A customer onboarding portfolio project: AI proposes a typed plan, deterministic
code validates it, an independent person approves the exact version, MCP tools
execute sandbox actions, and PostgreSQL receipts verify the result.

The stack is FastAPI, async SQLAlchemy/PostgreSQL, LangGraph checkpoints, private
stdio MCP and a statically exported Next.js dashboard. Public replay is visibly
separate from private live inference. All data is synthetic, email is saved as a
draft, and incremental model/hosting spend must remain ₹0.

The expanded `/workspace` includes customer profiles/history, approval-based tasks
and profile edits, duplicate review, versioned templates, bounded CSV intake and
operational summaries. Local automated checks pass; browser acceptance and hosted
rollout of this expansion remain incomplete. It is not an enterprise release or a
real CRM/email integration.

- [Approved project guide](businessai-agent.md)
- [User walkthrough](docs/user-guide.md)
- [Workspace features, migration and test evidence](docs/customer-workspace.md)
- [Progress and open gates](docs/sprint.md)
- [Locked dependencies and CI](docs/ci.md)
- [Architecture](docs/architecture.md) and [interview notes](docs/interview.md)
- [Review implementation status](docs/project-review-and-improvement-plan.md)
- [Deployment](docs/deployment.md) and [hosted handoff](docs/hosting-handoff.md)

Start setup with the approved guide and `.env.example`. Keep credentials in the
ignored root `.env`, use a separate isolated test database, and never enable
billing. Hosted migrations, commits, pushes and deployments need separate owner
authorization. No secrets belong in frontend environment variables or source.

The 2026-12-24 correctness batch is partially implemented with automated evidence;
the full review plan and release remain incomplete. From `frontend`, run
`npm.cmd run test:contracts` for offline component-handler contracts. These checks
are also configured in CI; no current remote CI pass is claimed. `npm.cmd run sync:samples`
regenerates the public sample summaries from the authoritative backend fixtures;
dev, build, typecheck and contract-test scripts run it automatically.

## Run Docker with your hosted database

Keep server credentials in the ignored root `.env`. Compose loads it at runtime;
never put actual API keys or hosted connection strings in compose.yaml. Configure
DATABASE_TARGET=hosted, DATABASE_URL with TLS, LLM_MODE=live,
LLM_LIVE_ENABLED=true and GROQ_API_KEY only within verified free entitlement.
Compose uses development HTTP cookies for its loopback-only local URL.

```powershell
cd E:\businessflow-ai
docker compose up -d --build --wait
docker compose ps
```

Open http://127.0.0.1:3000 or http://127.0.0.1:3000/workspace. The single app
container serves both frontend and backend and connects to your hosted database.
Use the explicit IPv4 address to avoid a separate IPv6 localhost development server.
Choose **Employee / Operator** or **Approver**, then use your existing hosted
private account. Employees enter the onboarding dashboard; approvers enter the
approval queue. A specific request link takes priority. Live inference requires an
operator session and remains bounded by the existing free-only quotas.

New operators can select **Create account** on the signed-out dashboard. Accounts
remain inactive until the workspace owner reviews access and activates the exact
username. See the [account registration walkthrough](docs/user-guide.md) for the
activation command. Registration never grants approver permissions or a session;
no email is sent. Existing accounts continue to sign in normally.

Startup does not run hosted migrations or checkpoint setup. The hosted schema must
already match this source (`0006_customer_workspace`) and contain checkpoint tables.
If readiness fails, inspect `docker compose logs --tail 100 app`; hosted schema
changes need separate owner authorization. On 2026-12-22 the owner approved migration `0006_customer_workspace`; it was
applied successfully and the local Docker app reported healthy against the hosted
database. This verifies connectivity/schema readiness, not a new live model call
or an end-to-end approved workflow.

For subsequent starts use `docker compose up -d --wait`. After `.env` changes use
`docker compose up -d --force-recreate --wait`; a simple restart does not reload
container environment variables. Stop with `docker compose stop`. No hosted data
is deleted by these commands. The prior local database container is stopped and
its volume retained; an orphan warning is expected until separately cleaned up.
This configuration serves the app locally and does not deploy it to hosting.
