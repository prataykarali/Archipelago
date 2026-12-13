# Graph Validation Protocol (`GRAPH_VALIDATION_PROTOCOL.md`)

- **Date:** 2026-12-13 (UTC+05:30)
- **Release Anchor:** `460654496f423d88` (`FIX01H_V1` / `STAGE: RECOVERY-05_FIX06_FIX07`)
- **Status:** `PROTOCOL READY — PENDING OWNER APPROVAL (ZERO EDGES PROMOTED; FIX07 LEDGER & OKF v1/v2 UNTOUCHED)`
- **Immutable Data Anchors:**
  - V5 Kùzu DB: `private_structural_candidate_graph_05b00dabb29621f2.kuzu` (`sha256: 05b00dabb29621f2db5a3035a88f05e2b6d53b573412eaefbaa5eb1869d0bd0c`, `Prataykarali/graphier@3aa89d8875c9ad673ee86c39b76fb15b57399efe`)
  - FIX07 Ledger: `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` (`sha256: 67f5eadf654cb715e6e9f62a880871ef3af17d135b8fc6adf68d01209ee72e72`)
  - FIX07 Policy: `fix07_00_conservative_policy_69fd3bcac46f5a97.json` (`sha256: 69fd3bcac46f5a97781ed3239800c257b8bdd53c55b6cd0ab61950d5e5eb6d5f`)
  - OKF v1 / v2 Fixtures: `host_inference/fixtures/okf_graph.json` (`9818ac0e...2f76`) & `okf_graph_v2_d14.json` (`4f6861e6...35ac`)
- **Evidence Receipts:** [v5_graph_diagnostics.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/v5_graph_diagnostics.json), [okf_kuzu_compatibility.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/okf_kuzu_compatibility.json), [GRAPH_RELATIONSHIP_QUALITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/GRAPH_RELATIONSHIP_QUALITY_REPORT.md), [OKF_KUZU_COMPATIBILITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/OKF_KUZU_COMPATIBILITY_REPORT.md), [CONCEPT_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CONCEPT_RECONCILIATION_REPORT.md), and Batch 2B read-only Kùzu/FIX07 join outputs (`/tmp/batch2_ro_audit.json`, `/tmp/batch2_fix07_kuzu_join.json`).

---

## 1. Non-Negotiable Ground Truths & Conceptual Boundaries

1. **`945,936` Kùzu `CANDIDATE_SLOT` edges are structural slot instantiations, NOT semantic assertions.** Every one of the `78,828` `CandidatePair` nodes is uniformly instantiated with `6` relation types × `2` directions = `12` slots (`157,656` slots each). All `945,936` carry `status = 'QUARANTINED'`, `semantic_verified = False`, and `graph_promotion_approved = False`.
2. **`425` high-NLI-score (`>= 0.8`) and `59` CPL-thresholded (`>= 0.5`) FIX07 slots are diagnostic model outputs, NOT human-verified relationships.** All `1,728` FIX07 slots carry `accepted = False`, `production_eligible = False`, and `semantic_status = 'UNQUALIFIED_CANDIDATE'`.
3. **Current accepted semantic edges = `0`.** Presence of an `evidence_id`, `EvidencePassage` link, or `PAIR_CONTEXT` co-occurrence edge is **NOT** proof of relation entailment.
4. **Prohibitions in Batch 2:** Do NOT promote any FIX07 slot, flip any Kùzu flag, rewrite `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json`, lower acceptance thresholds to increase yield, merge OKF v1/v2 into V5, or run graph-enabled D15 experiments on unqualified edges.

---

## 2. Candidate-to-Evidence Mapping Coverage Report (Batch 2B #3)

Read-only queries directly executed against Kùzu `05b00dab...`, `cumulative_passages.jsonl`, `fix01h_passage_processing_manifest`, `SOURCE_MASTER_REGISTRY.csv`, and `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` establish the following exact 6-dimension coverage:

### 2.1 Kùzu Structural Graph Coverage (`78,828` CandidatePair / `11,540` EvidencePassage)

