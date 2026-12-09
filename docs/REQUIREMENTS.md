# Citizen workflows

Scope follows [project context](PROJECT_CONTEXT.md). These are target behaviors beyond the M1 health check.

## Foundation

1. Convert a natural-language goal into validated constraints. Ask about material ambiguity. Discover operations by capability, mode, jurisdiction and authorization. Reject unsupported steps before dispatch.
2. Show an editable dependency graph with reasons, evidence, uncertainty and required approvals. Gather independent reads concurrently within provider limits. Validate transformations at each boundary. Persist progress, references and redacted audit events.
3. Display per-step state and overall outcome, including incomplete handoffs. Resume safely after restart. Reconcile ambiguous effects before retry or replacement. Apply [security controls](SECURITY.md) to each action and disclosure.

## First vertical slice

Take a dated interstate journey request through validation, one evidenced transport lookup or official handoff, result review and explicit outcome tracking. Start with an authorized read if available. Show unavailable data honestly. A link opening proves neither inventory nor completion. Expand this path incrementally as persistence, comparison and recovery become available.

## Travel MVP acceptance

| Scenario | Observable result |
| --- | --- |
| Bengaluru to a Tamil Nadu destination | Compare direct and connecting bus and rail options from eligible candidates. Explain rank by total known fare, duration, transfers, availability and citizen preferences. Show missing costs and stale observations. |
| Overnight bus to rail transfer | Match exact stops, account for local dates, transfer travel and minimum buffer. Reject impossible connections and flag unknown transfer times. Identify separate tickets and unprotected connections. |
| Document or permit dependency | Check current official rules for destination, date, vehicle and exemptions. Show unknown when unresolved. Request only necessary documents with purpose-specific consent. Require separate approval for onward disclosure and submission. |
| Lost response or missed connection | Reconcile existing references and preserve valid legs. Compare replacement bus, rail or mixed journeys from the actual location and time. Show changed cost, permit implications and cancellation exposure. Require fresh approval before consequential changes. Escalate if unresolved. |
| Restart, denial or revoked consent | Restore the last durable state, block disallowed actions and report remaining work without duplicate effects. |

## Later scope

Provide an application activity view scoped to the authorized viewer. Show actual agent identity, assignments, status, timing, failures and outcomes from execution events. Distinguish deterministic steps and human work. Never infer activity from a proposed plan or expose private reasoning.

Flights, cabs, hotels, tourism, payments and other government services such as UMANG, VAHAN, SARATHI and e-Shram remain future candidates. API Setu may facilitate onboarding without becoming a sixth integration.
