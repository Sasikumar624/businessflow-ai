# BusinessFlow AI: Project Review and Improvement Plan

Review date: 2026-12-23

Reviewed source: `a7e4f6c`

Document status: IN_PROGRESS; initial correctness batch implemented, acceptance incomplete

Project status: IN_PROGRESS; existing D9.3 and release gates remain open

## 1. Purpose and authority

This document preserves the repository-wide review requested by the owner and turns every recommendation into a traceable implementation checklist. It covers customer onboarding, staff and approver experience, authentication, accessibility, operational efficiency, useful differentiation, and release readiness.

The owner authorized creation of this document first. Recording a recommendation does not mean it has been implemented, tested, or separately approved for rollout. Before implementing a ticket, inspect current source, confirm its authorized scope and dependencies, and reproduce the relevant problem. Do not assume that source remains identical to the reviewed revision.

The [approved project guide](../businessai-agent.md), [agent instructions](../AGENTS.md), and [sprint log](sprint.md) remain authoritative. This document supplements them; it does not silently supersede security rules, sprint gates, or approved architecture. Record future implementation evidence in the ticket and sprint log.

### Non-negotiable boundaries

- Keep incremental LLM and hosting spend at ₹0. Never enable billing or a paid fallback.
- Use synthetic data only. Keep replay visibly distinct from live inference.
- Require an authorized independent human to approve the exact plan before business-table writes, including profile and checklist changes.
- Never allow the model to execute SQL, send email, approve itself, grant permissions, or choose arbitrary tools.
- Preserve server-side authorization, scope isolation, immutable proposals, transactional receipts, duplicate protection, fencing, and bounded recovery.
- Preserve the modular monolith, PostgreSQL persistence, static frontend, and private MCP process. No new queue, microservice, vector store, or general autonomous assistant is required by this review.
- Do not commit, push, deploy, provision resources, perform destructive operations, or change hosted schema without the applicable authorization.
- Keep email notifications and email automation for the final stage. Real email sending is currently outside the approved guide and requires an explicit scope change.

### Default product target

Prioritize the existing synthetic portfolio MVP. Broader production requirements are future release requirements, not claims about current readiness or authorization to use real customer data. Complexity estimates below are relative engineering assessments, not time or cost commitments.

## 2. Current system and review conclusion

The application uses a Next.js static frontend, FastAPI, PostgreSQL, LangGraph planning/checkpoints, and private MCP execution. The flow is:

**Staff intake → deterministic validation → immutable proposal → independent approval → authorized sandbox execution → verification and report.**

Existing capabilities include separate employee/approver access, operator registration with owner activation, customer records, profiles, checklist tasks, templates, CSV staging, request filtering, version comparison, approvals, execution receipts, and recovery. Email remains draft only; no real CRM is connected.

The foundation for controlled execution is strong. The largest product weaknesses are fragmented entry points, incomplete clarification and recovery presentation, inconsistent status semantics, repeated navigation, and missing rendered acceptance evidence. Correctness and completion of existing journeys should precede feature expansion.

### Evidence classifications

- **Confirmed source finding:** directly supported by the reviewed code; runtime reproduction may still be required before changing it.
- **Proposed enhancement:** a product improvement, not a claim that existing behavior is defective.
- **Validation gap:** a behavior or release condition not established by this review.

## 3. Findings and coverage matrix

Priorities: **P0** = correct before acceptance; **P1** = core usability/workflow; **P2** = productivity improvement; **Final** = deliberately deferred. Sizes: Small, Medium, Large. All implementation entries start unchecked.

### Original correctness and usability findings

| Review finding | Classification | Checklist coverage |
| --- | --- | --- |
| Northstar preview shows Jordan Lee, but the saved fixture uses Dev Patel. | Confirmed source finding | BF-001 |
| Individual execution steps inherit whole-run verification, obscuring partial success. | Confirmed source finding | BF-002 |
| Workspace planning drops missing-field/failure details and lacks a coherent clarification journey. | Confirmed source finding | BF-003 |
| Workspace loading replaces editors and can discard unsent form state. | Confirmed source finding | BF-004 |
| Home and workspace provide different onboarding interfaces and capabilities. | Confirmed source finding | BF-005 |
| Waiting approval and workspace queues require manual refresh. | Confirmed source finding | BF-006 |
| Approval age uses original request creation rather than current proposal readiness. | Confirmed source finding | BF-007 |
| Completed operations can be described as completed onboarding despite open checklist tasks. | Confirmed source finding | BF-008 |
| Milestones contain inferred Recorded labels rather than individual evidence checks. | Confirmed source finding | BF-008 |
| Customer Requests and History largely repeat the same list. | Confirmed source finding | BF-009 |
| Template editing rebuilds task metadata from titles and defaults. | Confirmed source finding | BF-010 |
| Ordinary intake can create another proposal on repeated submission. | Confirmed source finding | BF-011 |
| Home history is limited to 25 entries and labels different request types as onboarding. | Confirmed source finding | BF-012 |

### Remaining review coverage