| Mapping Dimension | `EvidencePassage` (`11,540` nodes, `60` sources) | `CandidatePair` (`78,828` nodes, `85,125` `PAIR_CONTEXT` links) | Verification Status / Caveat |
|---|---:|---:|---|
| **1. Concrete `EvidencePassage`** | **11,540** (`100%`) | **78,828** (`100%` via `PAIR_CONTEXT`) | Structural link present; only `60` of `80` ingested sources appear (`4` quarantined domains have `0` nodes). |
| **2. Valid Locator (`locator_status = PASS`)** | **11,540** (`100%` joined to `FIX01H`) | **78,828** (`100%` have >=1 `PASS` EP) | Physical PDF page exists in `FIX01H`. |
| **3. Verified Source (`document_id` / attribution / manifest)** | `document_id`: **3,777** (`32.7%`)<br>Complete attrib: **3,777** (`32.7%`)<br>In declared `62`: **8,575** (`74.3%`)<br>In unmanifested `18`: **2,965** (`25.7%`) | `document_id`: **11,183** (`14.2%`)<br>Complete attrib: **11,183** (`14.2%`)<br>In declared `62`: **59,335** (`75.3%`) | `67.3%` of Kùzu `EvidencePassage` nodes and `85.8%` of `CandidatePair` contexts trace only to passages missing `document_id` and full CC-BY attribution. |
| **4. Eligible Rights Status** | Dev-staged (`CONDITIONAL_TEXT_SCOPE_REVIEW`): **11,540**<br>`HOLD` quarantined: **0**<br>`production_authorized = True`: **0** | >=1 dev-staged EP: **78,828**<br>`production_authorized = True`: **0** | Development-staged conditional scope only; **0** serving-eligible (`PROHIBITED_BY_CAMPAIGN_POLICY`). |
| **5. Correct Concept Grounding** | `22,987` `CandidateConcept` w/ `MENTIONED_IN` (`36,560` edges); `0` canonicalization-verified | **0** verified (all `CandidateConcept` `status='QUARANTINED'`, `production_authorized=False`) | Presence of `MENTIONED_IN` ≠ verified concept canonicalization (`22,987` Kùzu vs `51,842` JSONL unreconciled). |
| **6. Explicit Relation Entailment** | N/A | **0 / 78,828 pairs (`0 / 945,936` slots)** | **`semantic_verified=False` and `graph_promotion_approved=False` everywhere.** Co-occurrence ≠ entailment. |

### 2.2 FIX07 Ledger-to-Kùzu Mapping Audit (`1,728` Slots / `144` Pairs)

Exact read-only join testing reveals **two critical structural findings**:

| Mapping Path Tested | All FIX07 (`1,728` slots / `144` pairs) | Standard Pilot (`864` slots / `72` pairs) | Root Cause Observed |
|---|---:|---:|---|
| Direct `FIX07.pair_id == Kuzu.CandidatePair.pair_key` | **0** | **0** | Incompatible ID schemes (`24`-hex in FIX07 vs `64`-hex in Kùzu). |
| Direct `FIX07.slot_id == Kuzu.CANDIDATE_SLOT.slot_key` | **0** | **0** | Incompatible ID schemes (`32`-hex in FIX07 vs `64`-hex in Kùzu). |
| Direct `FIX07.evidence_ids (E#####) == Kuzu.PAIR_CONTEXT.evidence_id` | **0** | **0** | FIX07 cites sequential `E#####` IDs (e.g., `E05278`, `E08036`) referencing an external `pilot_registry` file rather than Kùzu's `64`-hex `PAIR_CONTEXT.evidence_id`. |
| Concept join against `cumulative_concepts.jsonl` | **0** | **0** | FIX07 uses `pc_*` IDs matching Kùzu (`CandidateConcept`), whereas JSONL uses `LC*` / `v5b_*` / `v5c_*` / `r5_*`. |
| `source_concept_id` present in Kùzu `CandidateConcept` | **948** (`54.9%`) | **630** (`72.9%`) | Remainder belong to concepts absent from shipped V5 Kùzu snapshot. |
| Both `source` & `target_concept_id` in Kùzu `CandidateConcept` | **564** (`32.6%`) | **492** (`56.9%`) | Concept-pair cross-snapshot drift (`DEFER_DIAGNOSTIC_FLAG` has only `48/576`, `DEFER_DRAFT_IDENTITY` has `24/288`). |
| **Matched unordered `(concept_a, concept_b)` in Kùzu `CandidatePair`** | **312 slots (`26` unique pairs)** | **276 slots (`23` unique pairs)** | **Only `18.1%` of FIX07 slots (`31.9%` of Standard Pilot) resolve to a Kùzu `CandidatePair` `EvidencePassage` today!** |
| … with Concrete EP + `PASS` Locator + Dev-Staged | **312 slots (`26` pairs)** | **276 slots (`23` pairs)** | Confirmed via `CandidatePair -> PAIR_CONTEXT -> EvidencePassage -> FIX01H`. |
| … backed by `declared_62` source | **264 slots** | **228 slots** | `48` standard-pilot slots rest on unmanifested sources. |
| … backed by `has_document_id` & Complete Attribution | **60 slots** | **48 slots** | Majority of Kùzu-matched FIX07 contexts still trace to passages missing `document_id` and attribution. |
| … `production_authorized = True` / Entailment Verified | **0 / 1,728** | **0 / 864** | Confirming `recovery_05_summary.full_slot_evidence_mapping_verified == false`. |

