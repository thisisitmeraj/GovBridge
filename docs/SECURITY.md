# Security boundaries

Bind development services to loopback, limit browser origins to required clients and return no configuration or personal data in health responses. M2 accepts only route, date and transport choice. Reject extra fields. Only the user can open an external site. Check the exact provider, operation and HTTPS destination on both sides, suppress referrers and never append request data. Keep user reports unverified and page-local. Use synthetic citizens. Keep secrets outside Git, browser bundles and logs. Examples contain placeholders only. Rotate exposed credentials. The following controls gate future sensitive operations.

| Threat | Required control | Verification |
| --- | --- | --- |
| Cross-user access or disclosure | Authenticate callers, enforce ownership on each object and tool, deny by default. Obtain revocable consent specifying data, recipient, purpose and expiry. Recheck on resume. | Try another user's ID, expired consent and an extra recipient. Require denial before access. |
| Credential or document leakage | Use scoped short-lived tokens, protected server-side secret storage and verified TLS. Prefer issuer references. Minimize fields, encrypt retained sensitive data, limit access and enforce deletion deadlines. Redact logs, traces, model input and errors. | Seed synthetic markers and check outputs, storage expiry and revocation. |
| Malicious prompts or provider content | Treat citizen text, documents, tool results and model output as untrusted data. Validate schemas, destinations, sizes and tool arguments server-side. Allowlist tools and endpoints by role. Never bypass CAPTCHA, authentication or platform restrictions. | Inject instructions to export data, change destination or invoke an unauthorized tool. Require rejection. |
| Unauthorized action | Show provider, mode, exact action, data, cost and consequences. Require explicit human approval for each booking, payment, cancellation, submission or consequential compensation. Bind approval to actor and immutable request, expire it and reject changed or replayed requests. Models cannot approve. | Change price after approval, replay approval and resume after expiry. Require fresh authorization. |

## Durable execution

Persist intent, approval reference and unique operation key before dispatch. Atomically claim work and record transitions. Track payment, issuance and refund separately with provider references. On timeout or restart reconcile against authoritative status before retrying. Bound retries with backoff to safe operations and reuse supported idempotency keys. If outcome remains unknown, suspend for human review. Preserve successful legs and explain compensation options. Never infer success from a redirect.

Audit actor, task, timestamps, mode, decision reason, redacted references, transition and outcome. Restrict audit access and retention. Test concurrent duplicate requests, lost acknowledgements, reordered callbacks and crashes around dispatch. Require at most one external effect and an explainable final or pending state. See [evaluation](EVALUATION.md).

## M6.9 verified controls

Recovery acquires the same attempt lock as execution and returns ACTIVE when the executor owns it. The outcome transaction revalidates current revision, ownership and historical approval/action integrity. An approval that expires or is revoked after dispatch began still permits reconciliation, since this records uncertainty without authorizing a new effect. Recovery never calls a provider adapter. Repeated recovery preserves state and does not add another reconciliation audit event. A recovery-specific reason or event type remains deferred.

## M6.10 local API boundary

The persistence API requires a configured strong local bearer token and assigns a fixed server-side actor. Caller-supplied owner headers are ignored. Authentication precedes database access. Workflow ownership is checked for every persisted resource. Request bodies have a 256 KiB cap, and typed bodies reject extra fields. Validation and persistence failures return sanitized responses. The local token is a single-user development credential, not multi-user authentication or a deployment-ready identity system.

## M5 implemented planning controls

- Strict request fields and bounded citizen input.
- Strict passenger and budget integer validation.
- Canonical ISO dates and rejection of past departures.
- Supported location and domain validation.
- Provider capability and operation allowlists.
- Deterministic rejection of cycles and invalid dependencies.
- Requested transport mode coverage checks.
- Mandatory citizen review and provider approval requirements.
- Consequential operations blocked by travel planning policy.
- Explicit external inference opt-in for internal AI calls.
- Bounded inference concurrency and retry attempts.
- Gemini credentials supplied through process environment variables.
- Synthetic data used for live inference verification.

## Outstanding planning security controls

Internal inference opt-in is not a durable consent mechanism.
Direct LLM client calls do not universally share the coordinator
inference budget.

Authentication, ownership, request-body size limits, rate
limiting, validation-error redaction, sensitive-data filtering
and durable authorization remain outstanding.

Rotate any exposed Gemini credential before further use.

The Starlette TestClient dependency warning remains unresolved.
A full security audit is required before deployment.

## M6 implemented persistence security controls

- Owner-scoped workflow and audit repository access.
- Immutable workflow revisions and operation identities.
- Expiring and revocable scoped consent.
- Approval bound to actor, action hash and operation key.
- Atomic approval consumption and operation claims.
- Dispatch-time authorization and dependency revalidation.
- Strict assisted adapter response validation.
- No blind retry of uncertain adapter outcomes.
- Explicit acknowledgement and local review evidence.
- Transactional audit logging for successful mutations.
- Separate denial logging after business rollback.
- Explicit audit read-field allowlists and bounded pagination.
- Database-enforced audit event identity and reference checks.
- Append-only audit triggers and logical replacement protection.
- Recursive SQLite triggers enabled on managed connections.
- Migration rollback and upgrade compatibility tested.

## M6.8 security verification - 25 December 2026

Backend regression: 1251/1251 passed.

Audit replacement protection: 22/22 tests passed.
The original replacement vulnerability was reproduced
in an isolated test database. Independent protection
layers were verified.

## Remaining security boundaries

- API authentication and authenticated actor binding.
- Restart recovery and interrupted dispatch reconciliation.
- Request size limits, rate limiting and error redaction.
- Durable consent integration for external AI inference.
- Audit retention and migration checksum policy.
- Historical audit authenticity and privileged tampering.
- Sensitive-data encryption and deletion policy.
- Revocation-specific replacement regression coverage.
- Full pre-deployment security assessment.

Earlier planning security limitations remain applicable
unless explicitly superseded by these persistence controls.

## M7 boundaries

Synthetic routes and citizen observations cannot certify a booking, issuance, charge, cancellation or refund. An uncertain dispatch requires reconciliation, even if the citizen requests a replacement. Compensation proposals identify a new operation and its original operation key. Original consent and approval do not authorize compensation. The local API only proposes compensation. Actual cancellation requires separate citizen action through the authorized provider channel. Refund and rollback remain unavailable.

Superseded revisions retain their audit trail, grant records, attempts and evidence. Fresh claims are limited to the current revision. Replacement refuses prior effects that could be repeated and leaves unverifiable partial workflows for human review. Provider-side idempotency and multi-user authentication remain unverified.