| Review area | Recommendations preserved | Checklist coverage |
| --- | --- | --- |
| Staff productivity | My work, next action, responsible role, blocked/overdue work | BF-013 |
| Duplicate handling | Contextual read-only email checks and existing-customer links | BF-014 |
| Proposed changes | Saved versus proposed values and pending-change visibility | BF-015 |
| Approver productivity | Focused queue review, return context, next request, readable differences | BF-016 |
| Approval/recovery | Durable decision versus execution state, reload and network interruption | BF-017 |
| Approval volume | Group related checklist changes into one exact proposal | BF-018 |
| Sign-in experience | Evaluate wrong-tab friction, preserve secure role authority | BF-019 |
| Navigation/session | Preserve destinations, account menu, consistent sign-out | BF-020 |
| Account lifecycle | Pending activation guidance, owner operations, future recovery | BF-021 |
| Language and errors | Consistent terminology, field errors, actionable failures | BF-022 |
| Accessibility | Focus, semantics, announcements, repeated actions, zoom, contrast, keyboard and screen reader | BF-023 |
| Runtime efficiency | Batched queries, independent panel reads, measured latency/query counts | BF-024 |
| Observability | Include profile/task tools in sanitized telemetry | BF-025 |
| Documentation | Reconcile source/schema/rollout evidence; architecture and interview documents | BF-026 |
| Release readiness | Current-revision quality gates, rendered journeys, packaging and hosted evidence | BF-027 |
| Innovation | Explainable next-action panel | BF-013 |
| Innovation | Approval readiness summary | BF-028 |
| Innovation | Recovery impact preview | BF-029 |
| Innovation | Bottleneck measurements | BF-030 |
| Email last | Notifications/automation after core acceptance and separate scope approval | BF-031 |

## 4. Implementation checklist

For every entry, change status to IN_PROGRESS only when work starts. Mark VERIFIED only after its acceptance criteria and applicable quality gates pass. Record actual commands, revision, outcomes, limitations, and evidence links. A dependency means its relevant behavior must be stable first; it does not authorize starting another ticket automatically.

### BF-001 — Align sample preview with the actual fixture

- [ ] **Status: IN_PROGRESS. Priority: P0. Complexity: Small. Dependencies: none.**
- **Problem/evidence:** [home sample](../frontend/app/page.tsx) displays Jordan Lee / jordan@northstar.test; [Northstar fixture](../backend/app/fixtures/northstar_onboarding.json) uses Dev Patel / dev@northstar.test. The replacement-sample labels in [plan review](../frontend/components/plan-review.tsx) also duplicate fixture metadata.
- **Change/benefit:** use one authoritative sample-summary contract for selection, correction, consent context, and preview; remove conflicting hard-coded facts. Users review the contact actually being planned.
- **Acceptance:** both packaged examples show matching company/contact/email before submission and in the stored proposal; switching examples clears confirmations; replay remains explicit and makes no live call.
- **Verification evidence:** pending fixture/UI contract regression and rendered sample selection.

- **Implementation evidence:** 2026-12-24: generated public summaries from authoritative backend fixture requests; home and replacement selectors share them. Offline contracts check both contacts/emails and confirmation gating; static export and image build pass. Rendered sample selection remains blocked/pending; ticket stays IN_PROGRESS. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-002 — Report partial effects accurately per step

- [ ] **Status: IN_PROGRESS. Priority: P0. Complexity: Medium. Dependencies: none.**
- **Problem/evidence:** [verification service](../backend/app/services/verification.py) derives receipt verification and step success from overall run verification. A later failure can make an earlier committed step appear failed.
- **Change/benefit:** verify each receipt and target independently; keep overall completion separate. Show committed, verified, failed, pending, and unknown effects honestly, without implying rollback.
- **Acceptance:** when customer creation succeeds and CRM fails, the customer step remains accurately represented; the failed step is identified; the overall request is not complete; recovery reuses existing effects without duplication.
- **Verification evidence:** pending isolated PostgreSQL/MCP partial-failure, mismatch, and recovery regressions plus report rendering.

- **Implementation evidence:** 2026-12-24: per-receipt target/digest verification and verified-only counts are independent of overall completion. Real MCP partial CRM denial, crash, mismatch and receipt-reuse recovery regressions pass within the 165-test isolated suite. Started attempts without an active lease and timeouts without verified receipts are Unknown. Rendered partial-report acceptance remains pending. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-003 — Complete clarification and correction

- [ ] **Status: IN_PROGRESS. Priority: P1. Complexity: Medium. Dependencies: none.**
- **Problem/evidence:** [workspace response parsing](../frontend/lib/workspace.ts) retains only run ID/status; [planning responses](../backend/app/services/workspace_operations.py) include missing fields and failure information that the form cannot explain. Needs-input details are not available through the current report contract.
- **Change/benefit:** expose authorized saved intake and clarification details; preserve typed missing fields, reason, and failure information; provide a prefilled correction path for the same eligible request. Keep rejected requests terminal and use linked follow-ups where appropriate.
- **Acceptance:** missing data, conflicting instructions, duplicate email, and planning failures each explain what to do; reload retains an actionable correction; correction preserves profile/template/action context, requires fresh confirmations, and invalidates old approval. Partially executed runs cannot replan.
- **Verification evidence:** pending API/parser, scope, stale-plan, correction-after-reload, and browser tests.

- **Implementation evidence:** 2026-12-24: authorized saved-checkpoint intake/clarification API and prefilled correction form preserve workspace/template/action snapshots. Fresh confirmations, locked version check, stale denial, scope denial and zero preapproval effects pass with fake inference and real PostgreSQL. Field IDs are unique beside new intake; action copy uses saved actions. Broader rendered conflicting/duplicate/rejected/partial correction acceptance remains pending. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-004 — Preserve unsent editor state

