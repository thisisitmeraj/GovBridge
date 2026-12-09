# Integration feasibility

Public documentation review, 8 December 2026. These modes are proposed per operation. No adapters, credentials, successful API calls or project test entitlements are established. Portal functions do not confer automation rights.

**ASSISTED** means the citizen acts on an official portal. **MOCK** means explicitly simulated synthetic behavior, confined to gaps and tests. **SANDBOX** requires verified official test access. **LIVE** requires authorized production access. Disable unknown operations. Record reported outcomes separately from provider verification.

| Candidate and official evidence | Assisted path | Machine access and next verification |
| --- | --- | --- |
| Karnataka KSRTC [AWATAR terms](https://m.ksrtc.in/reservation-terms) | Search services and seats, review fares, book, check ticket and cancel according to channel. | Confirm jurisdiction. Ask the [AWATAR Cell](https://ksrtc.in/help-and-support) about partner rights and testing. Public API and sandbox unverified. |
| TNSTC/SETC [shared reservation portal](https://www.tnstc.in/OTRSOnline/) and [terms](https://www.tnstc.in/innerHtmls/terms.html) | Search routes and dates, inspect fares and seats, reserve, retrieve tickets and request eligible cancellations or refunds. | Public developer contract and sandbox unverified for either corporation. Seek written operation coverage from the reservation authority. |
| IRCTC [enquiry policy](https://contents.irctc.co.in/en/TIES_Policy.pdf) and [ticketing policy example](https://contents.irctc.co.in/en/B2C_PSP_Policy_other_than_Startup_MSME.pdf) | Use [rail portal](https://www.irctc.co.in/) for schedules, classes, fares, availability, booking, PNR and eligible cancellation. | Separate enquiry and ticketing permissions. Verify applicable entity category, agreement, fees, redistribution limits and partner testing. No open test access confirmed. |
| DigiLocker [onboarding FAQ](https://www.digilocker.gov.in/assets/FAQ%20DL%20EL_onboarding.pdf) and [API Setu directory](https://directory.apisetu.gov.in/api-collection/digilocker) | Citizen reviews documents in [DigiLocker](https://www.digilocker.gov.in/). No automatic retrieval. | Strong first onboarding lead. Verify requester eligibility, registered redirect, OAuth scopes, consent and permitted file retrieval. Directory advertises sandbox access. Confirm usable credentials and synthetic fixtures. |
| Tamil Nadu e-pass [Nilgiris district](https://nilgiris.nic.in/) and [application portal](https://epass.tnega.org/) | Review applicable notice and complete required application on portal. | Confirm destination-specific rules and validity with district authority. Application/status API and sandbox unverified. Never extrapolate a statewide requirement. |

## M2 operation decisions • 9 December 2026

The [registry](../src/govbridge/capabilities.py) is the executable permission list. Every listed portal operation below is **ASSISTED**. Every direct API equivalent, including reads, is **UNAVAILABLE**. Unlisted operations default to **UNAVAILABLE**. No **LIVE**, **SANDBOX** or **MOCK** operations are enabled. Unknown facts such as seats or permit applicability remain null. A reachable page establishes only a handoff destination.

| Provider | Assisted operations | Public read checks and limitations |
|---|---|---|
| Karnataka KSRTC | Route, schedule, fare, availability, cancellation policy, booking, ticket status, eligible cancellation | [Portal](https://ksrtc.in/) returned 200 HTML. Terms required JavaScript. No confirmed refund tracker, open feed or test credentials. |
| TNSTC/SETC | Same transport operations plus refund status | OTRS returned 200 HTML. Guest lookup offers transaction and refund checks. No authorized inventory feed. |
| IRCTC | Same transport operations as KSRTC | Two local portal reads timed out at 8 and 10 seconds. Link retained with a warning. TIES v2.1 covers enquiries under approval, agreement and deposit conditions. Ticketing requires separate permission. No usable sandbox verified. |
| DigiLocker | Citizen reviews documents | Portal and [requester specification](https://cf-media.api-setu.in/specfiles/apisetu_digilocker_authpartner_1.0.0.yaml) returned 200. OAuth, revocation, issued lists, pull and file retrieval are documented. [Requester onboarding](https://api.apisetu.gov.in/) requires review, keys and testing. Sandbox listing grants no entitlement. No protected call, metadata POST or document transfer attempted. |
| Tamil Nadu e-pass | Check Nilgiris notices and follow official application portal | District and application pages returned 200 HTML. Automated eligibility, application and status remain unavailable. No current exemption inferred. |

Public checks used official documentation and bounded HTTPS reads without credentials or form submissions. Local DNS restrictions required authorized network retries. No public evidence established project scopes, usable provider test credentials, rate allowances or redistribution rights. Keep these unknown until documented. No passenger search, consent grant or transaction occurred. Only transport search and district guidance are surfaced in the first journey.

## Tamil Nadu reservation details

The shared passenger reservation system supports both operators. Retain corporation, service, sales channel and policy version on each leg. Coverage for a particular route or departure needs fresh evidence. [Guest history](https://www.tnstc.in/OTRSOnline/preGuestViewBookingHistory.do) requests booking details. Registered online cancellation uses the original account. Terms describe partial cancellation, a cutoff relative to departure at the service origin and separate refund handling. Recheck current ticket conditions before quoting. A cancellation acknowledgement does not prove refund settlement.

The portal lists commercial@tnstc.org for enquiries. Seek the appropriate technical authority, written redistribution and transaction rights, authentication method, test inventory, rate limits, support and reconciliation procedures for both operators. No outreach performed. Never repurpose browser endpoints, credentials or session cookies.

## Promotion gate

For every operation record official source and review date, owner permission, environment, allowed uses, scopes, limits, retention, freshness and failure semantics. Verify a minimal permitted test, denied access and redacted diagnostics before enabling the corresponding mode. Revalidate on expiry or policy change. Require separate production authorization and consequential-action approval. If evidence is missing, document the blocker and keep the official handoff or disable the operation. Never substitute another provider silently.
