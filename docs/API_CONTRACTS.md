# Contracts

## M1 local HTTP surface

`GET /health` returns HTTP 200 and JSON `{"status":"ok"}`. It reports process responsiveness only. The browser requests the relative path through Vite. A network failure, error response or unexpected payload must never display a healthy result. No citizen input, credentials or dependencies on provider uptime.

## M2 journey and operation discovery

`POST /api/journeys` accepts exactly `{"origin":"Bengaluru","destination":"Ooty","date":"2030-01-15","travel":"both"}` with a variable ISO calendar date (today or later in India) and travel choice `bus`, `rail` or `both`. Invalid inputs return 422. Success echoes the request and returns ordered `steps`, plus null `fare`, `availability` and `permit_required`. Steps are independent checks. They do not establish a through service, connection or reservation.

The shared [registry](../src/govbridge/capabilities.py) resolves a provider and operation to an immutable capability with mode and nullable URL. Only ASSISTED may carry an exact approved HTTPS destination. Unknown pairs and disabled direct calls resolve to UNAVAILABLE. The browser separately checks provider, operation and destination before offering a link. The local request performs no provider call. Opening a link does not update a report. Reports remain user-entered, unverified and page-local. No personal data or credentials are needed.

## Proposed extensions beyond the assisted slice

These names describe internal operations. They imply no external endpoint or permission. See [integration evidence](INTEGRATIONS.md) and [security gates](SECURITY.md).

Every adapter advertises capabilities per operation, mode, restrictions, evidence date, required scopes and input schema. Reject unsupported operations before dispatch. Validate requests and provider output. Return provider, operation, mode, observation time, expiry if known, provenance, normalized result, warnings and outcome. Distinguish invalid input, denied, unavailable, stale, rate limited, transient failure and uncertain submission. Preserve retry guidance. Missing facts stay unknown.

- **LIVE** requires verified production permission. **SANDBOX** requires official test access. **ASSISTED** returns an allowlisted handoff and awaits evidence. **MOCK** is visibly synthetic and isolated from real transactions. Never downgrade silently or mix simulated inventory into actionable results.
- Common operations cover discovery, validation, execution, status and reconciliation. Document requests bind consent to issuer, recipient, fields, purpose and expiry. Return minimal references. Permit checks take destination, date, mode, vehicle and exemptions. Return required, exempt or unresolved with effective source, then separately gate any application.

### Transport specialization

KSRTC, TNSTC/SETC and IRCTC implement the same optional operations. Preserve original operator codes and passenger-level states.

| Operation | Required normalized information |
|---|---|
| Search routes and schedules | Provider, operating corporation, service ID, mode, class, ordered stops, provider and canonical terminal IDs, state, boarding and arrival times with date and zone |
| Quote fare | Currency, exact minor units, passenger basis, fees, taxes, total, validity and unknown components |
| Check availability | Observation time, class, quota, seats if known, available/sold out/RAC/waitlisted/unknown and raw details |
| Read cancellation policy | Channel, eligibility, partial cancellation support, time bands, origin or boarding reference, penalties, nonrefundable items and source |
| Prepare and book | Revalidated offer, approved payload reference, stable operation ID, provider transaction and reservation references when issued |
| Track, cancel, check refund | Independent payment, booking, passenger allocation, cancellation and refund states with evidence and time |

An itinerary contains ordered legs and explicit transfers. Resolve ambiguous terminals with the citizen. Include transfer travel time and minimum buffer across midnight and state boundaries. Reject infeasible links and flag unverified ones. Treat tickets as independent unless linked protection is evidenced. Rank by user constraints, elapsed time, comparable total cost, availability, transfers and cancellation exposure. Show missing fares and assumptions. Refresh before action.

Persist intent, approval scope, operation ID and attempt before a write. Deduplicate callbacks. Reconcile uncertain outcomes using authoritative references or human follow-up. Resume pending checks after restart. Preserve confirmed legs during replanning. Recheck permit and document needs, obtain fresh approval for changed actions and track compensation separately.

### Future application activity view

Emit access-controlled events with workflow, task, actual actor or agent ID, assignment, dependencies, attempt, status, start/end, sanitized failure and outcome reference. Derive elapsed time and concurrency from recorded events. Distinguish human, deterministic and model work. Show pending and interrupted attempts truthfully. Test isolation between citizens, redaction, failure display and restart continuity.

## M3 implemented adapter interface

OperationRequest validates provider, operation and optional operator.
OperationResult includes the request, registry capability, outcome,
timezone-aware observation timestamp, local provenance and message.

The central adapter registry discovers all five providers and dispatches
validated operations. Assisted operations return AWAITING_USER.
Unavailable operations return UNAVAILABLE without a destination.

TNSTC and SETC identities are preserved separately.
The journey endpoint uses adapter dispatch while retaining its M2
response schema. No provider network calls are performed.

Full transport normalization, provider payload mapping and transfer
validation remain M4 work.


## M4 implemented interoperability

