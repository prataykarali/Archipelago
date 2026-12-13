# Graph Relationship Quality Report (V5 Release `460654496f423d88`)

**Recorded:** 2026-12-13  
**Primary Evidence Sources:**
- `docs/releases/v5/v5_graph_diagnostics.json`
- `REMEDIATION_BASELINE.md` (§4)
- `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md` (§1, §6.1)

**Current Verified State:** **0 accepted semantic edges** (`approved_slots = 0`). No edge in Kùzu or the FIX07 quarantine ledger is promoted, production-eligible, or human-gold-qualified. This report diagnoses the 0-accepted-edge state without promoting any edge.

---

## 1. Executive Summary

Although the V5 Kùzu graph contains `78,828` candidate concept pairs and `945,936` directional typed relation slots—and automated NLI and CPL scores exist for the `1,728` recovered FIX07 slots—**zero semantic edges are accepted** (`accepted = False` on `1,728 / 1,728` FIX07 slots; `semantic_verified = False` and `graph_promotion_approved = False` on `945,936 / 945,936` Kùzu `CANDIDATE_SLOT` relationships).

Consequently, graph traversal arms (`Arm B` / `Arm D`) have no qualified edges to traverse, producing **exact 36/36 parity** between graph-on and graph-off runs on the 36-case D10 diagnostic packet.

---

## 2. Exact Measured Diagnostics Across All Graph & Ledger Tables

### 2.1 Kùzu Graph (`private_structural_candidate_graph_05b00dabb29621f2.kuzu`)

Verified counts from `docs/releases/v5/v5_graph_diagnostics.json` and `REMEDIATION_BASELINE.md`:

| Graph Entity / Relationship | Measured Count | Status / Authorization Flags |
|---|---:|---|
| `EvidencePassage` nodes | **11,540** | Spans **60** distinct `source_id` values (subset of the 80 ingested sources / 23,352 passages) |
| `CandidateConcept` nodes | **22,987** | `status = 'QUARANTINED'` (`22,987 / 22,987`); `production_authorized = False` (`22,987 / 22,987`) |
| `MENTIONED_IN` relationships | **36,560** | Connects all `22,987` `CandidateConcept` nodes to `EvidencePassage` nodes |
| `CandidatePair` nodes | **78,828** | `status = 'QUARANTINED'` (`78,828 / 78,828`); `graph_expansion_allowed = False` (`78,828 / 78,828`) |
| `CANDIDATE_SLOT` relationships | **945,936** | `status = 'QUARANTINED'` (`945,936 / 945,936`); `semantic_verified = False` (`945,936 / 945,936`); `graph_promotion_approved = False` (`945,936 / 945,936`) |
| `PAIR_CONTEXT` relationships | **85,125** | `semantic_support_verified = False` (`85,125 / 85,125`); `production_authorized = False` (`85,125 / 85,125`) |

Distribution of `CANDIDATE_SLOT` by relation type (`78,828` pairs × `2` directions × `6` relation types = `945,936` slots):

| Relation Type | `CANDIDATE_SLOT` Count | `QUARANTINED` | `semantic_verified = True` | `graph_promotion_approved = True` |
|---|---:|---:|---:|---:|
| `REQUIRES` | 157,656 | 157,656 | 0 | 0 |
| `ENABLES` | 157,656 | 157,656 | 0 | 0 |
| `USES` | 157,656 | 157,656 | 0 | 0 |
| `PART_OF` | 157,656 | 157,656 | 0 | 0 |
| `CONTRASTS_WITH` | 157,656 | 157,656 | 0 | 0 |
| `RELATED_TO` | 157,656 | 157,656 | 0 | 0 |
| **Total** | **945,936** | **945,936** | **0** | **0** |

**Key structural observation:** Every `CandidatePair` in Kùzu is uniformly populated with all 12 directional typed slots (`6` relation types × `2` directions = `12 × 78,828 = 945,936`). The presence of `945,936` `CANDIDATE_SLOT` edges therefore measures **structural slot instantiation**, not semantic assertion.

---

### 2.2 FIX07 Semantic Quarantine Ledger (`fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json`)