---

## 3. FIX07 Quarantine Lane & Score Stratification Report (Batch 2B #4)

All `1,728` FIX07 slots distribute symmetrically (`288` per relation type across `6` types; `12` directional slots per unique `pair_id` × `144` unique pairs = `1,728` slots):

| Queue Lane | Total Slots | Unique Pairs (`pair_id`) | Accepted | NLI `>= 0.8` | NLI `0.5–0.8` | NLI `0.2–0.5` | NLI `< 0.2` | CPL `>= 0.5` (`REQUIRES`) | Research Routes (`slots` per route) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`STANDARD_PILOT_PENDING_QUALIFICATION`** *(Authorized initial pilot scope)* | **864** | **72** | **0** | 182 | 45 | 37 | 600 | **31** | `PRIORITY_RESEARCH_REVIEW`: `288`; `QUARANTINED_POOR_DISCRIMINATION`: `144`; `QUARANTINED_TEMPLATE_SENSITIVE`: `144`; `QUARANTINED_WEAK_DISCRIMINATION`: `144`; `QUARANTINED_WEAK_SEPARATION`: `144` |
| `DEFER_DIAGNOSTIC_FLAG` *(Locked)* | **576** | **48** | **0** | 151 | 36 | 31 | 358 | **16** | `PRIORITY_RESEARCH_REVIEW`: `192`; `4` other `QUARANTINED_*` routes × `96` each |
| `DEFER_DRAFT_IDENTITY` *(Locked)* | **288** | **24** | **0** | 92 | 15 | 16 | 165 | **12** | `PRIORITY_RESEARCH_REVIEW`: `96`; `4` other `QUARANTINED_*` routes × `48` each |
| **Total FIX07 Ledger** | **1,728** | **144** | **0** | **425** | **96** | **84** | **1,123** | **59** (`288` total `REQUIRES`) | |

### 3.1 Score Stratification Within `STANDARD_PILOT_PENDING_QUALIFICATION` (`864` Slots = `144` / Relation Type)

| Relation Type | Slots (`72` pairs × `2` dirs) | NLI `>= 0.8` | NLI `0.5–0.8` | NLI `0.2–0.5` | NLI `< 0.2` | CPL (`>=0.5` / `0.2–0.5` / `<0.2`) | Critical Stratification Finding |
|---|---:|---:|---:|---:|---:|---|---|
| `CONTRASTS_WITH` | 144 | 70 | 17 | 8 | 49 | N/A | Symmetric score clustering (`70 >= 0.8`) requires negative-control sampling |
| `PART_OF` | 144 | 24 | 10 | 5 | 105 | N/A | Sparse positive tail |
| `USES` | 144 | 17 | 3 | 4 | 120 | N/A | Very sparse high-NLI (`17 >= 0.8`) |
| `ENABLES` | 144 | 11 | 6 | 10 | 117 | N/A | Only `11 >= 0.8` (`14` directional prerequisite cases scarce) |
| **`REQUIRES`** | **144** | **0** | **0** | **1** | **143** | **`31` / `15` / `98`** | **ZERO `REQUIRES` slots have NLI `>= 0.5`; prerequisite signal comes solely from CPL (`31 >= 0.5`)!** |
| `RELATED_TO` | 144 | 60 | 9 | 9 | 66 | N/A | Excluded from Arm D prerequisite navigation (`NAVIGATION_ALLOWED_RELATIONS`) |

