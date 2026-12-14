# Evaluation Report — Protected 50Q Qualification Gate

**Gate Receipt:** `docs/stabilization/runs/qualify_50q_20261214T003904Z.json`  
**Command:** `python3 -m tests.evaluation.qualify_50q`  
**Gate Verdict:** **`NOT_QUALIFIED`**

## 1. Frozen Instrument Integrity & Leakage Controls
- `research/d5_sigir_evaluation/queries_heldout_50.json` SHA-256: `9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a` (intact)
- `research/d5_sigir_evaluation/passage_qrels.json` SHA-256: `b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2` (intact)
- `research/d5_sigir_evaluation/qrels.tsv` SHA-256: `ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1` (intact)
- **Normalized Overlap Check:** `0` exact normalized overlaps with `Day-6 36Q`, `0` with `D10 36Q`, `0` with `Diagnostic 24Q`.
- **Public API Guard (`/api/research/eval-suites`):** Exposes aggregate gate metadata ONLY (`questions_exposed: false`, verified by `test_stabilization_contracts.py`).

## 2. Gate Breakdown
- `total_questions`: `50` (`38` nominally supported, `12` unsupported)
- `v5_answerable`: `0/38`
- `v5_serving_eligible_passages`: `0` -> **BLOCKED (`ZERO_V5_SERVING_ELIGIBLE_PASSAGES`)**
- `human_gold_answers`: `0/50` -> **BLOCKED (`MISSING_HUMAN_GOLD_ANSWERS`)**
- `human_gold_citations`: `0/50` -> **BLOCKED (`MISSING_HUMAN_GOLD_CITATIONS`)**
- `qrels provenance`: `445` positive labels generated algorithmically -> **BLOCKED (`ALGORITHMIC_QRELS_ONLY`)**
- `v5_accepted_semantic_edges`: `0` -> **BLOCKED (`ARM_D_UNAVAILABLE_ZERO_ACCEPTED_GRAPH_EDGES`)**
- **Experimental Arms State:** `A=IMPLEMENTED_DIAGNOSTIC_ONLY`, `B=BLOCKED_FROM_SERVING`, `C=IMPLEMENTED_FIXTURE_ONLY`, `D=UNAVAILABLE`.
