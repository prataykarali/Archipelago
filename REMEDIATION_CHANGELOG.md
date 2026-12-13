# Archipelago — Remediation Changelog & Deliverable Tracker

**Branch:** `sigir/vercel-layout-v1`  
**Baseline HEAD:** `fe059e0c24b6b6f3de54130d77cca1e0522bbd57`  
**Current Execution Batch:** Batch 1 (Baseline + Phase A completion + Batch 1 Diagnostics + Security/EGM Reviews + Safe Branch Cleanup)

---

## Deliverable Status Matrix (Section 10)

| # | Deliverable | Status | Owner Phase | Notes |
|---:|---|---|---|---|
| 1 | `REMEDIATION_BASELINE.md` | **COMPLETED (Batch 1)** | §0 | Verified pre-remediation baseline & checksums |
| 2 | `SOURCE_MASTER_REGISTRY.csv` | **IN PROGRESS (Batch 1)** | Phase B1 | Reconciling 105 declared / 80 ingested / 18 unmanifested / 43 declared-only |
| 3 | `SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md` | **IN PROGRESS (Batch 1)** | Phase B2 | Full 80-source licence, attribution, and policy matrix |
| 4 | `CORPUS_RECONCILIATION_REPORT.md` | **IN PROGRESS (Batch 1)** | Phase B1/B3 | Source & 17,900 missing `document_id` passage reconciliation |
| 5 | `DOMAIN_NORMALIZATION_SPEC.md` | **IN PROGRESS (Batch 1)** | Phase B4 | Explicit 20-to-12 mapping proposal + `Distributed Systems` audit |
| 6 | `CONCEPT_RECONCILIATION_REPORT.md` | **IN PROGRESS (Batch 1)** | Phase C1 | Kùzu (22,987) vs JSONL (51,842) population lineage audit |
| 7 | `GRAPH_RELATIONSHIP_QUALITY_REPORT.md` | **IN PROGRESS (Batch 1)** | Phase C3/C4 | Diagnosis of 78,828 pairs, 1,728 slots, and 0 accepted edges |
| 8 | `OKF_KUZU_COMPATIBILITY_REPORT.md` | **IN PROGRESS (Batch 1)** | Phase C5 | OKF v1/v2 vs V5 Kùzu migration/rejection analysis |
| 9 | `GRAPH_VALIDATION_PROTOCOL.md` | **PENDING — awaiting Batch 1 review** | Phase C4 | Deferred to Batch 2 (post-diagnostic review) |
| 10 | `RETRIEVAL_BENCHMARK_REPORT.md` | **PENDING — awaiting Batch 1 review** | Phase D | Deferred to Phase D |
| 11 | `RESPONSE_MODE_IMPLEMENTATION_REPORT.md` | **PENDING — awaiting Batch 1 review** | Phase E | Deferred to Phase E |
| 12 | `EVALUATION_PROTOCOL.md` | **PENDING — awaiting Batch 1 review** | Phase F | Deferred to Phase F |
| 13 | `ANNOTATION_AND_ADJUDICATION_REPORT.md` | **PENDING — awaiting Batch 1 review** | Phase C4/F | Deferred to human annotation workflow phase |
| 14 | `VERCEL_DEPLOYMENT_VERIFICATION.md` | **IN PROGRESS (Batch 1)** | Phase G3 | Vercel CLI/team auth & Supabase read-only audit |
| 15 | `END_TO_END_ACCEPTANCE_REPORT.md` | **PENDING — awaiting Batch 1 review** | Phase H | Deferred to Phase H |
| 16 | `REMEDIATION_CHANGELOG.md` | **ACTIVE (Batch 1)** | §10 | Updated per commit and batch |

---

## Commit Log

- `fe059e0` — Baseline entry commit (`docs(release): G-A/G-B/G-D receipt — CI, checksums, day6 exclusions, vercel UNKNOWN`)
- *(Batch 1 commits will be appended here as each step completes)*
