# Concept Reconciliation Report (V5 Release `460654496f423d88`)

**Recorded:** 2026-12-13  
**Primary Evidence Sources:**
- `docs/releases/v5/v5_graph_diagnostics.json`
- `REMEDIATION_BASELINE.md` (§4)
- `docs/releases/v5/provenance_v5.json`
- `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md` (§3)

**Authoritative Concept Count Status:** `UNKNOWN` (unreconciled across Kùzu and JSONL release artifacts). Neither store contains any production-authorized or canonicalization-verified concepts (`0` production-authorized in Kùzu; `0` `canonicalization_verified = True` in JSONL).

---

## 1. Executive Summary

Two concept stores exist in the `sigir2027_verified_v5` release (`460654496f423d88`), and they do not match:

| Artifact | Record Count | Distinct Raw Names | Distinct Lowercased Names | Source-Backed / Linked | Domains Covered | Verification / Serving Status |
|---|---:|---:|---:|---:|---:|---|
| Kùzu `CandidateConcept` (`private_structural_candidate_graph_05b00dabb29621f2.kuzu`) | **22,987** | **22,987** | **22,767** | **22,987** (all via `MENTIONED_IN` to `EvidencePassage`) | **16** | `status = 'QUARANTINED'` (22,987/22,987); `production_authorized = False` (22,987/22,987) |
| JSONL `cumulative_concepts.jsonl` | **51,842** | **51,459** | **50,960** | **12,874** (`mention_count > 0` and `passage_count > 0`) | **20** | `PROVISIONAL` (45,581), `PROVISIONAL_LEXICAL_GROUP` (6,261); `canonicalization_verified = True` on **0 / 51,842** |

Exact lowercased-name overlap arithmetic:
- **Shared (in both Kùzu and JSONL):** `18,928`
- **Kùzu-only:** `3,839` (`18,928 + 3,839 = 22,767` Kùzu distinct lowercased names)
- **JSONL-only:** `32,032` (`18,928 + 32,032 = 50,960` JSONL distinct lowercased names)
- **Combined union of distinct lowercased names:** `18,928 + 3,839 + 32,032 = 54,799`

Deletion or forced deduplication is **prohibited** (see Section 5). The two stores reflect different extraction and materialization populations rather than a simple export lag.

---

## 2. Store-by-Store Verified Measurements

### 2.1 Kùzu `CandidateConcept` Store
Verified measurements from `docs/releases/v5/v5_graph_diagnostics.json`:
- **Total nodes:** `22,987`
- **Distinct raw names:** `22,987` (1:1 with node count; `0` exact raw-string duplicates inside Kùzu)
- **Distinct lowercased names:** `22,767` (`220` case-variant collisions within Kùzu)
- **Passage linkage:** `22,987 / 22,987` concepts have at least one `MENTIONED_IN` edge to `EvidencePassage` (`36,560` total `MENTIONED_IN` edges across `11,540` `EvidencePassage` nodes from `60` distinct sources)
- **Quarantine & authorization:**
  - `status = 'QUARANTINED'`: `22,987 / 22,987`
  - `production_authorized = False`: `22,987 / 22,987`
- **Domain coverage:** `16` domain labels present; **4 domain labels are completely absent** from Kùzu (`algorithms`, `data_structures`, `Machine Learning`, `Artificial Intelligence`).

| Kùzu Domain Label | `CandidateConcept` Count |
|---|---:|
| `discrete_mathematics` | 4,937 |
| `Computer Networks` | 4,135 |
| `Distributed Systems` | 3,972 |
| `Software Engineering` | 2,570 |
| `DSA_Discrete_Mathematics` | 1,371 |
| `Computer Architecture` | 1,262 |
| `Database Systems` | 1,189 |
| `Probability` | 669 |
| `Linear Algebra` | 602 |
| `Optimization` | 544 |
| `Statistics` | 491 |
| `Information Retrieval` | 358 |
| `Natural Language Processing` | 299 |
| `Operating Systems` | 271 |
| `Computer Vision` | 250 |
| `Deep Learning` | 67 |
| `algorithms` | **0 (MISSING)** |
| `data_structures` | **0 (MISSING)** |
| `Machine Learning` | **0 (MISSING)** |
| `Artificial Intelligence` | **0 (MISSING)** |
| **Total (16 domains present)** | **22,987** |

