# 07. Response Policy 16-Mode Specification (`I8`)

Integrates `response_policy.py` and `response_templates_v2.py` directly into `stages/synthesize.py` (fixing the bypass in `stream_chat()`):

- **12 Core Research Modes (Supported / Conditionally Supported):**
  1. Direct Factual Answer
  2. Single-Concept Explanation
  3. Multi-Hop Reasoning (requires `verified_hops > 0` or explicitly labeled `retrieved-passage chain, 0 V5 graph edges`)
  4. Comparative Analysis
  5. Cross-Document Synthesis
  6. Relationship Explanation (non-prerequisite functional tie)
  7. Prerequisite / Sequential Explanation (gated on verified edge direction; declines when unverified)
  8. Method / Algorithm Walkthrough
  9. Tradeoff & Limitation Analysis
  10. Evidence-Scoped Survey
  11. Formula / Complexity Breakdown
  12. Contrastive Disambiguation

- **4 Operational Templates (`OP-1..OP-4`):**
  - `OP-1`: Honest Insufficient-Evidence Abstention
  - `OP-2`: Ambiguous Query Clarification Request
  - `OP-3`: Scoped Conflict Report (presents conflicting retrieved passages side-by-side)
  - `OP-4`: Retrieval / Service Degradation Fail-Closed Response (`RETRIEVAL_ERROR` -> never answers parametrically)
