# PHASE 4 TRACK A GRAPH QUALIFICATION PROTOCOL & REPORT (Part 4)

**Companion Deliverables:**  
- [PHASE4_GRAPH_EVIDENCE_BRIDGE.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_GRAPH_EVIDENCE_BRIDGE.csv) (`1,728` all FIX07 slots)  
- [PHASE4_GRAPH_ANNOTATION_TEMPLATE.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_GRAPH_ANNOTATION_TEMPLATE.csv) / [HUMAN_TESTING_GRAPH_SET.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_GRAPH_SET.csv) (`864` blinded pilot slots; **all reviewer fields blank**)  
- [HUMAN_TESTING_SOURCE_EVIDENCE.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_SOURCE_EVIDENCE.csv) (`231` witness passages)  
- [PHASE4_GRAPH_ANNOTATION_GUIDE.md](file:///home/pratay-karali/Desktop/archipelago/PHASE4_GRAPH_ANNOTATION_GUIDE.md)

## 1. Independent Evidence-Bridge Verification (`2,832 / 2,832` Resolved)

Reconciled against pinned `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` (`1,728` slots, immutable) + recovered `fix05cd_pilot_evidence_1696cf57216a38ff.json` (`231` witness passages across `144` pairs):
- **All `1,728 / 1,728` `best_evidence_id` entries** AND **all `2,832 / 2,832` total `evidence_ids`** (`1,728` primary + `1,104` secondary) map cleanly to concrete `passage_id`s verified in **both** `cumulative_passages.jsonl` (`23,352`) and `safe_passage_row_index.jsonl` (`13,504`).
- **Provenance warning disclosed openly:** Of the `231` witness passages, `100` originate from sources with unresolved `document_sha256` identity (`39` `ASPNES`, `13` `AMAKOBE`, `3` `HIRVONEN` edition-drifted; `19` `PETERSON-DAVIE`, `26` unmanifested LIPIcs). Every annotation row exposes `source_identity_status` and `rights_state`, and **a resolved passage ID does NOT imply entailment or serving eligibility**.

## 2. Pilot Scope, Clustering, Blinding & Split Design

- **Active Pilot Scope:** **Only** the `864` `STANDARD_PILOT_PENDING_QUALIFICATION` slots (`72` concept pairs × `12` slots). The other `864` (`576` `DEFER_DIAGNOSTIC_FLAG` + `288` `DEFER_DRAFT_IDENTITY`) remain strictly quarantined.
- **Clustering Warning (`72` pairs):** `864` slots are **not** 864 independent draws—they cluster into `72` pairs and `<=231` passages. Statistical inference (bootstrap 95% CIs, hypothesis tests, splits) **must cluster on concept pair / passage component**, never slot.
- **Strict Blinding (`HUMAN_TESTING_BLINDING_MANIFEST.json`):** Zero NLI/CPL scores, witness ranks, or lane tags appear in `HUMAN_TESTING_GRAPH_SET.csv`. Slots are shuffled deterministically (`seed=20270401`) across `12` batches (`BATCH-01`..`BATCH-12`).
- **Connected-Component Disjoint Split:** Assigning connected components of `(pair_id <-> witness_passage_id)` yielded **`36` calibration pairs / `36` held-out pairs** with **`0` shared `pair_id` and `0` shared `passage_id`** across splits.
- **Small-N Calibration Policy (`Goldfish Critical Constraint`):** With ~72 pairs (~144 directed slots per relation type and ~7–14 positives/split at 10–20% prevalence), fitting per-relation Platt/isotonic calibration will overfit. **Primary SIGIR recommendation:** promote **only human-gold-adjudicated edges** (`human_gold_only` release) rather than extrapolating uncalibrated thresholds onto the `945,936` Kùzu slots (which also omit `algorithms`, `data_structures`, `AI`, `ML`).

## 3. Reliability, Adjudication & Pre-Registered Acceptance Metrics

Executed via [phase4_eval_metrics.py](file:///home/pratay-karali/Desktop/archipelago/scripts/phase4_eval_metrics.py) `score-track-a` **only after** `REV-A-2026`, `REV-B-2026`, and blind `ADJ-2026` complete work:
- **Prevalence-Robust IAA Quartet (Pre-Adjudication, per relation & pooled):** Raw agreement, **Cohen's $\kappa$**, **Krippendorff's $\alpha$**, **Gwet's AC1** (guards against $\kappa$ collapse under 80–90% negative skew), positive-class F1, directional confusion matrix, and pair-clustered bootstrap 95% CIs.
- **Pre-Registered Promotion Gate:** Relation type eligible only if `Gwet_AC1 >= 0.70`, `positive_F1 >= 0.65`, two-step rubric passes (`STEP1_PASSAGE_ONLY_ENTAILMENT == YES`), and adjudicated label is `ENTAILED_STATED_DIRECTION` (or symmetric pair-consistent for `CONTRASTS_WITH`/`RELATED_TO`).

**Stop Gate 4:** `0` semantic edges promoted in Phase 4; original FIX07 ledger untouched.