- [ ] **Status: IN_PROGRESS. Priority: P1. Complexity: Medium. Dependencies: none.**
- **Problem/evidence:** [workspace page](../frontend/app/workspace/page.tsx) replaces workspace content while loading, unmounting request/profile/task editors during filters and refresh.
- **Change/benefit:** separate list/panel refresh state from editor lifetime; retain unsent values and warn before intentional navigation discards changes. No password, token, or sensitive data persistence in browser storage.
- **Acceptance:** filtering, pagination, refresh, and background reads preserve active form values; explicit discard clears them; changing customer cannot carry values into another customer's editor. Deliberate form edits continue to clear required confirmations.
- **Verification evidence:** pending component/browser interaction checks, including session expiry and navigation.

- **Implementation evidence:** 2026-12-24: refresh retains mounted content; customer-keyed profile/task editors retain their base revision and block stale submission until discard. Navigation, Back and unload have unsent-edit guards; explicit discard remounts editors. Offline handlers verify stale profile/task preservation and reset; complete filter/paging/session-expiry/browser acceptance remains pending. Conservative workspace-wide dirty tracking can still warn after a successful submission; refine during rendered acceptance. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-005 — Consolidate onboarding entry points

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Large. Dependencies: BF-003, BF-004.**
- **Problem/evidence:** [home](../frontend/app/page.tsx) and [workspace](../frontend/app/workspace/page.tsx) use different forms, navigation, terminology, history, and correction paths.
- **Change/benefit:** establish one staff workspace with reusable intake and review components; keep login/replay entry clear and preserve existing direct request URLs. Use the existing static-export routing model.
- **Acceptance:** staff can find customers, create/correct requests, and track results without choosing between competing interfaces; approvers reach their queue; replay remains usable within its actual permissions; direct reload and old request links work.
- **Verification evidence:** pending role/routing, static export, direct reload, and end-to-end browser checks.

### BF-006 — Refresh pending work without interrupting users

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: BF-004.**
- **Problem/evidence:** [home polling](../frontend/app/page.tsx) handles planning/execution but not waiting approval; the workspace uses manual refresh.
- **Change/benefit:** conservatively refresh visible pending queues/reports and display freshness. Stop on unmount, hidden views where appropriate, and terminal states; avoid overlapping requests and stale-response replacement.
- **Acceptance:** staff see an independent decision without manual reload; approvers see queue changes; edits and focus survive refresh; errors do not erase saved data; UI polling never executes or resumes a workflow.
- **Verification evidence:** pending timer/network, race, terminal-state, visibility, and cross-session browser checks.

### BF-007 — Measure current approval waiting time

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: none.**
- **Problem/evidence:** [workspace queue](../frontend/app/workspace/page.tsx) calculates waiting minutes from request creation. [request queries](../backend/app/services/workspace_queries.py) sort newest requests first.
- **Change/benefit:** distinguish request age from the current version's review-ready timestamp; provide an explicit waiting-time sort. Handle legacy unknown times honestly.
- **Acceptance:** replanning starts a new version's waiting period; terminal decisions stop waiting-time accumulation; timestamps have clear timezone presentation; no unsupported SLA promise is introduced.
- **Verification evidence:** pending timestamp/version tests and queue ordering checks; any migration requires review.

### BF-008 — Separate operation completion from onboarding progress

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: BF-002.**
- **Problem/evidence:** [workspace metrics/milestones](../frontend/app/workspace/page.tsx) label completed operations as onboarding completion and infer early milestones as Recorded. Manual tasks can remain open.
- **Change/benefit:** show verified operation completion separately from business checklist progress; derive each milestone from actual evidence and show Unknown when absent.
- **Acceptance:** completed execution with open tasks shows both facts; manual task completion cannot imply verified operations; legacy, partial, rejected, and failed requests never receive fabricated milestones. Dashboard counts and detail wording agree.
- **Verification evidence:** pending status/count, legacy, partial-effect, and rendered milestone tests.

### BF-009 — Give customer history a distinct purpose

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-008.**
- **Problem/evidence:** customer Requests and History in [workspace page](../frontend/app/workspace/page.tsx) render the same request list with minor explanatory differences.
- **Change/benefit:** make History a chronological customer timeline of proposals, decisions, approved changes, and execution outcomes; retain Requests as an actionable list. Reuse saved audit/receipt evidence.
- **Acceptance:** entries link to their source request and identify actor/time where authorized; ordering and pagination are stable; rejected proposals are not represented as saved customer changes; no extra model calls.
- **Verification evidence:** pending scoped timeline/API and browser checks.

### BF-010 — Preserve complete template task metadata

- [ ] **Status: IN_PROGRESS. Priority: P1. Complexity: Medium. Dependencies: none.**
- **Problem/evidence:** [template editor](../frontend/components/workspace-panels.tsx) loads task titles and reconstructs descriptions, dates, statuses, and completion notes with defaults. Save/cancel reset only part of editor state.
- **Change/benefit:** retain complete typed task objects when changing versions; make intentional resets explicit; clear the complete editor when appropriate.
- **Acceptance:** a richer existing template survives an unrelated edit without losing task fields; cancel/new-template paths do not retain unintended values; version conflicts are visible; old requests keep their original snapshots.
- **Verification evidence:** pending template round-trip, reset, stale-version, and snapshot tests.

- **Implementation evidence:** 2026-12-24: template editor retains complete typed task objects and exposes metadata fields. Save/cancel clear the entire editor. Offline actual-handler round trip preserves rich metadata on an unrelated rename and checks expected_version/reset; isolated backend version/snapshot regressions pass. Rendered template acceptance remains pending. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-011 — Prevent repeated intake proposals

