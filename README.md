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
- [Deployment](docs/deployment.md) and [hosted handoff](docs/hosting-handoff.md)

Start setup with the approved guide and `.env.example`. Keep credentials in the
ignored root `.env`, use a separate isolated test database, and never enable
billing. Hosted migrations, commits, pushes and deployments need separate owner
authorization. No secrets belong in frontend environment variables or source.