Canonical models represent locations, terminals, transport
services, fares, availability, journey legs and transfers.

Three synthetic provider formats are normalized into common
transport models. Interstate and overnight journeys are supported.

Transfer assessments distinguish FEASIBLE, INFEASIBLE and
UNVERIFIED. Ranking excludes infeasible and sold-out journeys.
Transfer feasibility and known availability take priority over
cheapest, fastest or fewest-transfers preferences.

GET /api/providers returns all five registered provider identities.

POST /api/simulations/journeys accepts optional origin,
destination and preference fields.

Supported values:
- origin: Bengaluru
- destination: Ooty
- preference: cheapest, fastest, fewest_transfers

Unsupported fields and values return HTTP 422.

Responses include MOCK mode, SYNTHETIC provenance,
actionable=false, warnings and ranked itineraries.

Simulation uses fixed single-passenger demonstration data.
Transport fares exclude terminal transfer costs.
Tickets are independent and connections are not guaranteed.

No simulated inventory enters the assisted journey endpoint.
No external provider requests or transactions are performed.

General-purpose provider payload validation and durable
execution remain future work.

## M5.2 internal intent contracts

CitizenIntent contains a goal, domain and typed constraints.
TravelConstraints supports canonical locations, departure date,
transport mode, passengers, budget in paise and preference.

IntentAssessment identifies missing information.

ClarificationResult returns READY, NEEDS_CLARIFICATION or INVALID.
All interpretations are non-actionable.

READY indicates planning readiness only, not authorization.
Natural-language extraction is a limited deterministic baseline.
The internal contracts are exposed through deterministic planning endpoints in M5.8.

## M6.10 local persistence API

All routes under /api/workflows require an exact Bearer token configured as GOVBRIDGE_LOCAL_TOKEN. The server assigns actor local-owner; owner fields and headers cannot select another actor. Configure GOVBRIDGE_DB_PATH for a local SQLite file. Request bodies are limited to 256 KiB. Workflow requests reject extra fields and return sanitized validation and persistence errors.

POST /api/workflows accepts a validated DependencyPlan in the plan field. GET /api/workflows/{id} returns the owner-scoped state, current plan and step summary. Consent routes grant and revoke scoped DigiLocker consent. Approval preview returns the exact action and hash; grant requires that reviewed hash, and revocation is explicit.

POST /api/workflows/{id}/claims requires step ID, approval ID and revision. POST /attempts/{attempt_id}/execute and POST /schedule require an explicit revision body. Additional routes acknowledge handoffs, run internal validation, preview and confirm citizen review, and finalize local workflow state. GET /progress returns derived state. GET /audit uses after_sequence and bounded limit (1–100), returning redacted events and the next cursor. POST /attempts/{attempt_id}/recover only reconciles an interrupted dispatch. It never invokes an adapter or grants new authorization.

All workflow IDs and actor identity are checked by persistence functions. Assisted execution returns external_completion_verified=false. Local finalization does not prove a booking or provider outcome. Recovery-specific audit semantics remain deferred and use the shared reconciliation event.

## M5 implemented planning endpoints

### POST /api/planning/intent

Accepts a JSON object containing only text.

Text must be a nonblank string of at most 2000 characters.

Returns:
- status: READY, NEEDS_CLARIFICATION or INVALID
- intent: structured citizen intent or null
- questions: clarification questions
- mode: DETERMINISTIC
- actionable: false

Malformed requests return HTTP 422.

### POST /api/planning/plan

Accepts a validated CitizenIntent containing goal, domain
and travel constraints.

Returns:
- plan: non-actionable dependency plan
- graph: topological order and dependency batches
- activity: measured planning worker activity
- mode: DETERMINISTIC
- actionable: false

Incomplete intents and invalid plans return HTTP 422.

Planning validates requested transport coverage, supported
operations, dependencies and final citizen review.

Provider operations require approval. Approval flags
describe requirements, not granted authorization.

Unknown fields, invalid integer types, invalid dates,
unsupported domains and consequential planning operations
are rejected.

Neither endpoint performs external inference, provider
requests, bookings, document retrieval or submissions.

## M7 recovery endpoints

All routes use the existing local bearer identity and workflow ownership checks.

- POST /api/workflows/{id}/replans/preview takes revision, failed_step_id, canonical location and timezone-aware available_from. Optional inputs are remaining_budget_minor, alternative_index and provider_unavailable. The response includes the proposed graph, affected and preserved IDs, ranked synthetic itinerary, provenance, external_completion_verified=false and proposal_hash. No candidate gives 422.
- POST /api/workflows/{id}/replans/accept takes the same fields plus reviewed_hash. It recomputes the proposal, checks the reviewed hash and supersedes the current revision. Use the returned revision for subsequent approval preview, grant, claim and execution.
- POST /api/workflows/{id}/attempts/{attempt_id}/recovery-assessment takes revision, signal and optional compensation (cancel, refund or rollback). The response describes local state, failure category, unknown provider outcome and any separately authorized compensation proposal. A submitted signal is an observation, never provider proof.