- [ ] **Status: IN_PROGRESS. Priority: P1. Complexity: Medium. Dependencies: none.**
- **Problem/evidence:** ordinary [intake submission](../frontend/components/workspace-forms.tsx) creates another request when repeated; the CSV path already retains a durable linked request.
- **Change/benefit:** bind a submission identity to the authenticated owner and submitted content; repeated or uncertain submissions return the same request instead of another model action. Preserve deliberate new-request creation.
- **Acceptance:** double submission, lost response, reload/retry, and concurrent equivalent submission do not duplicate a proposal or quota-consuming planning action for the same submission; conflicting payload reuse is rejected; business-effect idempotency remains intact.
- **Verification evidence:** pending API/concurrency, quota, parser, and ambiguous-network tests.

- **Implementation evidence:** 2026-12-24: supplied submission UUID binds an authenticated owner, content digest and one conflict-safe run/audit reservation before inference. Initial version is checked under the planning lock. Concurrent PostgreSQL reservations share one run; API repeat/recovery lookup, conflicting content, account isolation and fake planner-call count tests pass. Browser retains only the identifier; deliberate new request rotates it. Legacy clients omitting submission_id receive a fresh identity, so must supply it for retry deduplication. Concurrent HTTP/quota and ambiguous-network rendered acceptance remain pending. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-012 — Make request history complete and identifiable

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Small–Medium. Dependencies: BF-005.**
- **Problem/evidence:** [home API client](../frontend/lib/api.ts) requests the first 25 runs; [home rows](../frontend/app/page.tsx) label all types Customer onboarding request. The workspace has richer summaries and paging.
- **Change/benefit:** reuse rich summaries and bounded pagination consistently, showing company, requester where authorized, type, status, and processing origin. Preserve filters/search/order in navigable URL state.
- **Acceptance:** users find requests beyond the first page; profile/task proposals are distinguishable; Back, refresh, direct links, and return from review preserve list context; empty states suit the user's role.
- **Verification evidence:** pending multi-page, mixed-type, navigation, and role-isolation tests.

### BF-013 — Build an explainable My work view

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-003, BF-006, BF-008.**
- **Problem/type:** proposed enhancement; counts and separate pages do not provide one actionable work list.
- **Change/benefit:** combine corrections, failed work, overdue tasks, and waiting decisions into role-specific sections. Each item explains its blocker, responsible role, and next permitted action using deterministic rules.
- **Acceptance:** recommendations match server permissions and current state; users can inspect why an item appears; no automatic approvals/actions or unsupported priority scores; no extra LLM calls. Define ordering transparently before implementation.
- **Verification evidence:** pending representative state/role tests and measurement of time to find and resolve work.

### BF-014 — Make duplicate checks contextual

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Small–Medium. Dependencies: BF-003, BF-004.**
- **Problem/evidence:** [intake](../frontend/components/workspace-forms.tsx) requires a separate duplicate-check button.
- **Change/benefit:** check a valid normalized email after deliberate entry/blur or a bounded debounce; show authorized existing-customer links and explain alternatives. Do not auto-merge.
- **Acceptance:** incomplete email does not issue requests; late results cannot replace newer email results; inaccessible customers are not disclosed; planning and execution retain authoritative duplicate/race checks.
- **Verification evidence:** pending normalization, stale response, access, duplicate race, and UI checks; compare duplicate-discovery timing.

### BF-015 — Show pending changes beside saved values

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-003, BF-008.**
- **Problem/type:** proposed enhancement; users can propose another change while existing proposals are difficult to compare with saved state.
- **Change/benefit:** show Saved and Proposed values, pending request links, revision, and decision status on profile/checklist screens. Warn about overlapping proposals without silently combining them.
- **Acceptance:** pending/rejected changes never appear as committed values; stale revisions require review; independently approved changes refresh saved values; all views remain scoped.
- **Verification evidence:** pending overlapping-proposal, revision, rejection, and browser tests.

### BF-016 — Focus approver review and readable differences

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: BF-005, BF-012, BF-015.**
- **Problem/evidence:** [queue links](../frontend/app/workspace/page.tsx) open the separate home dashboard; [comparison](../frontend/components/workspace-panels.tsx) presents technical field paths and serialized values.
- **Change/benefit:** provide a focused review with customer/requester context, readable before/after fields, changed actions, exact proposal, and expandable technical evidence. Preserve queue filters and provide Back and Next pending request.
- **Acceptance:** no approval occurs from a list alone; reviewers see all effects including draft text and checklist changes; historical versions are clearly read-only; stale decisions fail safely; next-request navigation handles an empty/changing queue.
- **Verification evidence:** pending stale/version/role tests and complete approver keyboard/browser journey; measure navigation and review time.

### BF-017 — Persistently distinguish approval from execution

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: BF-002, BF-006.**
- **Problem/evidence:** [home decision handler](../frontend/app/page.tsx) chains approval and resume, while approvalCommitted is transient client state.
- **Change/benefit:** read decision state from durable backend evidence and display Decision recorded separately from Execution status. Label the approval action clearly when it starts execution; recover from interrupted responses by inspecting state first.
- **Acceptance:** reload or connection loss after approval does not invite an unnecessary new decision; valid recovery uses the exact approved version; an active executor is not started again; partial effects remain visible.
- **Verification evidence:** pending approval/response-loss, reload, active-lease, concurrency, and safe-resume tests.