Policy reference recorded in `v5_graph_diagnostics.json`:
- **Policy file:** `/content/drive/MyDrive/archipelago/v5_autonomous_ingestion/cumulative_validation_suite_v1/460654496f423d88/remediation_v1/fix07_acceptance_gates/fix07_00_conservative_policy_69fd3bcac46f5a97.json`
- **Policy SHA-256:** `69fd3bcac46f5a97781ed3239800c257b8bdd53c55b6cd0ab61950d5e5eb6d5f`
- **Ledger SHA-256 (verified local):** `67f5eadf654cb715e6e9f62a880871ef3af17d135b8fc6adf68d01209ee72e72`

Verified FIX07 ledger measurements (`1,728` total candidate slots):

| Dimension | Breakdown | Count |
|---|---|---:|
| **Total recovered slots** | All slots in ledger | **1,728** |
| **By relation type** | `REQUIRES`, `ENABLES`, `USES`, `PART_OF`, `CONTRASTS_WITH`, `RELATED_TO` | **288 each** (`6 × 288 = 1,728`) |
| **By quarantine lane** | `STANDARD_PILOT_PENDING_QUALIFICATION` | **864** |
| | `DEFER_DIAGNOSTIC_FLAG` | **576** |
| | `DEFER_DRAFT_IDENTITY` | **288** |
| **Semantic status** | `UNQUALIFIED_CANDIDATE` | **1,728 / 1,728** |
| **Acceptance flag** | `accepted = False` | **1,728 / 1,728** |
| **Production eligibility** | `production_eligible = False` | **1,728 / 1,728** |

Automated model score distributions recorded on FIX07 slots:
- **NLI entailment (`fix07_nli_stats`):**
  - Evaluated slots: `1,728`
  - Range: `min = 6.584583752555773e-05`, `max = 0.9972847700119019`
  - High-score count (`max_entailment >= 0.8`): **`425 / 1,728`** (`24.59%`)
- **CPL prerequisite score (`fix07_cpl_stats`, `REQUIRES` slots):**
  - Evaluated slots: `288`
  - Range: `min = 0.008950711227953434`, `max = 0.9427707195281982`
  - Thresholded count (`requires >= 0.5`): **`59 / 288`** (`20.49%`)

**Diagnostic proof:** Automated NLI (`425` slots $\ge 0.8$) and CPL (`59` slots $\ge 0.5$) scores exist in the ledger, so the `0` accepted edge count is **not** caused by missing inference scores or empty score columns. Rather, promotion was intentionally blocked by the conservative FIX07 gate policy because human gold qualification, calibrated probabilities, and full slot-to-evidence mapping had not been completed.

---

### 2.3 `recovery_05` Summary (`STAGE: RECOVERY-05_FIX06_FIX07`, Release `460654496f423d88`)

Every release-level governance flag in `recovery_05_summary` enforces the `0`-edge hold:

| `recovery_05` Field | Verified Value | Effect on Graph State |
|---|---|---|
| `D15` | `"LOCKED"` | Blocks final cohort promotion |
| `records` / `historical_slot_ids_recovered` | `1,728` | Matches FIX07 ledger slot count |
| `new_semantic_inference` | `0` | No fresh semantic inference run during recovery |
| `human_gold_qualified` | `false` | Blocks `Arm D` navigation and graph promotion |
| `full_slot_evidence_mapping_verified` | `false` | Slot-to-`EvidencePassage` support unverified |
| `calibrated_semantic_probabilities_available` | `false` | Raw NLI/CPL scores are uncalibrated |
| `fresh_softmax_reconstruction_executed` | `false` | Softmax calibration not executed |
| `final_cohort_accessed` | `false` | Final evaluation cohort untouched |
| `graph_promotion_authorized` | `false` | Blocks flipping `graph_promotion_approved` in Kùzu |
| `hf_production_promotion` | `false` | Blocks HF production graph promotion |
| `production_approved` | `false` | Blocks production serving |
| `semantic_acceptance` | `"HOLD"` | Holds all `1,728` slots at `UNQUALIFIED_CANDIDATE` |

---

## 3. Operational Consequence: 36/36 Graph-On vs. Graph-Off Parity

