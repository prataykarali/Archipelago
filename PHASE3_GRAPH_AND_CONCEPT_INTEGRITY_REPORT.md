# PHASE 3 GRAPH & CONCEPT INTEGRITY REPORT

**Release:** V5 `460654496f423d88` (`Prataykarali/graphier` pinned `3aa89d8875c9ad673ee86c39b76fb15b57399efe`)  
**Sources inspected:** Pinned `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json`, pinned `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json`, Drive-recovered `fix05cd_pilot_evidence_1696cf57216a38ff.json` (`1uQdZTNf...`), pinned `safe_passage_row_index.jsonl`, downloaded `cumulative_passages.jsonl` (`11f7p0Lg...`), and existing [CONCEPT_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CONCEPT_RECONCILIATION_REPORT.md) / [GRAPH_RELATIONSHIP_QUALITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/GRAPH_RELATIONSHIP_QUALITY_REPORT.md) / [OKF_KUZU_COMPATIBILITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/OKF_KUZU_COMPATIBILITY_REPORT.md).

## 1. Kùzu Graph vs. JSONL Concept Reconciliation

| Store | Artifact Ref / SHA | Concept / Node Rows | Distinct Lowercased Names | Passage Linkage | Verification / Serving Status |
|---|---|---:|---:|---|---|
| Kùzu `CandidateConcept` | `private_structural_candidate_graph_05b00dabb29621f2.kuzu` (`05b00dab…`, 272,179,200 B LFS pointer in pinned `graphier`) | 22,987 | 22,767 | 22,987/22,987 via 36,560 `MENTIONED_IN` -> 11,540 `EvidencePassage` (60 sources) | 100% `QUARANTINED`, `production_authorized=False` (`16` domains; 4 domains missing) |
| JSONL `cumulative_concepts.jsonl` | `graphier` LFS pointer (`56,826,336` B; Kùzu & JSONL large binaries NOT downloaded locally under disk guard) | 51,842 | 50,960 | 12,874 linked (`LC` 6,261 + `v5b_` 1,709 + `v5c_` 4,904); 38,968 unlinked `r5_*` | 0/51,842 `canonicalization_verified=True`; 352 cross-domain name collisions |

Per the pinned V5 diagnostics recorded in [CONCEPT_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CONCEPT_RECONCILIATION_REPORT.md): `18,928` shared lowercased concepts, `3,839` Kùzu-only, `32,032` JSONL-only (`54,799` union). Direct Kùzu/JSONL binary parsing was **NOT_COMPUTED** locally in Phase 3 to preserve disk space; the LFS OIDs in pinned `graphier` verify the exact immutable artifacts referenced by `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json`.

## 2. Candidate Pairs, Structural Slots & FIX07 Quarantine Verification

Direct verification on pinned `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` (`2026-12-14T05:54Z`):
- **Kùzu structural baseline (`SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json`):** `78,828` `CandidatePair` nodes × `12` directional typed slots (`6` types × `2` directions) = **`945,936` structural `CANDIDATE_SLOT` rows**, `85,125` `PAIR_CONTEXT` links, **`0` accepted semantic edges**.
- **FIX07 recovered pilot ledger (`1,728` slots across `144` pairs × `12` slots):**
  - Relation types: `REQUIRES`, `ENABLES`, `USES`, `PART_OF`, `CONTRASTS_WITH`, `RELATED_TO` (`288` each).
  - Queue lanes: `STANDARD_PILOT_PENDING_QUALIFICATION = 864`, `DEFER_DIAGNOSTIC_FLAG = 576`, `DEFER_DRAFT_IDENTITY = 288`.
  - Uncalibrated model outputs present: `nli_max_entailment >= 0.8` = `425 / 1,728`; `cpl_requires_probability >= 0.5` = `59 / 288`.
  - Accepted slots: **`0 / 1,728`**.
- **Evidence-Reference Integrity (KEY PHASE 3 FINDING):**
  - Total `evidence_ids` entries across `1,728` slots: `2,832`.
  - Direct string lookup in `cumulative_passages.jsonl` or `safe_passage_row_index.jsonl`: **`0 / 1,728`** because FIX07 stores synthetic witness IDs (`E00013`–`E#####`).
  - **Indirection resolved via Drive-recovered `fix05cd_pilot_evidence_1696cf57216a38ff.json`:** Its `231`-entry `evidence_catalogue` maps **`1,728 / 1,728` (100%)** of FIX07 `best_evidence_id` values to concrete `passage_id`s, and **all `1,728 / 1,728`** resolve directly inside both `cumulative_passages.jsonl` (23,352) and `safe_passage_row_index.jsonl` (13,504).
  - *Caveat:* Resolving a passage ID does **NOT** prove semantic entailment or directional validity.

## 3. Why `0` Candidates Passed Semantic Acceptance & OKF `0/130` Mismatch

- Zero edges passed because FIX07 enforces human-gold qualification (`human_gold_qualified = false`), calibrated NLI/CPL probabilities (`false`), and `semantic_acceptance = HOLD`. No model threshold was lowered.
- OKF `v1` (`okf_graph.json`, `610n / 1,988e`, `64` doc_refs) and `v2_d14` (`okf_graph_v2_d14.json`, `631n / 1,943e`, `130` doc_refs): **0/64** and **0/130** OKF `doc_refs` match V5's `80` ingested sources (`26` match V5's `105` declared-only PDFs that remain uningested; `66` v2_d14 refs are free-text citations; others are `doc_*` commercial textbook stubs). Both OKF fixtures remain strictly isolated.

## 4. Staged Adjudication Readiness (No Mutation Executed)

1. Isolate `864` `STANDARD_PILOT_PENDING_QUALIFICATION` slots first, hydrating concrete passage text via `fix05cd_pilot_evidence_1696cf57216a38ff.json`.
2. Keep `576` `DEFER_DIAGNOSTIC_FLAG` and `288` `DEFER_DRAFT_IDENTITY` slots quarantined.
3. Require double independent human annotation + third-reviewer adjudication before promoting any edge.