### BF-018 — Group related checklist changes for review

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium–Large. Dependencies: BF-010, BF-015, BF-016, BF-017.**
- **Problem/type:** proposed enhancement; each task edit currently produces an independent proposal and review interruption.
- **Change/benefit:** allow related checklist changes to form one explicit immutable proposal, using narrowly typed operations and bounded limits. This is not bulk approval of unrelated requests.
- **Acceptance:** approvers inspect every included change; revisions and task ownership are checked for every operation; ordering, partial failure, receipts, and recovery remain explicit; nothing writes before exact-plan approval. Review contract/migration changes before implementation.
- **Verification evidence:** pending multi-change validation, stale revision, partial-effect, protocol, and recovery tests; measure proposals per completed checklist update.

### BF-019 — Evaluate sign-in friction and login efficiency

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Small–Medium. Dependencies: none.**
- **Problem/evidence:** [staff access](../frontend/components/staff-access.tsx) requires selecting the matching role; [login](../backend/app/api/routers/auth.py) performs synchronous password verification in an async handler. Limits are process-local and IP-based; retry guidance is a fixed 60 seconds.
- **Change/benefit:** retain the approved tabs initially, measure wrong-tab friction, move expensive password verification off the event loop, and review account-aware throttling and accurate retry guidance. Consider unified sign-in with stored-role routing only after a separate UX decision.
- **Acceptance:** wrong credentials do not disclose role; wrong-tab failure does not rotate/revoke an existing session; registration cannot grant privileges; throttling does not blindly trust forwarded headers; password whitespace and password-manager support remain correct. Record single-worker limiter limitations.
- **Verification evidence:** pending auth regression, responsiveness measurement, throttling, role-tab keyboard, and sign-in completion checks.

### BF-020 — Preserve destinations and expose account controls

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: BF-005, BF-012, BF-019.**
- **Problem/evidence:** [workspace sign-in link](../frontend/app/workspace/page.tsx) preserves a role hint but not the original customer/filter destination; sign-out exists on home rather than consistently throughout the workspace.
- **Change/benefit:** retain an allowlisted internal destination through authentication/expiry and provide a consistent account menu/sign-out action. Server role remains authoritative.
- **Acceptance:** customer, queue, and request links resume correctly after sign-in; external/untrusted redirects are rejected; unauthorized destinations fail safely; sign-out clears private detail/editor state and returns to clear sign-in guidance.
- **Verification evidence:** pending redirect validation, expiry/relogin, direct-link, cross-role, and sign-out tests.

### BF-021 — Clarify activation and account lifecycle

- [ ] **Status: NOT_STARTED. Priority: P1 guidance; future management/recovery scope. Complexity: Small guidance / Medium–Large lifecycle. Dependencies: BF-019, BF-020.**
- **Problem/evidence:** [registration](../frontend/components/account-registration.tsx) creates an inactive operator; [owner CLI](../backend/app/cli.py) activates it. Recovery and an account-management interface are absent by design.
- **Change/benefit:** give concrete pending-activation instructions and an owner operating procedure. Specify future identity-verified recovery, deactivation/session revocation, and owner management separately before building those capabilities.
- **Acceptance:** signup responses retain non-enumeration protections; no automatic activation, role assignment, or self-approval; authenticated inactive-account guidance is accurate; owner activation does not grant approver rights. Recovery must not depend on email before the final email stage or use an unapproved substitute.
- **Verification evidence:** pending registration/activation guidance walkthrough; future lifecycle design and tests remain explicitly unapproved/unimplemented.

### BF-022 — Standardize terminology and actionable errors

- [ ] **Status: IN_PROGRESS. Priority: P1. Complexity: Medium. Dependencies: BF-003, BF-008, BF-017.**
- **Problem/evidence:** [home](../frontend/app/page.tsx), [workspace](../frontend/app/workspace/page.tsx), and [API client](../frontend/lib/api.ts) use inconsistent run/request labels and do not map normal FastAPI field-validation details. FAILED can be described as verification failed even when failure preceded execution.
- **Change/benefit:** use Staff, Approver, Request, Proposal, Customer, and Checklist task consistently. Keep run IDs/digests/tool names in technical details. Distinguish validation, quota, service failure, recorded approval, partial execution, and verification failure.
- **Acceptance:** field errors identify the field and correction; safe values are retained; quota errors give accurate retry guidance; unknown failures have a safe message and support correlation; planning failure never implies verification ran; primary button labels explain their actual effect.
- **Verification evidence:** pending error-envelope/parser, representative failure, copy consistency, and form checks.

- **Implementation evidence:** 2026-12-24 partial implementation: workspace parsing preserves missing_fields/failure_code; correction displays saved clarification/failure details; planning-stage failure no longer says verification failed. Broader terminology, field-error envelope/associations, quota guidance and copy acceptance are still unimplemented/open. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-023 — Complete accessibility acceptance

- [ ] **Status: NOT_STARTED. Priority: P1. Complexity: Medium. Dependencies: BF-004, BF-005, BF-016, BF-020, BF-022.**
- **Problem/type:** validation gap plus source-level opportunities. Existing labels, skip links, outlines, reduced-motion rules, textual statuses, and keyboard sign-in tabs are useful foundations; they do not establish conformance.
- **Change/benefit:** target WCAG 2.2 AA; associate field errors with controls; preserve/restore focus; give customer sections consistent navigation/tab semantics; announce concise changes rather than entire reports; use customer-specific repeated action names and understandable disabled-action explanations.
- **Acceptance:** keyboard-only and screen-reader journeys cover sign-in, registration, intake, correction, customer sections, review, rejection, and recovery; verify 200–400% zoom, narrow-screen reflow, contrast including control boundaries, target sizes, table scrolling, and unobscured focus. Automated scans supplement manual checks.
- **Verification evidence:** pending recorded browser/screen-reader/device/viewport results; do not claim WCAG conformance from lint or source review.