---

## 4. Stratified Human Adjudication Protocol (Pilot & Full Calibration)

### 4.1 Scope Restriction & Prerequisites
1. **Start strictly with `STANDARD_PILOT_PENDING_QUALIFICATION` (`864` slots / `72` pairs).** Keep `DEFER_DIAGNOSTIC_FLAG` (`576` slots) and `DEFER_DRAFT_IDENTITY` (`288` slots) locked until concept-identity reconciliation (Phase C1/C2) and diagnostic flags are resolved.
2. **Evidence-Resolution Prerequisite:** Before presenting any FIX07 slot to human annotators, resolve `FIX07.pilot_registry` (`E#####` pointers) to concrete Kùzu `EvidencePassage` / `cumulative_passages.jsonl` records (either via Kùzu `CandidatePair` join [`276` slots currently reachable] or by auditing the pinned `pilot_registry` JSON against V5 `cumulative_passages.jsonl` — never inventing passage links).

### 4.2 Two-Stage Stratified Sampling Design (Addressing the `72`-Pair Ceiling)
Because `STANDARD_PILOT_PENDING_QUALIFICATION` contains **864 directional slots across only 72 unique concept pairs**, a 300-pair sample cannot come solely from FIX07 (`72 < 300`):
- **Stage A — FIX07 Standard Pilot Adjudication (`300` stratified slots covering `72` unique pairs):** Evaluate feasibility and baseline model calibration error on **300 candidate slots** across all 6 relation types (`50` slots per relation: balanced across High-Score stratum [`NLI >= 0.8`, or `CPL >= 0.5` for `REQUIRES`], Ambiguous Mid stratum [`0.2 <= score < 0.8` / `0.2–0.5`], and Low-Score Negative Control stratum [`< 0.2`]). Do NOT assume `300` slots / `72` pairs is statistically sufficient for final promotion claims without post-pilot variance and cluster-correlation checks.
- **Stage B — Post-Decision V5 Pair Expansion (for independent calibration & `~300+`-pair statistical power):** Draw an independent stratified sample of **unique pairs** (`CandidatePair` nodes from Kùzu `78,828` pool, prioritizing pairs with `document_id`, complete attribution, and Decision D cleared rights) stratified across the active canonical domains and relation types, disjoint at the **concept-pair and document-group level** from Stage A and held-out evaluation sets.

### 4.3 Mandatory Per-Candidate Annotation Record Schema
Every reviewed candidate must record all 10 required fields:
1. `head_concept_id` & normalized surface form (and tail concept ID + surface form)
2. `relation_type` (`REQUIRES`, `ENABLES`, `USES`, `PART_OF`, `CONTRASTS_WITH`, `RELATED_TO`)
3. `directionality` (`head -> tail` verified explicitly; reverse directions recorded distinctly)
4. `evidence_passage_ids` (concrete `EvidencePassage` / `pilot_passage_key` IDs; non-empty)
5. `pair_context_ids` (concrete Kùzu `PAIR_CONTEXT.evidence_id` or reconciled `pilot_registry` pointer)
6. `verified_source_and_locator` (`source_id`, `document_id`, `document_sha256`, physical `page`, `locator_status == PASS`)
7. `passage_rights_eligibility` (`CONDITIONAL_TEXT_SCOPE_REVIEW` vs `HOLD`, source rights category, attribution completeness)
8. `annotator_judgments` (at least **two independent domain-qualified annotators**, blind to raw NLI/CPL scores and lane routes, scoring: (a) concept grounding validity, (b) explicit textual entailment of relation type, (c) directional accuracy, and (d) causal vs correlational/associative distinction where applicable)
9. `adjudication_outcome` (**third independent domain-qualified adjudicator** resolves all inter-annotator disagreements; final verdict in `{ACCEPT_ENTAILED, REJECT_NO_ENTAILMENT, REJECT_WRONG_DIRECTION, REJECT_BAD_CONCEPT_GROUNDING, REJECT_RIGHTS_HOLD}`)
10. `rejection_reason` (mandatory structured code whenever `adjudication_outcome != ACCEPT_ENTAILED`)

