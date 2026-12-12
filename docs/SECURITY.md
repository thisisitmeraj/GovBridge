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