### BF-024 — Reduce database and panel refresh work

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-004, BF-006.**
- **Problem/evidence:** [customer queries](../backend/app/services/workspace_queries.py) call per-customer detail queries; request lists retrieve related owner/user/plan data per row. Overview reuses list queries for counts.
- **Change/benefit:** batch related reads, use aggregate queries for counts, and refresh independent panels without blanking the workspace. Preserve bounded pagination and scope filters; keep transactions short.
- **Acceptance:** measure before/after query count and response latency on identical synthetic datasets; results/counts/order match; access boundaries and date filters remain correct; no new performance percentage is claimed without observations.
- **Verification evidence:** pending query-count, correctness, isolation, and warm/cold latency measurements with sample sizes.

### BF-025 — Extend sanitized workspace telemetry

- [x] **Status: VERIFIED. Priority: P2. Complexity: Small. Dependencies: none.**
- **Problem/evidence:** [logging step allowlist](../backend/app/core/logging.py) contains only the original three tools, omitting profile/task identifiers from step telemetry.
- **Change/benefit:** include the bounded workspace step names and retain request/run/step correlation for support and recovery.
- **Acceptance:** five allowlisted tools have useful correlation; unknown names/fields and sensitive payloads remain excluded; protocol stdout stays clean; no credentials, raw requests, notes, or provider payloads appear in logs.
- **Verification evidence:** pending sanitized logging and real MCP stderr/protocol regressions.

- **Implementation evidence:** 2026-12-24 VERIFIED: six parameterized logging cases cover all five bounded step names plus unknown-name exclusion, request/run correlation and sensitive-field removal. Real MCP stderr/protocol and workspace regressions pass in the 165-test isolated suite; existing payload/exception redaction checks remain passing. Ruff/types/format pass. No raw request, notes, provider payload or credentials added to telemetry. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-026 — Reconcile documentation and release truth

- [ ] **Status: IN_PROGRESS. Priority: P1. Complexity: Small–Medium. Dependencies: update alongside each ticket; final pass after implementation.**
- **Problem/evidence:** [sprint](sprint.md) lists an older last code commit; [workspace guide](customer-workspace.md) and [hosting handoff](hosting-handoff.md) contain older schema/rollout statements than later sprint evidence. Expected architecture/interview files were absent during review.
- **Change/benefit:** reconcile current source, schema requirements, local versus hosted rollout, and exact revision evidence; add architecture and interview documents required by the guide; keep user guidance aligned with final behavior.
- **Acceptance:** distinguish observed migration from deployment and browser acceptance; commands match the chosen target/revision; relative links resolve; old evidence remains dated rather than rewritten as new verification; no secrets or invented deployment/ROI claims.
- **Verification evidence:** pending documentation/link review and reproducible setup checks; do not run hosted commands merely because they appear in instructions.

- **Implementation evidence:** 2026-12-24 partial implementation: added architecture/interview source documents, corrected current-versus-historical schema/rollout notes, added current review links and maintained sprint evidence. Observed local HEAD is a7e4f6c; this batch is uncommitted. Link/setup/current hosted/remote CI reconciliation remains a release gate; no hosted commands executed. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-027 — Establish current-revision release acceptance

- [ ] **Status: IN_PROGRESS. Priority: P1 release gate. Complexity: Medium. Dependencies: applicable P0/P1 tickets and BF-026.**
- **Problem/type:** validation gap; expanded workspace rendered acceptance and current deployment parity were not established by this review. Historical checks do not verify a different revision.
- **Change/benefit:** run applicable lint/format/types, full isolated PostgreSQL/MCP/security/recovery tests, static export and container smoke for the reviewed release revision. Verify current-revision CI; perform hosted work only when separately authorized.
- **Acceptance:** complete the scenario matrix below; inspect actual synthetic effects before/after approval and after recovery; verify direct reload/restart persistence, session isolation, quota protection, no email sending, and free-plan boundaries. Record exact SHA, environment, cold-start/memory measurements, failures, and blocked gates.
- **Verification evidence:** pending. D9.3 and overall release remain IN_PROGRESS until their own gates pass; do not infer readiness from this document.