### 4.4 Agreement, Calibration & Pre-Registered Acceptance Governance
- **Inter-Annotator Agreement:** Compute and report **Krippendorff's $\alpha$** (primary across all categories & annotators) and pairwise **Cohen's $\kappa$** (secondary for binary entailment/direction pairs), with confusion matrices archived prior to adjudication cleanup. Minimum gate before trusting labels for calibration: **$\alpha \ge 0.70$**.
- **Strict Separation of Gold vs Calibrated Acceptance:** Tag every promoted edge in a **new versioned promotion manifest** (NEVER mutating `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` in place):
  - `HUMAN_VERIFIED` (`direct_human_gold`): explicitly judged `ACCEPT_ENTAILED` by the human adjudication workflow.
  - `CALIBRATED_MODEL_ACCEPTED`: predicted by calibrated probabilities (isotonic/Platt/temperature scaling fit on an independent calibration split of human-gold labels and evaluated on a **strictly disjoint** validation split).
- **Pre-Registered Precision Targets (Locked Prior to Yield Inspection):** Before inspecting promotion counts on unannotated candidates, pre-register minimum precision targets per relation class (e.g., $\ge 0.90$ precision for prerequisite edges `REQUIRES`/`ENABLES` entering `NAVIGATION_ALLOWED_RELATIONS`, $\ge 0.85$ for `USES`/`PART_OF`/`CONTRASTS_WITH`) in the Batch 2C calibration plan. **Prohibited:** lowering probability thresholds post-hoc to inflate promoted edge counts.

---

## 5. OKF-to-V5 Compatibility Audit Summary (Batch 2B #5)

From [okf_kuzu_compatibility.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/okf_kuzu_compatibility.json) and [OKF_KUZU_COMPATIBILITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/OKF_KUZU_COMPATIBILITY_REPORT.md):

| Compatibility Check | OKF v1 (`okf_graph.json`) | OKF v2 (`okf_graph_v2_d14.json`) | V5 Impact |
|---|---:|---:|---|
| Nodes / Edges | `610` nodes / `1,988` edges | `631` nodes / `1,943` edges | Separate legacy fixture schema (`doc_refs` & strings) |
| Review Status | `1,988` `UNSPECIFIED` (`0` human) | `1,943` `PENDING_REVIEW` (`0` `HUMAN_VERIFIED`) | Cannot treat OKF edges as human gold |
| Lowercased Concept Overlap w/ V5 Kùzu (`22,767`) | `56` (`554` OKF-only) | `56` (`575` OKF-only) | Merging injects >`550` ungrounded nodes |
| `doc_refs` in V5 Declared (`105`) | `26 / 64` | `26 / 130` | All `26` have `0` passages in V5 today |
| **`doc_refs` in V5 Ingested (`80`)** | **`0 / 64`** | **`0 / 130`** | **Zero passage backing in V5; cannot ground edges** |
| Noise & Fallback Concentration | `891` `co_mention` (`44.8%`); `98` w/o evidence | `921` `RELATED_TO` (`47.4%`); `91` inherited-only; `282` nodes (`44.7%`) in `General Computer Science` | High co-occurrence & generic domain pollution |
| Polluting / Prohibited `doc_refs` | Commercial `doc_*` stubs, `pearson_batch1`, `Index_*.pdf`, `upload_*` | Same + `66` free-text citation strings | Must be permanently excluded (`license_gate.py`) |

**Mandatory Isolation Ruling:** Keep `okf_graph.json` and `okf_graph_v2_d14.json` strictly isolated inside `host_inference/fixtures/` under `okf/graph/d14_schema.py::resolve_graph_path`. **Do NOT merge either OKF graph into V5 Kùzu.** Only if the `26` OA declared PDFs (`OSTEP`, `Vaswani2017`, etc.) are ingested under Decision A Path A may seed triples be re-extracted cleanly from V5 passages and subjected to the Section 4 human adjudication gate.
