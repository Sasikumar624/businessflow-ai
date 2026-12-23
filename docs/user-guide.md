# Using BusinessFlow AI

BusinessFlow AI is a synthetic onboarding sandbox. It prepares a proposed plan,
requires a separate person's approval of that exact plan, then creates sandbox
customer/CRM records and saves a welcome-email draft. Email delivery is disabled.

## Complete an onboarding request

### Choose the right sign-in tab

Choose **Employee / Operator** to prepare onboarding requests, or **Approver** to
review plans. The workspace owner assigns the account role; selecting a tab never
changes permissions. If correct credentials are entered under the wrong tab, an
amber message offers the correct sign-in option. Switch tabs and enter the password
again. Wrong passwords remain generic errors and an unsuccessful attempt does not
replace an existing signed-in session.

Employee sign-in opens the onboarding dashboard. Approver sign-in opens the
approval queue, unless you opened a specific request link: that request remains
the destination. The queue's signed-out link preselects Approver. Use separate
browser profiles when testing both roles; one profile holds one active session.
An already signed-in account stays signed in when you reload the page.

The tabs support Left/Right arrows and Home/End, followed by Tab to enter the form.
Create account is available only under Employee. Approvers should contact the
workspace owner for access.

### Create an operator account

On the signed-out dashboard, select **Employee / Operator**, then **Create account**. Choose a username
(3–64 letters, numbers, dots, underscores or hyphens) and a password of 12–128
characters, then confirm the password. Password spaces are significant. The
response is deliberately generic if a username already exists; signup never
replaces an existing password or changes a role.

New accounts wait for activation. Share your username with the workspace owner;
do not share your password. The owner reviews who should have access and runs
this command from the repository root, replacing `chosen.username`:

```powershell
docker compose exec app python -m app.cli activate-operator --username chosen.username
```

After activation, select **Back to sign in** and use your credentials. An operator
can prepare requests but cannot approve them. Approvers remain separately
provisioned by the owner. Registration has no role selector, automatic activation, email
verification/delivery or password recovery in this release. Activation allows the
configured private planner mode, including quota-limited live inference when
enabled; signup itself makes no model call or customer/CRM/draft write.

### Use your active account

1. Sign in with an **operator** account. Private ownership now follows your active
   account across logins; use a current authenticated session to access it.
2. Check the processing mode. **Replay** offers two fixed fictional customers;
   it uses saved plans and makes no LLM calls. You cannot enter arbitrary customer
   details in replay. **Private live** accepts fictional company/contact details
   and an email ending in `.test`, when the server and operator session enable it.
3. For live intake, enter the details and optionally describe the request. Confirm
   that every entry is synthetic and explicitly confirm processing consent.
   Editing a field clears both confirmations. Select **Prepare customer plan**.
4. Read the proposed customer details, selected actions, and any email subject/body.
   Creating a plan does not create business records. Correct missing or incorrect
   details before approval; a correction produces a new plan version/fingerprint.
5. Have a separate authorized person sign in as **approver** in another browser
   profile or incognito window. Share the run URL with the approver, who must
   inspect and approve the exact version and fingerprint. Signing out no longer
   removes private account ownership; a disabled account still blocks execution.
6. After approval, inspect the run report. A successful new onboarding has verified
   sandbox customer/CRM records, an email draft, and tool receipts. Check actual
   reported counts rather than assuming execution succeeded.
7. For a verified completed run, select **View approved plan and email draft** to
   read the saved draft. **Zero emails sent is expected**. There is no SMTP setup,
   real CRM integration, or automatic email delivery in this project.

## Why live AI may be off or fail

In replay, live AI is intentionally off. An approver does not submit live plans.
Live intake requires a private operator session, server `LLM_MODE=live`,
`LLM_LIVE_ENABLED=true`, and a valid server-only Groq key. These are deployment
settings; the page cannot grant itself access. Preserve the existing free-only
quota policy and confirm provider free entitlement before enabling live use.
Never enable billing or use real customer information.

Live errors distinguish rejected server credentials, provider rate limits,
connection failure, timeout, rejected requests, invalid output, and application
quotas. They do not reveal credentials or raw provider responses. A generic old
`planner_unavailable` error does not establish which cause occurred. Failed
planning does not authorize business writes; execution failures require inspection
of receipts and verified effects before any retry.

## Find customer details and manage onboarding

Open **Customer workspace** from the dashboard. **Customers** provides search,
filters and saved profiles, tasks, drafts and related request history. Profile and
task edits create new proposals requiring independent approval. **Requests** and
**Approvals** expose status/type/mode/date filters, saved versions and rejection
reasons. **Imports** validates a small synthetic CSV before individual planning;
**Templates** stores reusable versioned onboarding configurations.

See [customer-workspace.md](customer-workspace.md) for the complete procedure,
limits, migration boundary and verification evidence. These expanded features
require schema `0006_customer_workspace`; they have not been deployed to the
existing hosted service.

## Current rollout boundary

These workflow improvements are local source changes until reviewed, committed,
checked in CI, and explicitly deployed. The existing hosted replay page does not
gain custom intake just because the local implementation passes tests. Follow
[hosting-handoff.md](hosting-handoff.md) for the deployment process; D9.3 remains
incomplete pending the outstanding hosted verification gates.