- **Implementation evidence:** 2026-12-24 partial local evidence: full isolated suite 165 passed; seven offline frontend contract groups, Ruff/format/mypy, frontend lint/format/types/export and local image build pass. Image-only smoke and isolated local HTTP probes pass. Browser host unavailable; native sign-in AX observed but replay click was blocked by detected user input and screenshot did not show the target browser. Full authenticated rendered/accessibility, current remote CI/deployment, persistence/restart and free-plan measurements remain open. No release completion claim. See [dated sprint evidence](sprint.md#review-plan-correctness-batch--2026-12-24).

### BF-028 — Present an evidence-backed approval readiness summary

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-003, BF-014, BF-016.**
- **Problem/type:** proposed differentiator; reviewers repeatedly inspect scattered evidence.
- **Change/benefit:** summarize required-data completeness, explicit consent, duplicate-check scope/freshness, proposed changes, action dependencies, and outstanding blockers. Link every statement to underlying saved evidence; show the complete exact plan before decision.
- **Acceptance:** readiness never grants approval or replaces deterministic policy; unavailable checks are Unknown rather than Passed; no opaque AI confidence score or extra model call; stale evidence is clearly identified.
- **Verification evidence:** pending representative complete/missing/stale/duplicate tests; measure review time and avoidable rejection rate.

### BF-029 — Preview the effects of recovery

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-002, BF-017.**
- **Problem/type:** proposed differentiator; technical receipts do not readily explain which actions recovery will reuse or attempt.
- **Change/benefit:** show verified completed effects, the failed/unknown step, and remaining actions before an authorized resume. Explain that committed effects are retained, not rolled back.
- **Acceptance:** preview is derived from current plan/receipt/claim evidence; execution rechecks eligibility and never trusts the preview as authorization; changed/unknown state blocks or requests refresh; no automatic recovery, deletion, or replan.
- **Verification evidence:** pending crash, timeout-after-commit, active-lease, stale-state, and rendered recovery checks; measure recovery time and repeat-action attempts.

### BF-030 — Measure workflow bottlenecks

- [ ] **Status: NOT_STARTED. Priority: P2. Complexity: Medium. Dependencies: BF-007, BF-008, BF-013, BF-024.**
- **Problem/type:** proposed differentiator; counts alone do not show where onboarding time accumulates.
- **Change/benefit:** report stage waiting times, correction loops, overdue tasks, and approval backlog using saved timestamps/audit events. Separate replay/live, operation completion/checklist completion, and active/completed cohorts.
- **Acceptance:** define metric start/end events and denominators; mark missing legacy timestamps Unknown; preserve scope permissions; show sample size; do not present small-sample latency as an SLA or hypothetical time savings as measured ROI. No additional LLM calls.
- **Verification evidence:** pending metric-definition tests and synthetic event examples; baseline measurements precede benefit claims.

### BF-031 — Keep email notifications and automation last

- [ ] **Status: DEFERRED; NOT_IMPLEMENTED. Priority: Final. Complexity: requires separate design. Dependencies: BF-027, explicit scope approval.**
- **Problem/type:** owner sequencing requirement, not authorization to send messages. Existing email drafts already require human review.
- **Change/benefit:** after core workflow/accessibility acceptance, separately define notification recipients/triggers and whether sending is permitted. Review free-only feasibility, consent, failure handling, deduplication, and delivery evidence before any implementation.
- **Acceptance:** all earlier work retains draft-only behavior and zero emails sent; no SMTP/provider account, billing, background worker, or automatic sending is introduced by this review. Future sending remains deterministic and authorized; the model cannot send email.
- **Verification evidence:** none; blocked on future scope/design approval. No delivery claim is permitted.

## 5. Execution order and dependencies

Implement authorized tickets incrementally, with tests and sprint evidence after each meaningful change. The existing sprint's unfinished hosting ticket does not become completed or disappear because this backlog exists.

| Stage | Work | Exit condition |
| --- | --- | --- |
| 1: Correctness and preservation | BF-001, BF-002, BF-003, BF-004, BF-010, BF-011; begin BF-022 | Sample facts, partial effects, correction, template metadata, submission identity, and unsent state are reliable. |
| 2: Coherent core journey | BF-005 through BF-008, BF-012, BF-015 through BF-017, BF-019 through BF-023, respecting ticket dependencies | Staff and approvers can complete core journeys without competing interfaces, unexplained states, or avoidable loss of work. |
| 3: Productivity | BF-009, BF-013, BF-014, BF-018, BF-024, BF-025 | Less navigation/repetition with unchanged authorization and truthful evidence. |
| 4: Useful differentiation | BF-028, BF-029, BF-030; extend BF-013 | Recommendations and measurements explain real work using existing evidence. |
| 5: Release evidence | BF-026 continuously; BF-027 for the selected revision | Relevant quality, rendered, persistence, security, and authorized rollout gates have actual evidence. |
| 6: Email only afterward | BF-031 | Separate design/scope approval and free-only feasibility; current delivery prohibition remains until explicitly changed. |

Priority does not override dependencies or authorization. BF-021's future management/recovery and BF-031 remain design/scope items, not ready implementation instructions. BF-019 does not pre-authorize replacing the approved sign-in tabs.

## 6. Acceptance scenario matrix

These are required future checks, not observed results. Use isolated synthetic PostgreSQL targets for side-effect tests and actual MCP round trips where protocol behavior is under test.

| Journey | Required scenarios | Ticket coverage |
| --- | --- | --- |
| Authentication | Matching/wrong tabs, bad credentials, inactive account, registration, activation, expiry/relogin, password whitespace, destination preservation, sign-out | BF-019, BF-020, BF-021 |
| Intake | Both sample facts, live synthetic validation, missing/conflicting fields, duplicates, template/profile preservation, fresh consent | BF-001, BF-003, BF-010, BF-014 |
| Draft work | Filtering, refresh, pagination, navigation/discard, late responses, customer switching | BF-004, BF-006, BF-012 |
| Repeated submission | Double click, lost response, concurrent retry, deliberately new request | BF-011 |
| Approval | Distinct roles, readable exact proposal/draft, rejection reason, stale version, historical read-only view, changing queue | BF-015, BF-016, BF-017, BF-028 |
| Correction | Needs-input after reload, preserved context, invalidated old approval, terminal rejection and linked follow-up | BF-003, BF-012, BF-017 |
| Execution | Zero business effects before approval, ordered effects, individual verification, correct partial report, no false completion | BF-002, BF-008, BF-027 |
| Recovery | Crash after commit, timeout with possible commit, receipt reuse, active lease, stale worker/plan, no duplicate effects | BF-002, BF-017, BF-029 |
| Customer work | Saved versus pending values, stale revisions, task changes/grouping, distinct history, evidence-backed milestones | BF-008, BF-009, BF-015, BF-018 |
| Imports | Invalid headers/rows, normalized duplicates, correction/skip, consent reset, linked plan reuse, retry boundaries, account isolation | BF-003, BF-010, BF-011, BF-027 |
| Accessibility | Keyboard and screen reader, error associations, focus/announcements, zoom/reflow, contrast/targets, scrollable tables | BF-022, BF-023 |
| Operations | Query counts and latency, sanitized five-tool telemetry, exact revision packaging/CI, direct reload/restart, free quotas | BF-024, BF-025, BF-026, BF-027 |
| Metrics | Review-ready age, correction loops, separate completion concepts, missing timestamps, transparent cohort sizes | BF-007, BF-008, BF-013, BF-030 |
| Email boundary | Draft visible to reviewer, zero sends, no hidden email integration or paid service | BF-027, BF-031 |

## 7. Expected benefits and measurement

Benefits remain hypotheses until measured. Establish comparable synthetic baseline tasks before changes, then repeat with the same task set and record environment/sample size.

| Outcome | Measure | Main tickets |
| --- | --- | --- |
| Easier first use | Unassisted journey success, wrong-tab attempts, time to first valid proposal | BF-003, BF-005, BF-019, BF-022 |
| Less staff effort | Navigation/actions per request, lost edits, correction loops, duplicate discovery timing | BF-004, BF-011, BF-012, BF-013, BF-014 |
| Faster review | Review time, queue navigation, avoidable rejection, proposals per related checklist update | BF-007, BF-016, BF-018, BF-028 |
| Safer recovery | Time to identify partial effects, recovery completion, duplicate effects, repeat-action attempts | BF-002, BF-017, BF-029 |
| Better accessibility | Task success with keyboard/screen reader and recorded defects by criterion | BF-023 |
| Better runtime efficiency | Queries per endpoint, observed response latency, request volume, memory | BF-006, BF-024, BF-027 |
| Better operational visibility | Current-version waiting time, blocked/overdue work, stage bottlenecks | BF-007, BF-013, BF-030 |

No competitive uniqueness, production uptime, business savings, universal model accuracy, or accessibility conformance has been established by this review.

## 8. Actual review evidence and limits

The following commands/results were observed during the earlier read-only review in this conversation against source `a7e4f6c`. They are historical evidence for that review, not newly rerun checks for future implementation or proof of deployed-revision parity.

| Working directory / check | Observed result |
| --- | --- |
| `frontend`: `npm.cmd run lint` | Passed, exit 0. |
| `frontend`: `npm.cmd exec tsc -- --noEmit --incremental false` | Passed, exit 0. |
| `backend`: `.venv/Scripts/python.exe -m ruff check app migrations run_api.py tests ../scripts` | Passed, exit 0. |
| `backend`: `.venv/Scripts/python.exe -m mypy --platform linux --cache-dir NUL app run_api.py ../scripts` | Failed internally with mypy 2.4.1; not counted as a pass. |
| `backend`: `.venv/Scripts/python.exe -m mypy --platform linux --no-incremental app run_api.py ../scripts` | Passed, exit 0, 65 source files. |
| `backend`: `.venv/Scripts/python.exe -m pytest -o addopts= -q -p no:cacheprovider tests/test_planning_schemas.py tests/test_replay_provider.py tests/test_evaluation.py --tb=short` with replay/live-off/empty-key environment | Initial restricted run: 37 passed, 1 temporary-folder setup error. Permission-approved rerun: 38 passed, 1 existing FastAPI/OpenTelemetry deprecation warning, exit 0. These are offline schema/replay/corpus checks, not live-model or full integration evidence. |
| Read-only HTTP to `http://127.0.0.1:3000` | `/health`, `/ready`, `/`, `/workspace`: 200. Unauthenticated `/api/v1/auth/me`: 401. |
| Git tracked status during review | No tracked changes. |
| CUA browser inventory | Browser access host unavailable; no authenticated rendered walkthrough or screenshot acceptance. |

### Unverified in this review

- Full PostgreSQL/MCP/security/recovery regression suite for the reviewed source.
- Authenticated rendered staff/approver journeys and expanded workspace acceptance.
- Mobile rendering, screen-reader behavior, full keyboard/zoom/contrast acceptance.
- New live-model workspace acceptance or broader model quality.
- Exact source/image/deployed revision parity, remote CI, current hosted behavior, current free-plan entitlement, cold-start/memory behavior, and production readiness.

No application changes, live inference, business-table writes, hosted migration, email, billing, commit, push, or deployment were performed for the review. Documentation creation is a separate follow-up and does not change those review observations. The project remains IN_PROGRESS.

## 9. Reference standards and related documentation

- [WCAG 2.2](https://www.w3.org/TR/WCAG22/): acceptance reference for accessibility; not a conformance claim.
- [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html): reference for throttling, authentication, and session/recovery design.
- [User guide](user-guide.md), [customer workspace](customer-workspace.md), [evaluation](evaluation.md), [observability](observability.md), [deployment](deployment.md), [hosting handoff](hosting-handoff.md), and [CI](ci.md).

## 10. Completion record

- At creation, all 31 entries were unchecked. On 2026-12-24 BF-025 is VERIFIED; nine entries are IN_PROGRESS, twenty remain NOT_STARTED, and BF-031 remains DEFERRED. The plan is incomplete.
- Every recommendation from the review is mapped in Section 3; implementation scenarios are mapped in Section 6.
- Before closing an entry, add its actual verification evidence and update the sprint log. Keep blocked or failed checks explicit.
- Do not mark the overall plan complete while an applicable acceptance gate remains unverified. Deferred scope must stay labelled rather than silently counted as implemented.
