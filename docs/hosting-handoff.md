# D9.3 — Existing-service deployment procedure

Status: IN_PROGRESS; hosted configuration and deployment are not yet verified.
Prepared 2026-12-18. D9.2 is committed as `0f83d70` on local `main`.
This procedure updates the existing service; it does not create a new paid resource.

2026-12-21 review: the current reviewed source commit is `decb19b`. Latest observed
remote CI for `9ce5c4d` failed both platform lock checks; do not deploy that failed
revision. Inspect authenticated CI logs and resolve the failure before proceeding
to a passing exact-commit deployment. Public CI log access returned HTTP 403.
Current health/readiness probes failed; historical HTTP 200 observations below
are not current availability evidence. No push or deployment occurred in this review.

1. Sign into the existing Render and Neon accounts. Confirm the service compute
   plan and Neon project are Free. Do not enable billing or select an upgrade.
   Render inspection currently redirects to its sign-in page, so account-specific
   settings have not been verified by the agent.
2. In the existing Render service's Settings, set Auto-Deploy to Off before pushing.
   This prevents a commit from deploying ahead of CI. Keep the existing service URL
   `https://businessflow-ai-qmp9.onrender.com` unless the dashboard shows another URL.
3. Publish the already committed code from repository root:

   ```powershell
   Set-Location E:\businessflow-ai
   git status --short
   git push origin main
   ```

   Do not stage or publish the ignored `.env` or credential files. Any uncommitted
   handoff documentation is not included in that push. The agent has not pushed.
4. On GitHub, open the CI run for `0f83d70` (or the exact newer commit you intend to
   deploy). Wait for backend, windows-install, frontend and container jobs to succeed.
   Stop on failure; do not interpret skipped jobs as a verified pass. No remote run
   for this change has yet been observed.
5. Check the existing Neon connection in the ignored root `.env`: correct project
   and database, `postgresql+psycopg://` scheme and `sslmode=require` or stronger.
   Never paste the connection password/key into chat. After reviewing that exact
   target, apply only the existing migration/checkpoint setup:

   ```powershell
   Set-Location E:\businessflow-ai
   $env:DATABASE_TARGET = "hosted"
   Push-Location backend
   .\.venv\Scripts\python.exe -m alembic current
   .\.venv\Scripts\python.exe -m alembic upgrade head
   Pop-Location
   .\backend\.venv\Scripts\python.exe scripts\checkpoint_setup.py --target hosted
   Remove-Item Env:DATABASE_TARGET
   ```

   Run commands one at a time and stop if one fails. Expected application revision
   is `0005_execution_audit`; checkpoint setup must also succeed. These commands
   initialize schema, not customer/CRM/draft effects. They have not been executed
   against hosting in this D9.3 task.
6. In Render, confirm repository `Sasikumar624/businessflow-ai`, branch `main`, Docker
   runtime, repository-root build context, and `./Dockerfile`. Leave Root Directory
   empty and use the Dockerfile's default command; do not run a Node server or add
   another worker. Leave Render's assigned PORT in place.
7. Review environment settings on that existing service. Keep the database value
   secret in Render; do not copy its value into documentation or frontend variables:

   | Key | Intended value |
   |---|---|
   | `APP_ENV` | `production` |
   | `DATABASE_TARGET` | `hosted` |
   | `DATABASE_URL` | Existing approved Neon URL with the async scheme and TLS |
   | `PUBLIC_ORIGIN` | Exact HTTPS service URL, currently `https://businessflow-ai-qmp9.onrender.com` |
   | `LLM_MODE` | `replay` |
   | `LLM_LIVE_ENABLED` | `false` |

   A Groq key and TEST_DATABASE_URL are not needed on this public replay deployment.
   Do not expose a secret with a NEXT_PUBLIC_ prefix. Save configuration only after
   confirming the intended existing service/Free plan; saving can restart/deploy it.
8. Set the HTTP health-check path to `/ready` after checkpoint setup. Under Manual
   Deploy, deploy the exact CI-passing commit. Verify the deploy log shows that SHA,
   migration success and API startup. No upgrade is needed for this process.
9. Open the HTTPS service and check `/health`, `/ready` and `/`. Expect healthy/ready
   JSON and the dashboard respectively. `/api/v1/auth/me` without login should be
   401; `/api/v1/unknown` should remain JSON 404. A cold free service may take time
   to wake; retain any timeout/failure evidence rather than marking it passed.
10. Share only the deployed SHA, CI/deploy success or failed-step text, and endpoint
    statuses. Omit keys, connection strings, passwords and session cookies. D9.3
    remains incomplete until those checks and account settings are verified.

Stop before employee approval/resume or any business-table writes. D9.4 owns the
separate authorized browser/recovery/cold-start walkthrough; every write-producing
run still requires a real independent human approval of its exact plan.

Read-only observations this task: the local URL is Neon with required TLS; API
tokens for Render/Neon are absent. Restricted HTTPS checks failed; the permission-
approved check first timed out on `/health`, then received 200 for `/ready` and `/`.
This does not identify the deployed commit or establish that the new image is live.

Official references: [Render deploy controls](https://render.com/docs/deploys),
[health checks](https://render.com/docs/health-checks),
[Free service limits](https://render.com/docs/free), [Neon Free plan](https://neon.com/pricing).