### 2.2 JSONL `cumulative_concepts.jsonl` Store
Verified measurements from `docs/releases/v5/v5_graph_diagnostics.json` and `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md`:
- **Total rows:** `51,842`
- **Distinct raw names:** `51,459` (`383` exact raw-name repetitions across rows)
- **Distinct lowercased names:** `50,960` (`882` case/duplicate collisions across rows)
- **Cross-domain collisions:** `352` lowercased names appear under more than one domain label without disambiguation (e.g., `priority queue` under both `algorithms` and `data_structures`).
- **Canonicalization status:** `canonicalization_verified = True` for `0 / 51,842` rows.
- **Status breakdown:**
  - `PROVISIONAL_LEXICAL_GROUP`: `6,261`
  - `PROVISIONAL`: `45,581` (`1,709` `v5b_` + `4,904` `v5c_` + `38,968` `r5_*`)
- **ID prefix breakdown:**

| ID Prefix | Row Count | Status | Provenance Cohort |
|---|---:|---|---|
| `LC` | 6,261 | `PROVISIONAL_LEXICAL_GROUP` | `day01_base` lexical-group concepts |
| `v5b_` | 1,709 | `PROVISIONAL` | `day01_base` (`DSA_Discrete_Mathematics`) |
| `v5c_` | 4,904 | `PROVISIONAL` | `day01_base` |
| `r5_*` (16 hex shards `r5_0`–`r5_f`) | 38,968 | `PROVISIONAL` | Unlinked provisional extractions |
| **Total** | **51,842** | — | — |

Exact `r5_*` shard counts in `v5_graph_diagnostics.json`:
`r5_0`: 2,410 · `r5_1`: 2,475 · `r5_2`: 2,485 · `r5_3`: 2,424 · `r5_4`: 2,372 · `r5_5`: 2,440 · `r5_6`: 2,537 · `r5_7`: 2,309 · `r5_8`: 2,506 · `r5_9`: 2,413 · `r5_a`: 2,444 · `r5_b`: 2,426 · `r5_c`: 2,398 · `r5_d`: 2,486 · `r5_e`: 2,460 · `r5_f`: 2,383 (sum = `38,968`).

- **Evidence linkage disparity:**
  - `mention_count > 0`: **12,874** rows (`6,261 + 1,709 + 4,904 = 12,874`)
  - `passage_count > 0`: **12,874** rows
  - `mention_count == 0` and `passage_count == 0`: **38,968** rows (100% of `r5_*` rows)

| JSONL Domain Label | Total Rows | Source-Backed (`mention_count > 0`, `passage_count > 0`) | Unlinked (`mention_count = 0`) |
|---|---:|---:|---:|
| `discrete_mathematics` | 6,325 | 6,325 | 0 |
| `Machine Learning` | 6,152 | 0 | 6,152 |
| `Computer Networks` | 4,777 | 0 | 4,777 |
| `Distributed Systems` | 3,792 | 0 | 3,792 |
| `algorithms` | 3,558 | 3,558 | 0 |
| `Operating Systems` | 3,481 | 0 | 3,481 |
| `Linear Algebra` | 2,883 | 0 | 2,883 |
| `Optimization` | 2,655 | 0 | 2,655 |
| `Software Engineering` | 2,573 | 0 | 2,573 |
| `Statistics` | 2,208 | 0 | 2,208 |
| `Information Retrieval` | 2,058 | 0 | 2,058 |
| `Computer Architecture` | 2,010 | 0 | 2,010 |
| `Computer Vision` | 1,969 | 0 | 1,969 |
| `DSA_Discrete_Mathematics` | 1,709 | 1,709 | 0 |
| `Database Systems` | 1,652 | 0 | 1,652 |
| `data_structures` | 1,282 | 1,282 | 0 |
| `Artificial Intelligence` | 975 | 0 | 975 |
| `Probability` | 730 | 0 | 730 |
| `Deep Learning` | 594 | 0 | 594 |
| `Natural Language Processing` | 459 | 0 | 459 |
| **Total (20 domains present)** | **51,842** | **12,874** | **38,968** |

---