Because:
1. `0 / 945,936` Kùzu `CANDIDATE_SLOT` edges have `graph_promotion_approved = True` or `semantic_verified = True`,
2. `0 / 78,828` Kùzu `CandidatePair` nodes have `graph_expansion_allowed = True`,
3. `0 / 85,125` `PAIR_CONTEXT` links have `semantic_support_verified = True`, and
4. `0 / 1,728` FIX07 ledger slots have `accepted = True` (`human_gold_qualified = false`, `semantic_acceptance = 'HOLD'`),

any runtime or evaluation arm gated on qualified edges (`graph_assisted` retrieval, `Arm D` evidence-qualified post-abstention navigation, or `Arm B` when unvalidated offers are off) operates on an **empty qualified edge set**.

On the 36-case D10 diagnostic packet across the five retrieval arms (`180` runs total), `approved_slots = 0` produced **exact `36 / 36` parity** between graph-on and graph-off runs. Until edges pass explicit evidence verification and human adjudication, no graph-based answering or navigation contribution can be measured or claimed.

---

## 4. Batch 2 Human Adjudication & Entailment Validation Requirements

No edge is valid today, and no threshold may be tuned retrospectively to auto-promote existing `425` NLI or `59` CPL candidates without human verification. Batch 2 must satisfy all five requirements below before authorizing any edge:

1. **Scope Isolation by Quarantine Lane:**
   - Restrict initial Batch 2 adjudication to the `864` slots in `STANDARD_PILOT_PENDING_QUALIFICATION`.
   - Keep `DEFER_DIAGNOSTIC_FLAG` (`576` slots) and `DEFER_DRAFT_IDENTITY` (`288` slots) locked until their underlying diagnostic flags and draft concept-identity defects (see `CONCEPT_RECONCILIATION_REPORT.md`) are resolved.
2. **Full Slot-to-Evidence-Passage Mapping Verification (`full_slot_evidence_mapping_verified`):**
   - For every candidate slot under review, bind the `(head_concept, relation_type, tail_concept)` triple to concrete `PAIR_CONTEXT` and `EvidencePassage` IDs with verified locators (`locator_status = PASS` in `FIX01H`).
   - Confirm that the underlying passages are not held for unresolved source rights before allowing any downstream serving or public reporting.
3. **Double-Blind Human Gold Adjudication (`human_gold_qualified`):**
   - Draw a stratified validation/adjudication sample across all 6 relation types (`REQUIRES`, `ENABLES`, `USES`, `PART_OF`, `CONTRASTS_WITH`, `RELATED_TO`) and score strata (including negative controls below threshold, not only `>= 0.8` NLI or `>= 0.5` CPL).
   - Collect independent binary/graded directional judgments from at least two domain annotators verifying: (a) both concepts are correctly grounded in the cited passage(s), (b) the passage(s) explicitly entail the stated directional relation, and (c) the directionality (`head -> tail` vs `tail -> head`) is correct.
   - Adjudicate all disagreements via a third reviewer and report inter-annotator agreement (Krippendorff's $\alpha$ or Cohen's $\kappa$).
4. **Probability Calibration & Pre-Registered Acceptance Rule (`calibrated_semantic_probabilities_available`):**
   - Fit and validate calibration (e.g., Platt scaling / isotonic calibration or temperature-scaled softmax reconstruction over the 6 directional relation logits) on a held-out calibration split of the human-adjudicated sample.
   - Pre-register the minimum precision target and calibrated acceptance threshold per relation type before evaluating promotion yield on the remaining `STANDARD_PILOT_PENDING_QUALIFICATION` slots.
5. **Auditable Governance Sign-Off (`graph_promotion_authorized`):**
   - Only edges that pass both (a) verified `EvidencePassage` entailment mapping and (b) either direct human gold approval or a pre-registered calibrated gate validated against human gold may be written to a new versioned acceptance ledger (`accepted = True`).
   - Do not mutate `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` in place; emit a separate Batch 2 promotion manifest with SHA-256 provenance, annotator agreement metrics, and explicit separation of `human_gold` vs `calibrated_model` accepted edges.
