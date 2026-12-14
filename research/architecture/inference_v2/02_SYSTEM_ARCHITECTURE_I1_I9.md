# 02. System Architecture I1-I9 (Phase B Specification)

- **Branch Baseline:** `sigir/inference-v2-programme` off verified audit HEAD `b5b3420def53907693c62e12a47ea5343e0cb126`
- **Live Parity Baseline (Unmodified):** `cc4010c05683c01d7ba21d18031368eda54809d5` (`https://archipelago-sigir.vercel.app/`)
- **Authoritative Corpus Release:** `460654496f423d88`

## End-to-End Stage Contracts (`I1-I9`)

```
User Query ─▶ [I1 Interpret & Plan] ─▶ [I2 Candidate Retrieve (BM25/Lex/RRF)]
                                                │ (errors -> RETRIEVAL_ERROR, never empty)
                                                ▼
[I6 8-Gate Passage Qualification] ◀──── [I3 Provenance & Title Normalization]
        │
        ▼
[I7 Scoped Conflict & Sufficiency State Machine] ─▶ SUFFICIENT|PARTIAL|INSUFFICIENT|AMBIGUOUS|CONFLICTED|UNVERIFIABLE
        │
        ▼
[I8 Policy-Gated Synthesis (12 Research + OP-1..OP-4)] ─▶ [I9 8-Layer Post-Gen Verifier & Monotonic Downgrade]
        │
        ▼
   EvidenceEnvelope (7-part canonical JSON) + SSE [STAGE_EVENT:{...}] + Scrubbed JSONL Audit Trace
```

## Non-Negotiable Constraints
1. **No V5 Promotion:** `v5_serving_eligible_passages` remains `0`; `v5_accepted_semantic_edges` remains `0`.
2. **Thread Safety:** All stage mutations live inside an immutable-input / per-request `PipelineContext`; shared `self.graph._query` mutation is forbidden.
3. **Real-Time Streaming:** Stage transitions emit `[STAGE_EVENT:{...}]` inside Flask's generator loop rather than after synchronous completion.