## 3. Overlap Arithmetic & Domain Mismatch

Comparing distinct lowercased names across both stores:

```
Kùzu lowercased (22,767)                 JSONL lowercased (50,960)
┌────────────────────────┬───────────────┬────────────────────────┐
│   Kùzu-only: 3,839     │ Shared:18,928 │  JSONL-only: 32,032    │
└────────────────────────┴───────────────┴────────────────────────┘
```

1. **Kùzu total distinct lowercased:** `18,928 + 3,839 = 22,767`
2. **JSONL total distinct lowercased:** `18,928 + 32,032 = 50,960`
3. **Why Kùzu has 3,839 names absent from JSONL:** Kùzu materialized `CandidateConcept` nodes directly from the `11,540` `EvidencePassage` nodes across the 16 non-quarantined-domain cohorts, creating `MENTIONED_IN` edges and `CandidatePair` structural slots without exporting those extracted nodes back into `cumulative_concepts.jsonl`.
4. **Why JSONL has 32,032 names absent from Kùzu:**
   - First, the 4 domains missing from Kùzu (`Machine Learning` 6,152, `algorithms` 3,558, `data_structures` 1,282, `Artificial Intelligence` 975) account for `11,967` raw rows in JSONL, all excluded from Kùzu because their underlying corpus sources are 100% quarantined (`HOLD` in `fix01h_passage_processing_manifest`).
   - Second, `cumulative_concepts.jsonl` includes `38,968` `r5_*` unlinked provisional extractions across the 16 non-`day01_base` domains; only a subset of those (`18,928` lowercased names overall) coincide lexically with Kùzu `CandidateConcept` names, leaving the remainder unmaterialized in Kùzu.

### Domain Schema Discrepancy (20 Raw Labels vs 12 Canonical Domains)
Per `docs/releases/v5/provenance_v5.json`:
- Only **5** release labels match `CANONICAL_DOMAINS` exactly (`Computer Architecture`, `Computer Networks`, `Database Systems`, `Operating Systems`, `Software Engineering`).
- **14** release labels are unapproved proposed aliases (`approved: false`).
- **1** label (`Distributed Systems`, 3,792 JSONL concepts / 3,972 Kùzu concepts / 1,607 dev-conditional passages) has `NO_CANONICAL_DOMAIN`.
- **3** canonical curriculum domains have **0** passages and **0** concepts in both stores: `Automata Theory`, `Compiler Design`, `Information Security`.

---

## 4. Root Cause Analysis

The discrepancy is caused by **two distinct extraction/materialization populations** that were never reconciled into a single canonical table:

1. **Kùzu materialization population (22,987 nodes):** Built solely over the `EvidencePassage`-grounded subset (`11,540` `EvidencePassage` nodes across `60` sources and `16` domain labels). Every `CandidateConcept` node in Kùzu has at least one `MENTIONED_IN` edge (`22,987 / 22,987`) and participates in structural `CandidatePair` (`78,828` nodes) / `CANDIDATE_SLOT` (`945,936` rels) scaffolding. The 4 domains whose sources are 100% held in `FIX01H` (`algorithms`, `data_structures`, `Machine Learning`, `Artificial Intelligence`) were omitted from Kùzu entirely.
2. **JSONL aggregation population (51,842 rows):** `cumulative_concepts.jsonl` concatenated two incompatible cohorts:
   - `day01_base` concepts (`LC` = 6,261, `v5b_` = 1,709, `v5c_` = 4,904; total = `12,874`) covering 4 domain labels (`discrete_mathematics`, `algorithms`, `data_structures`, `DSA_Discrete_Mathematics`), all retaining `mention_count > 0` and `passage_count > 0`.
   - `r5_*` provisional extractions (`38,968` rows across the remaining 16 domains) appended with `mention_count = 0` and `passage_count = 0`, without backfilling `MENTIONED_IN` edges, reconciling ID prefixes (`LC`/`v5b_`/`v5c_`/`r5_*` vs Kùzu node IDs), or running canonicalization verification (`0 / 51,842`).

