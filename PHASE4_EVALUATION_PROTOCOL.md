# PHASE 4 EVALUATION PROTOCOL & READINESS (Part 5)

**Manifest:** [PHASE4_EVALUATION_SPLIT_MANIFEST.json](file:///home/pratay-karali/Desktop/archipelago/PHASE4_EVALUATION_SPLIT_MANIFEST.json)  
**Blinded Query Pack:** [PHASE4_QUERY_ANNOTATION_TEMPLATE.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_QUERY_ANNOTATION_TEMPLATE.csv) / [HUMAN_TESTING_QUERY_SET.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_QUERY_SET.csv) (`92` items; **0 Protected 50Q items**).

## 1. Immutable Instruments & Audited Leakage Firewall

All `9` frozen SHA-256 digests (`day6_golden_36q`, `d10_original_36q`, `diag24`, `protected_50q`, `passage_qrels.json`, `qrels.tsv`, `okf_graph.json`, `okf_graph_v2_d14.json`, `okf_graph_metadata_v4_3.json`) verified exact match. Audited cross-suite leakage (IDs only — zero 50Q text exposed):
- `DAY6-22 <-> Q39` & `DAY6-24 <-> Q49` (excluded from clean `34`-query Day-6 denominator `21/34 = 61.76%` mode agreement).
- `DIAG24-08 <-> Q41` & `DIAG24-14 <-> Q01` (**newly identified overlap**, excluded from `HUMAN_TESTING_QUERY_SET.csv`, reducing `DIAG24` to `22` clean items).
- `22-welcome-suggestions.js:14 <-> Q45` (**production UI fallback verbatim leak**, remediated in Batch 3).
- `DAY6-01, 05, 07, 08, 11, 12, 15, 16, 28` share candidate concepts with Protected 50Q supported cohort (`qualify_50q.py` upgraded to scan entity/token overlap + UI files).
- `passage_qrels.json` (`445` rows) are algorithmic (`ALGORITHMIC_RULE_BASED_CANDIDATE`, `0` human judgments) and prohibited from use as human gold.

## 2. Four Decoupled Evaluation Stages (Snapshot-Locked)

Every Track B evaluation is locked to `(corpus_sha256, graph_manifest_sha256)` — because Modes 8, 9, 10, 11 depend on snapshot coverage, not query phrasing alone:
1. **Stage 1 — Blind Corpus-State Oracle Labeling:** `REV-A-2026`, `REV-B-2026`, `ADJ-2026` establish true evidence state, `gold_passage_ids`, and atomic sub-claims.
2. **Stage 2 — Retrieval & Graph-Path Recall:** Recall@k, MRR, nDCG@k, evidence coverage against human gold passages (never algorithmic qrels).
3. **Stage 3 — Mode-Selection Accuracy (Decoupled):** Evaluate *(a)* **Oracle-Evidence Mode Accuracy** (gold passages injected -> pure policy check across the 12 modes) separately from *(b)* **End-to-End Mode Accuracy** with cost-sensitive penalties for hallucinated answering when abstention is required. Mode selection != answer correctness!
4. **Stage 4 — Atomic Claim Entailment & Answer Correctness:** Precision of cited passages entailing each atomic sub-claim, unsupported-claim rate, partial sub-claim recall, conflict-vs-context-difference precision, and Wilson 95% CIs (`scripts/phase4_eval_metrics.py score-track-b`).

## 3. Inferential Power Requirement (SIGIR Gate)

Existing diagnostic cohorts (`Day-6` `n=3`/mode; `Protected 50Q` `n=12` abstention-eligible) are statistically underpowered (`+/-28 pp` Wilson half-widths). Any inferential comparison of Arms A/B/C/D requires implementing Arm C and freezing a **new V5-grounded cohort of $\ge 160$ independent queries** ($\ge 40$ per regime: Fully Supported, Partially Supported, Conflicting, Unsupported/Abstention, capped at $\le 1$ per concept pair and $\le 2$ per source). **Stop Gate 5:** Full research effectiveness claims remain blocked until human gold is completed and frozen.
