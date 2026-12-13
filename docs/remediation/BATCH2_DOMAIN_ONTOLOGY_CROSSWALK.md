# Batch 2 Domain Ontology Crosswalk

- **Date:** 2026-12-13 (UTC+05:30)
- **Status:** `READ-ONLY CROSSWALK — PROPOSED ALIASES AND DISTRIBUTED SYSTEMS DISPOSITION PENDING OWNER APPROVAL`
- **Primary Evidence Sources:**
  - [DOMAIN_NORMALIZATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/DOMAIN_NORMALIZATION_SPEC.md)
  - [provenance_v5.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/provenance_v5.json) (`release_id: 460654496f423d88`, `policy_version: FIX01H_V1`)
  - [archipelago/release/provenance.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/release/provenance.py#L35-L155) (`DOMAIN_MAP`)
  - [archipelago/corpus/catalog_types.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/corpus/catalog_types.py#L14-L27) (`CANONICAL_DOMAINS`)
  - [okf/graph/d14_schema.py](file:///home/pratay-karali/Desktop/archipelago/okf/graph/d14_schema.py#L57-L73) (`ACADEMIC_DOMAINS`, `FALLBACK_DOMAIN_CS`, `FALLBACK_DOMAIN_SCI`)
  - [SOURCE_MASTER_REGISTRY.csv](file:///home/pratay-karali/Desktop/archipelago/SOURCE_MASTER_REGISTRY.csv)
  - [SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md](file:///home/pratay-karali/Desktop/archipelago/docs/sigir/SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md#L120-L129)

---

## 1. Reconciliation of the Five Coexisting Domain Schemes

Five conflicting domain schemes operate across ingestion, release provenance, Kùzu/OKF graphs, retrieval/evidence selection, and UI rendering:

| # | Scheme | Location | Label Count | Compatibility & Divergence |
|---|---|---|---:|---|
| 1 | `CANONICAL_DOMAINS` (Corpus canonical) | `archipelago/corpus/catalog_types.py:14-27` | **12** | Authoritative corpus pipeline curriculum list; enforced by `license_gate.py:89` (rejects non-canonical labels). |
| 2 | `ACADEMIC_DOMAINS` (OKF / Library / UI) | `okf/graph/d14_schema.py:57-70`, `library.py:70-83`, `suggestions.py:44-187`, `04-start-new-chat.js:180-193` | **12** | Matches 9 of 12 `CANONICAL_DOMAINS`; diverges verbatim on 3 strings (§1.1). |
| 3 | V5 Release Raw `domain` Labels | `cumulative_passages.jsonl`, `provenance_v5.json`, `provenance.py::DOMAIN_MAP` | **20** | 5 exact matches + 14 `PROPOSED_ALIAS` (`approved: false`) + 1 `NO_CANONICAL_DOMAIN` (`Distributed Systems`); 3 canonical domains absent (`0` passages). |
| 4 | OKF `v2_d14` Fixture Labels | `okf/graph/d14_schema.py:57-73`, `host_inference/fixtures/okf_graph_v2_d14.json` | **14** | 12 `ACADEMIC_DOMAINS` + `General Computer Science` (`282/631` nodes = `44.7%`) + `Natural Sciences` (`4/631` nodes). |
| 5 | Ad-hoc Runtime Maps | `graph.py:36-59`, `evidence_selection.py:80-123`, `candidate_corpus.py:10-27`, `part05_payload.py:39-47`, Pearson catalog | **9+1 / 12 / 5 / 7** | `evidence_selection.py` collapses `Compiler Design` & `Automata Theory` into `DOMAIN_COMPILERS` and adds `DOMAIN_PHYSICS_EE`; `graph.py` falls back to `"General Computer Science"`; `04-start-new-chat.js:240` still falls back silently to `'ai'`. |

### 1.1 Exact Crosswalk of the 12 Canonical Curriculum Domains Across Codebases

| # | Recommended Canonical Key (`catalog_types.CANONICAL_DOMAINS`) | `d14_schema.ACADEMIC_DOMAINS` / UI Label | `library.py` Key | `evidence_selection.py` Coarse Tag | D14 V3 OA Docs / Passages (`D14_SOURCE_INVENTORY.csv`) | V5 Ingested Sources / Passages (via `DOMAIN_MAP`) |
|---:|---|---|---|---|---:|---:|
| 1 | `Operating Systems` | `Operating Systems` | `os` | `OS` | 19 docs / 781 pass. | 4 src / 1,811 pass. (`1,707` staged, `104` quar.) |
| 2 | `Database Systems` | `Database Systems` | `dbms` | `DB` | 2 docs / 223 pass. | 7 src / 538 pass. (`354` staged, `184` quar.) |
| 3 | `Data Structures & Algorithms` | `Data Structures & Algorithms` | `dsa` | `DSA` | 2 docs / 1,145 pass. | 12 src* / 2,185 pass.* (`490` staged, `1,695` quar.) |
| 4 | `Computer Networks` | `Computer Networks` | `net` | `NETWORKS` | 3 docs / 455 pass. | 8 src / 2,427 pass. (`2,427` staged, `0` quar.) |
| 5 | `Compiler Design` | **`Compilers & Languages`** *(diverges)* | `cmp` | `COMPILERS` | 3 docs / 1,478 pass. | **0 src / 0 pass. (ABSENT)** |
| 6 | `Automata Theory` | **`Automata & Computation`** *(diverges)* | `aut` | **`COMPILERS`** *(conflated!)* | 2 docs / 725 pass. | **0 src / 0 pass. (ABSENT)** |
| 7 | `Mathematics for ML` | **`Mathematics for Computing`** *(diverges)* | `math` | `MATH` | 2 docs / 1,213 pass. | 11 src* / 6,857 pass.* (`4,210` staged, `2,647` quar.) |
| 8 | `Probability & Statistics` | `Probability & Statistics` | `prob` | `PROB_STATS` | 2 docs / 1,058 pass. | 7 src* / 1,821 pass.* (`418` staged, `1,403` quar.) |
| 9 | `Information Security` | `Information Security` | `sec` | `SECURITY` | 4 docs / 868 pass. | **0 src / 0 pass. (ABSENT)** |
| 10 | `AI & Machine Learning` | `AI & Machine Learning` | `ai` | `ML_AI` | 24 docs / 1,985 pass. | 18 src* / 3,973 pass.* (`467` staged, `3,506` quar.) |
| 11 | `Software Engineering` | `Software Engineering` | `se` | `SWE` | 3 docs / 887 pass. | 4 src / 1,379 pass. (`1,379` staged, `0` quar.) |
| 12 | `Computer Architecture` | `Computer Architecture` | `coa` | `ARCH` | 2 docs / 950 pass. | 6 src / 754 pass. (`445` staged, `309` quar.) |
| — | *(No canonical slot)* `Distributed Systems` | *Unmapped* | *Unmapped* (`"unknown"`) | *Unmapped* | — | **3 src / 1,607 pass.** (`1,607` staged, `0` quar.) |
| **Total** | **12 Canonical (+1 unmapped)** | **12 Academic** | **12 Keys** | **11 CS + `PHYSICS_EE`** | **68 OA docs / 11,768 pass.** | **80 src / 23,352 pass. (`13,504` staged, `9,848` quar.)** |

*\*Aggregated across unapproved `PROPOSED_ALIAS` labels; counts with proposed aliases remain unapproved pending Decision B sign-off.*

---

## 2. Explicit Accounting of the `20` V5 Raw Release Labels (`DOMAIN_MAP`)

From `docs/releases/v5/provenance_v5.json`: **5 EXACT_MATCH** (`approved: true`), **14 PROPOSED_ALIAS** (`approved: false`), **1 NO_CANONICAL_DOMAIN** (`approved: false`). Note on **"18 domains"**: `12` canonical + `6` AI/ML subdomains (`AI`, `ML`, `DL`, `NLP`, `IR`, `CV`) = `18`; or `20` V5 raw labels − `2` lowercase day-01 duplicates (`algorithms`, `data_structures`) = `18` (`DOMAIN_NORMALIZATION_SPEC.md` §2.2).

| # | V5 Raw Release Label | Proposed Canonical Target | Map Status | Approved | Sources | Passages | Staged | Quarantined | Kùzu Concepts | JSONL Concepts (Source-Backed) |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | `Computer Architecture` | `Computer Architecture` | `EXACT_MATCH` | `true` | 6 | 754 | 445 | 309 | 1,262 | 2,010 (0) |
| 2 | `Computer Networks` | `Computer Networks` | `EXACT_MATCH` | `true` | 8 | 2,427 | 2,427 | 0 | 4,135 | 4,777 (0) |
| 3 | `Database Systems` | `Database Systems` | `EXACT_MATCH` | `true` | 7 | 538 | 354 | 184 | 1,189 | 1,652 (0) |
| 4 | `Operating Systems` | `Operating Systems` | `EXACT_MATCH` | `true` | 4 | 1,811 | 1,707 | 104 | 271 | 3,481 (0) |
| 5 | `Software Engineering` | `Software Engineering` | `EXACT_MATCH` | `true` | 4 | 1,379 | 1,379 | 0 | 2,570 | 2,573 (0) |
| 6 | `Artificial Intelligence` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 2 | 265 | **0** | 265 | **0** | 975 (0) |
| 7 | `Computer Vision` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 5 | 558 | 124 | 434 | 250 | 1,969 (0) |
| 8 | `Deep Learning` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 2 | 148 | 53 | 95 | 67 | 594 (0) |
| 9 | `Information Retrieval` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 4 | 789 | 162 | 627 | 358 | 2,058 (0) |
| 10 | `Machine Learning` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 3 | 2,085 | **0** | 2,085 | **0** | 6,152 (0) |
| 11 | `Natural Language Processing` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 2 | 128 | 128 | 0 | 299 | 459 (0) |
| 12 | `DSA_Discrete_Mathematics` | `Data Structures & Algorithms` | `PROPOSED_ALIAS` | `false` | 10 | 531 | 490 | 41 | 1,371 | 1,709 (1,709) |
| 13 | `algorithms` | `Data Structures & Algorithms` | `PROPOSED_ALIAS` | `false` | 1 | 1,116 | **0** | 1,116 | **0** | 3,558 (3,558) |
| 14 | `data_structures` | `Data Structures & Algorithms` | `PROPOSED_ALIAS` | `false` | 1 | 538 | **0** | 538 | **0** | 1,282 (1,282) |
| 15 | `Linear Algebra` | `Mathematics for ML` | `PROPOSED_ALIAS` | `false` | 4 | 1,676 | 232 | 1,444 | 602 | 2,883 (0) |
| 16 | `Optimization` | `Mathematics for ML` | `PROPOSED_ALIAS` | `false` | 4 | 1,383 | 183 | 1,200 | 544 | 2,655 (0) |
| 17 | `discrete_mathematics` | `Mathematics for ML` | `PROPOSED_ALIAS` | `false` | 3 | 3,798 | 3,795 | 3 | 4,937 | 6,325 (6,325) |
| 18 | `Probability` | `Probability & Statistics` | `PROPOSED_ALIAS` | `false` | 3 | 226 | 226 | 0 | 669 | 730 (0) |
| 19 | `Statistics` | `Probability & Statistics` | `PROPOSED_ALIAS` | `false` | 4 | 1,595 | 192 | 1,403 | 491 | 2,208 (0) |
| 20 | `Distributed Systems` | `null` (NO MAPPING) | `NO_CANONICAL_DOMAIN` | `false` | 3 | 1,607 | 1,607 | 0 | 3,972 | 3,792 (0) |
| **Sum** | **20 V5 Labels** | | | **5T / 15F** | **80** | **23,352** | **13,504** | **9,848** | **22,987** | **51,842 (12,874)** |

---

## 3. Specific Gaps Requiring Explicit Decision B Sign-Off

### 3.1 `Distributed Systems` (`1,607` Staged Passages, `0` Quarantined)
- **Sources:** `ASPNES-DISTRIBUTED-SYSTEMS-2020` (1,138 staged, `CC-BY-SA-4.0`), `HIRVONEN-SUOMELA-DA2020-2025` (382 staged, `CC-BY-4.0`), `LIPICS-DISC-2025-6` (87 staged, `CC-BY-4.0`). All 3 missing `document_id`, `title`, `author`, `source_url`.
- **Boundary Inconsistency:** `LIPICS-DISC-2025-38` (`79` staged) and `4` `LIPICS-OPODIS-*` papers (`323` staged) carry raw domain `Computer Networks` despite being distributed-computing venues.
- **Unapproved Alternatives:** (1) Promote `Distributed Systems` as a 13th canonical domain; (2) Map uniformly or per-source to `Computer Networks` / `Operating Systems` / `Data Structures & Algorithms`; or (3) Isolate as `OUT_OF_CANONICAL_SCOPE` (exclude from 12-domain coverage claims).

### 3.2 Three Absent Canonical Domains (`0` V5 Passages, `0` Kùzu Concepts, `0` JSONL Concepts)
- **`Compiler Design` (`Compilers & Languages`):** `0` V5 passages, `3` D10 36Q items, `3` D14 V3 OA sources (`gnu_bison_manual`, `llvm_langref`, `nystrom_crafting_interpreters` — `1,478` D14 passages).
- **`Automata Theory` (`Automata & Computation`):** `0` V5 passages, `3` D10 36Q items, `2` D14 V3 OA sources (`maheshwari_smid_toc`, `critchlow_eck_foundations` — `725` D14 passages). Note: `evidence_selection.py:102-103` currently conflates Automata into `DOMAIN_COMPILERS`.
- **`Information Security`:** `0` V5 passages, `3` D10 36Q items, `4` D14 V3 OA sources (`rosulek_joy_of_cryptography`, `ietf_rfc8446_tls13`, `ietf_rfc8017_rsa`, `nist_fips197_aes` — `868` D14 passages).

### 3.3 Four Zero-Staged V5 Domains (`0` Dev-Staged Passages, `0` Kùzu Nodes)
| Raw Label | Total Passages | Quarantined | Staged | Kùzu Nodes | Blocking Source(s) (`FIX01F_SOURCE_RIGHTS_HOLD`) |
|---|---:|---:|---:|---:|---|
| `algorithms` | 1,116 | 1,116 | **0** | **0** | `ERICKSON-ALGORITHMS` (`MATERIAL_OR_EDITION_REVIEW`) |
| `data_structures` | 538 | 538 | **0** | **0** | `ODS-PSEUDOCODE` (`MATERIAL_OR_EDITION_REVIEW`) |
| `Machine Learning` | 2,085 | 2,085 | **0** | **0** | `SPRINGER-METALEARNING` (1,073), `SPRINGER-AUTOML-2019` (660), `SPRINGER-AUTOML-SURVEY-2024` (352) (`UNRESOLVED_SOURCE_SCOPE`) |
| `Artificial Intelligence` | 265 | 265 | **0** | **0** | `SPRINGER-INVERSE-RL-SURVEY` (157), `SPRINGER-DISTRIBUTED-DRL-SURVEY` (108) (`UNRESOLVED_SOURCE_SCOPE`) |

---

## 4. Silent Fallback & Code Sync Targets (Post-Approval Only)

Batch 1 already removed silent `"AI & Machine Learning"` / `"ai"` fallbacks in `archipelago/corpus/pipeline.py:89`, `host_inference/hostapp/routes/candidate_corpus.py:17-27`, and `host_inference/hostapp/routes/library.py`. Remaining unedited targets awaiting Decision B sign-off:
1. `host_inference/ui/js/04-start-new-chat.js:240` (`getCategory()` still executes silent `return 'ai';` fallback).
2. `host_inference/ui/library.html:713,924-925` (`'Computer Science'` / ad-hoc fallbacks) and `fragments/chat-operations.html:121-145` (hardcoded `All Domains (12)`).
3. `host_inference/engine/evidence_selection.py:95-111` (separating `DOMAIN_AUTOMATA` from `DOMAIN_COMPILERS` and mapping all approved V5 aliases) and `suggestions.py:44-205`.
4. `host_inference/hostapp/routes/graph.py:36-59` (replace 9-label `_DOMAIN_RULES` + `"General Computer Science"` fallback) and `library.py` (`domains_summary` explicit `"unknown"` bucket).
5. `archipelago/release/provenance.py::DOMAIN_MAP` (`approved: false` -> `true` ONLY for owner-approved aliases/labels).
