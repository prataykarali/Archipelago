# 17. Owner Decision Gates Matrix (Blocked Pending Explicit Authorization)

| Decision Gate | Current State | Autonomous Action Permitted? | What Awaits Owner Approval |
|---|---|---|---|
| **Decision A — Corpus Alignment** | 43 declared-only vs 80 ingested | **NO** | Choose Path A (rights-cleared subset ingestion) vs Path B (freeze at 80 & retire V1 claims) |
| **Decision B — Domain Taxonomy** | 20 raw vs 12 canonical; `Distributed Systems` (1,607p) | **NO** | Approve 14 aliases & `Distributed Systems` placement |
| **Decision C — Bibliographic Recovery** | 17,900 missing `document_id` (10,044 exact SHA matched) | **NO** | Approve deterministic backfill onto derived V5.1 release |
| **Decision D — Rights & Serving Policy** | `v5_serving_eligible_passages = 0` | **NO** | Separate campaign holds vs rights blocks before any serving promotion |
| **Decision E — Graph Edge Promotion** | `v5_accepted_semantic_edges = 0` | **NO** | Track A / Track B human annotation completion before accepting any edge |
