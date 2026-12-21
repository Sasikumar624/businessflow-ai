# Using BusinessFlow AI

BusinessFlow AI is a synthetic onboarding sandbox. It prepares a proposed plan,
requires a separate person's approval of that exact plan, then creates sandbox
customer/CRM records and saves a welcome-email draft. Email delivery is disabled.

## Complete an onboarding request

1. Sign in with an **operator** account. Keep this session signed in throughout
   approval and execution.
2. Check the processing mode. **Replay** offers two fixed fictional customers;
   it uses saved plans and makes no LLM calls. You cannot enter arbitrary customer
   details in replay. **Private live** accepts fictional company/contact details
   and an email ending in `.test`, when the server and operator session enable it.
3. For live intake, enter the details and optionally describe the request. Confirm
   that every entry is synthetic and explicitly confirm processing consent.
   Editing a field clears both confirmations. Select **Prepare customer plan**.
4. Read the proposed customer details, three actions, and email subject/body.
   Creating a plan does not create business records. Correct missing or incorrect
   details before approval; a correction produces a new plan version/fingerprint.
5. Have a separate authorized person sign in as **approver** in another browser
   profile or incognito window. Do not sign out the operator to switch accounts:
   that ends the session required for execution. Share the run URL with the
   approver, who must inspect and approve the exact version and fingerprint.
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

## Current rollout boundary

These workflow improvements are local source changes until reviewed, committed,
checked in CI, and explicitly deployed. The existing hosted replay page does not
gain custom intake just because the local implementation passes tests. Follow
[hosting-handoff.md](hosting-handoff.md) for the deployment process; D9.3 remains
incomplete pending the outstanding hosted verification gates.
