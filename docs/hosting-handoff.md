# D9.3 — Existing-service deployment procedure

2026-12-24 handoff correction: the candidate and CI observations below are historical.
Observed local HEAD is `a7e4f6c`, with uncommitted review changes described in
[sprint](sprint.md). Select and verify a new exact candidate before any future rollout;
the commands below do not authorize deployment of an older revision. Application
schema requirement is `0006_customer_workspace`; the owner-approved hosted migration
was recorded on 2026-12-22. No new hosted schema/configuration or deployment was
performed for this review batch. Current remote CI, free-plan entitlement and
deployed-image parity remain unverified. D9.3 stays IN_PROGRESS.

Status: IN_PROGRESS; hosted configuration and deployment are not yet verified.
Prepared 2026-12-18; deployment target updated 2026-12-21.
This procedure updates the existing service; it does not create a new paid resource.

Deployment candidate: **`8b188f1cfc84a2f0f44e6c917d6d3acf11f4bb54`**.
[CI run 50743500725](https://github.com/Sasikumar624/businessflow-ai/actions/runs/50743500725)
passed frontend, backend, windows-install and container jobs, confirmed through
the public API. This revision is already on GitHub; no additional source push
is needed for this candidate. Earlier failed CI revisions are superseded.
Earlier health/readiness probes failed with `WebException`; historical HTTP 200
observations below are not current availability evidence. Read-only native Chrome
inspection on 2026-12-21 now confirms the existing Render Docker service is Free,
uses `Sasikumar624/businessflow-ai` branch `main`, and labels
`9ce5c4d4ebcde35d2b82985603890b33d352f7e8` as the last successfully deployed,
Live commit. The candidate above has not been observed deployed. The Environment
page contains all six keys listed below, with values masked; values were not
revealed or changed. Neon Free-plan verification, current service settings and
endpoint checks remain open. No deployment occurred in this review.

Reviewable deployment plan: use only the existing Free Render service and Neon
database; verify the exact existing database target before applying the already
committed migrations/checkpointer setup if needed; preserve production HTTPS,
one worker, `/ready`, assigned PORT and public replay/live-off settings; manually
deploy the exact passing SHA above and verify endpoints/deploy logs. No new paid
resources, billing, live model calls, email delivery or business-table writes are
included. Hosted schema/configuration saves and deployment require explicit owner
authorization before execution.

1. Sign into the existing Render and Neon accounts. Confirm the service compute
   plan and Neon project are Free. Do not enable billing or select an upgrade.
   Render's service header was observed as Free on 2026-12-21. Neon plan and
   remaining account-specific settings still need verification.
2. In the existing Render service's Settings, set Auto-Deploy to Off before pushing.
   This prevents a commit from deploying ahead of CI. Keep the existing service URL
   `https://businessflow-ai-qmp9.onrender.com` unless the dashboard shows another URL.
3. Confirm the local candidate from repository root:

   ```powershell
   Set-Location E:\businessflow-ai
   git status --short
   git rev-parse 8b188f1
   ```

   Expect the exact candidate SHA above. Do not stage or publish ignored `.env`
   or credential files. Documentation edits after this candidate do not change
   its source. The agent has not pushed.
4. On GitHub, open the passing CI run linked above and confirm its SHA is the one
   selected in Render. All four jobs were observed successful. If selecting a
   newer revision, verify its own CI; do not reuse another commit's passing result.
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
