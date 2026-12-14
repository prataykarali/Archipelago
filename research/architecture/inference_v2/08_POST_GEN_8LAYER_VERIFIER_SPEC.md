# 08. Post-Generation 8-Layer Verifier Specification (`I9`)

Implemented in `host_inference/engine/stages/verify_audit.py`:
1. **Layer 1 — Citation Key Existence:** Every inline citation `[p:...]` / `[src:...]` matches a retrieved & Gate-I6-qualified passage ID in the current `PipelineContext`.
2. **Layer 2 — Page & Offset Bounds:** Cited page numbers and character spans match verified provenance records; mismatches are stripped and logged.
3. **Layer 3 — Lexical Entailment Proxy (`lexical_entailment_proxy_v1`):** Scores claim-sentence token/entity overlap against cited passage text. Explicitly named `lexical_entailment_proxy_v1` — not NLI/human entailment.
4. **Layer 4 — Parametric Leakage Check:** Flags declarative technical assertions unsupported by any retrieved passage above threshold.
5. **Layer 5 — Graph Edge Honesty Guard:** Blocks claims asserting verified prerequisite/semantic graph topology while `v5_accepted_semantic_edges == 0` (`verified_hops == 0`).
6. **Layer 6 — Monotonic Status Downgrade:** Answer sufficiency may only stay equal or downgrade (`SUFFICIENT -> PARTIAL -> UNVERIFIABLE -> INSUFFICIENT`); post-gen verification can never upgrade an abstention.
7. **Layer 7 — Scrubber & Citation Normalization:** Invokes `response_scrubber.py` and `math_guard.py` cleanly.
8. **Layer 8 — Canonical `EvidenceEnvelope` Emission:** Emits 7-part structured JSON (`query_plan`, `retrieval_outcome`, `qualified_evidence`, `sufficiency_assessment`, `policy_decision`, `verification_report`, `audit_metadata`).
