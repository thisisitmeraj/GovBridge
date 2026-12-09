# Research record

M0 established a design and public evidence baseline. No experiment, production entitlement or real transaction is implied. See [integration findings and primary sources](INTEGRATIONS.md).

| Assignment | Question and next evidence |
| --- | --- |
| A · Feasibility | Track all five candidates per operation. Verify both Tamil Nadu operators within one integration. Prioritize an authorized read and DigiLocker requester eligibility. Record blocked operations and assisted alternatives. |
| B · Architecture | Profile the local modular monolith on the target hardware. Compare custom orchestration and LangGraph. Compare hosted inference with a small local model on privacy, quality, RAM, latency and cost before choosing. Keep local deployment until a deployment need is measured. |
| C · Interoperability and recovery | Exercise common contracts across five candidates and the transport extension across three. Test interstate transfers, stale fares, rail waitlists, document dependencies, ambiguous outcomes, compensation and alternate journeys. |
| D · Security and AIML | Threat-model malicious provider text, cross-service disclosures and replay. Evaluate explanations, actual agent activity and recovery using the four [experimental conditions](EVALUATION.md). |

## Design evidence and research question

[GTFS Schedule](https://gtfs.org/documentation/schedule/reference/) provides useful distinctions among stops, trips, service dates and transfers. Provider participation is unverified. Preserve ticket states and policy details separately. [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110#section-9.2.2) constrain automatic retries. A local key alone cannot guarantee remote deduplication. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) offers checkpoints worth testing against explicit SQLite state.

Can structured planning improve completion and recovery over fragmented navigation and deterministic orchestration while retaining approval integrity? Does parallel delegation improve elapsed time enough to justify extra calls? [ReAct](https://arxiv.org/abs/2210.03629) motivates tool-assisted planning and [τ-bench](https://arxiv.org/abs/2406.12045) motivates checking final state under policy constraints. The proposed contribution is a controlled cross-service comparison with uncertain transport outcomes and consent boundaries. Novelty and real-world benefit remain open questions.