As a result, neither store alone is complete or authoritative:
- Kùzu lacks `algorithms`, `data_structures`, `Machine Learning`, and `Artificial Intelligence`, and misses `32,032` lowercased names present in JSONL.
- `cumulative_concepts.jsonl` lacks `3,839` passage-grounded lowercased names present in Kùzu, leaves `38,968` concepts unlinked to passages, and fails to disambiguate `352` cross-domain name collisions.

---

## 5. Non-Destructive Policy: Prohibition on Deletion or Forced Deduplication

**Explicit Prohibition:**
1. **Do NOT delete** the `32,032` JSONL-only names, the `38,968` `r5_*` zero-mention rows, or the `3,839` Kùzu-only nodes. Deleting `r5_*` rows would erase concept records for 16 domains; deleting Kùzu-only nodes would destroy `MENTIONED_IN` passage provenance and `CandidatePair` / `CANDIDATE_SLOT` graph references.
2. **Do NOT force-deduplicate** by raw or lowercased string equality (`lower(name)`). Force-merging `220` case collisions in Kùzu, `882` collisions in JSONL, or `352` cross-domain collisions (`priority queue` across `algorithms` and `data_structures`, etc.) without domain context and human review would collapse distinct senses and break provenance joins.

---

## 6. Batch 2 Canonicalization & Human Gold Evaluation Plan

Batch 2 must reconcile both populations non-destructively before any concept set is used in retrieval or graph evaluation:

1. **Freeze Provenance Mapping Table (No In-Place Deletion):**
   - Create an explicit reconciliation ledger linking `cumulative_concepts.jsonl` IDs (`LC`, `v5b_`, `v5c_`, `r5_*`) and Kùzu `CandidateConcept` node IDs via `(normalized_name, domain_label, source_passage_ids)`.
   - Classify each entry into one of four provenance buckets: `BOTH_GROUNDED`, `KUZU_GROUNDED_ONLY`, `JSONL_DAY01_ONLY`, or `JSONL_R5_UNLINKED`.
2. **Resolve Domain Identity Before Concept Grouping:**
   - Ratify the `20 -> 12` (or `13` if `Distributed Systems` is formally added) canonical domain mapping in `provenance_v5.json` so `algorithms`, `data_structures`, `DSA_Discrete_Mathematics`, and `discrete_mathematics` do not generate false cross-domain duplicates.
   - Remove silent defaults (such as defaulting unknown domains to `AI & Machine Learning`) and enforce the approved domain table in ingestion gates.
3. **Passage Backfill & Source Rights Unblock:**
   - Resolve the rights hold on the 4 sources/groups emptying `algorithms` (`ERICKSON-ALGORITHMS`), `data_structures` (`ODS-PSEUDOCODE`), `Machine Learning` (3 Springer ML titles), and `Artificial Intelligence` (2 Springer RL surveys) so `EvidencePassage` nodes can be materialized for all 20 labels.
   - Backfill `MENTIONED_IN` and `passage_count` / `mention_count` for the `38,968` `r5_*` concepts against `cumulative_passages.jsonl` (`23,352` passages), flagging any concept with `0` corpus matches after backfill as `UNATTESTED_IN_V5`.
4. **Disambiguate Collisions (`352` Cross-Domain + `220`/`882` Lexical):**
   - Keep separate canonical IDs per `(canonical_term, canonical_domain)` for polysemous or multi-domain terms unless two reviewers confirm sense equivalence.
   - Record lexical variants (`PROVISIONAL_LEXICAL_GROUP`, case differences, abbreviations) as alias links rather than destructive merges.
5. **Human Gold Evaluation Protocol for Canonicalization:**
   - Draw a stratified sample across the 4 provenance buckets (`BOTH_GROUNDED`, `KUZU_GROUNDED_ONLY`, `JSONL_DAY01_ONLY`, `JSONL_R5_UNLINKED`) and across the `352` cross-domain collisions.
   - Require independent double annotation by two domain reviewers assessing: (a) valid technical concept (`yes/no`), (b) canonical domain assignment, (c) passage grounding validity against linked `EvidencePassage`, and (d) merge/split correctness for lexical variants.
   - Compute and report inter-annotator agreement (Krippendorff's $\alpha$ or Cohen's $\kappa$) and precision per bucket before setting `canonicalization_verified = True` on any record. Any concept failing review remains `QUARANTINED` / `PROVISIONAL` and `production_authorized = False`.
