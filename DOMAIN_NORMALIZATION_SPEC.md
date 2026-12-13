# Domain Normalization Specification (`DOMAIN_NORMALIZATION_SPEC.md`)

- **Version:** `1.0-PROPOSAL`
- **Status:** Proposal for author decision (proposed aliases and `Distributed Systems` disposition are NOT approved)
- **Primary Evidence Sources:**
  - `docs/releases/v5/provenance_v5.json` (`release_id`: `460654496f423d88`, `policy_version`: `FIX01H_V1`, `frozen_corpus_passages`: `23,352`)
  - `archipelago/release/provenance.py` (`DOMAIN_MAP`, `domain_identity`, `build_provenance`)
  - `archipelago/corpus/catalog_types.py` (`CANONICAL_DOMAINS`)
  - `okf/graph/d14_schema.py` (`ACADEMIC_DOMAINS`, `FALLBACK_DOMAIN_CS`, `FALLBACK_DOMAIN_SCI`)
  - `docs/releases/v5/source_passage_reconciliation.json`
  - `/home/pratay-karali/archipelago_phase1_phase2_audit_20261207/SOURCE_MASTER_REGISTRY.csv`
  - `host_inference/hostapp/routes/library.py` and `archipelago/corpus/pipeline.py`

---

## 1. Purpose and Scope

This specification reconciles every domain taxonomy currently active across the Archipelago corpus pipeline, V5 release artifacts, knowledge graph, retrieval/evidence selection, and web UI. It preserves exact V5 release labels and passage/source counts, keeps all unapproved mappings explicitly marked `approved: false`, surfaces the `Distributed Systems` gap without silent reassignment, and tracks Batch 1 fallback removals alongside remaining Batch 2 normalization targets.

---

## 2. Coexistence of Domain Taxonomies

Five distinct domain schemes or counts exist in the codebase and release artifacts. Never blur **12**, **18**, and **20**; they measure different sets.

| # | Scheme | Location | Count | Labels / Composition |
|---|---|---|---|---|
| 1 | `CANONICAL_DOMAINS` (Corpus canonical) | `archipelago/corpus/catalog_types.py:14-27` | 12 | `Operating Systems`, `Database Systems`, `Data Structures & Algorithms`, `Computer Networks`, `Compiler Design`, `Automata Theory`, `Mathematics for ML`, `Probability & Statistics`, `Information Security`, `AI & Machine Learning`, `Software Engineering`, `Computer Architecture` |
| 2 | `ACADEMIC_DOMAINS` (Graph & UI canonical) | `okf/graph/d14_schema.py:57-70` (mirrored in `host_inference/hostapp/routes/library.py:70-83`, `host_inference/engine/suggestions.py:44-187`, `host_inference/ui/js/04-start-new-chat.js:180-193`) | 12 | Matches 9 of 12 `CANONICAL_DOMAINS`; differs on 3 labels (see Section 2.1) |
| 3 | V5 release raw `domain` labels | `docs/releases/v5/provenance_v5.json`, `archipelago/release/provenance.py:39-155` | 20 | 5 exact canonical matches + 14 unapproved sub-labels/legacy labels + 1 unmapped label (`Distributed Systems`); 3 canonical domains absent (0 passages) |
| 4 | Runtime `okf_graph_v2_d14.json` labels | `okf/graph/d14_schema.py:57-73`, `host_inference/fixtures/okf_graph_v2_d14.json` | 14 | 12 `ACADEMIC_DOMAINS` + `General Computer Science` (`FALLBACK_DOMAIN_CS`) + `Natural Sciences` (`FALLBACK_DOMAIN_SCI`) |
| 5 | Ad-hoc runtime graph / evidence / V4.3 subsets | `host_inference/hostapp/routes/graph.py:36-59`, `host_inference/engine/evidence_selection.py:81-111`, `host_inference/hostapp/routes/candidate_corpus.py:10-16` | 9+1 / 12 / 5 | `graph.py`: 9 rules + `General Computer Science`; `evidence_selection.py`: 12 coarse tags (folds Automata into `COMPILERS` and adds `PHYSICS_EE`); `candidate_corpus.py`: 5 V4.3 keys + dynamic slugs |

### 2.1 The Three Label Divergences Between `CANONICAL_DOMAINS` and `ACADEMIC_DOMAINS`

Nine domain strings match verbatim between `archipelago/corpus/catalog_types.py::CANONICAL_DOMAINS` and `okf/graph/d14_schema.py::ACADEMIC_DOMAINS`. Three differ:

| `CANONICAL_DOMAINS` (`catalog_types.py`) | `ACADEMIC_DOMAINS` (`d14_schema.py` / `library.py` / `suggestions.py` / UI) |
|---|---|
| `Compiler Design` | `Compilers & Languages` |
| `Automata Theory` | `Automata & Computation` |
| `Mathematics for ML` | `Mathematics for Computing` |

Batch 2 normalization must choose one canonical string per domain (or enforce bidirectional canonical aliasing in one shared registry) so corpus manifests and graph/UI filters never disagree on string equality.

### 2.2 Reconciling the User's "All 18 Domains" Reference

The codebase has **12** canonical curriculum domains and **20** distinct raw V5 release labels. Neither equals 18 directly. Two exact arithmetic reconciliations explain how "18 domains" arises without conflating 12, 18, and 20:

1. **12 canonical + 6 CS/ML subdomains = 18:** The 12 canonical domains plus the 6 separate AI/ML subdomain labels present in V5 (`Artificial Intelligence`, `Machine Learning`, `Deep Learning`, `Natural Language Processing`, `Information Retrieval`, `Computer Vision`) yield 18 conceptual labels when the 6 AI/ML sub-labels are counted alongside the 12 curriculum domains.
2. **17 non-zero ingested sub-labels (excluding 3 absent canonical domains) + 1 = 18 (or 17 vs 20):** Three canonical domains (`Automata Theory`, `Compiler Design`, `Information Security`) have 0 passages in V5. In V5 `provenance_v5.json`, all **20** raw labels in `by_release_label` have non-zero ingested passages (covering 9 canonical domains + `Distributed Systems`). If the 3 day-01 / dual-curriculum legacy labels (`algorithms`, `data_structures`, `discrete_mathematics` or `DSA_Discrete_Mathematics`) are collapsed or excluded alongside the 3 absent canonical domains, 17–18 distinct non-zero labels remain depending on whether `Distributed Systems` is counted.

**Rule:** Reports must always state the exact scheme (`12 canonical`, `14 runtime graph`, `20 V5 raw release labels`, or `9 covered canonical + 3 absent + 1 unmapped`) and never silently equate 12, 18, and 20.

---

## 3. Full V5 20-to-12 Domain Mapping Table (`provenance.py::DOMAIN_MAP`)

Counts below are verified from `docs/releases/v5/provenance_v5.json` (`totals`: `23,352` ingested passages across `80` sources; `13,504` development-staged across `61` sources; `9,848` quarantined across `20` sources with any hold / `19` fully quarantined sources; `0` unjoined passages; `0` evidence-qualified; `0` serving-eligible).

| # | Release Label (`cumulative_passages.jsonl`) | Proposed Canonical Domain (`CANONICAL_DOMAINS`) | Mapping Status | Approved | Ingested Sources | Ingested Passages | Dev-Staged Passages | Quarantined Passages | Rationale (`DOMAIN_MAP`) |
|---:|---|---|---|---:|---:|---:|---:|---:|---|
| 1 | `Computer Architecture` | `Computer Architecture` | `EXACT_MATCH` | `true` | 6 | 754 | 445 | 309 | label equals the canonical name |
| 2 | `Computer Networks` | `Computer Networks` | `EXACT_MATCH` | `true` | 8 | 2,427 | 2,427 | 0 | label equals the canonical name |
| 3 | `Database Systems` | `Database Systems` | `EXACT_MATCH` | `true` | 7 | 538 | 354 | 184 | label equals the canonical name |
| 4 | `Operating Systems` | `Operating Systems` | `EXACT_MATCH` | `true` | 4 | 1,811 | 1,707 | 104 | label equals the canonical name |
| 5 | `Software Engineering` | `Software Engineering` | `EXACT_MATCH` | `true` | 4 | 1,379 | 1,379 | 0 | label equals the canonical name |
| 6 | `Artificial Intelligence` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 2 | 265 | 0 | 265 | AI is the head of the canonical domain |
| 7 | `Computer Vision` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 5 | 558 | 124 | 434 | CV is a canonical AI & ML subdomain |
| 8 | `Deep Learning` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 2 | 148 | 53 | 95 | DL is a canonical AI & ML subdomain |
| 9 | `Information Retrieval` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 4 | 789 | 162 | 627 | IR is a canonical AI & ML subdomain |
| 10 | `Machine Learning` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 3 | 2,085 | 0 | 2,085 | ML is a canonical AI & ML subdomain |
| 11 | `Natural Language Processing` | `AI & Machine Learning` | `PROPOSED_ALIAS` | `false` | 2 | 128 | 128 | 0 | NLP is a canonical AI & ML subdomain |
| 12 | `DSA_Discrete_Mathematics` | `Data Structures & Algorithms` | `PROPOSED_ALIAS` | `false` | 10 | 531 | 490 | 41 | label names two curricula at once; mapped to DSA because that is where its sources sit |
| 13 | `algorithms` | `Data Structures & Algorithms` | `PROPOSED_ALIAS` | `false` | 1 | 1,116 | 0 | 1,116 | algorithms is the day-01 base label for the DSA curriculum domain |
| 14 | `data_structures` | `Data Structures & Algorithms` | `PROPOSED_ALIAS` | `false` | 1 | 538 | 0 | 538 | data_structures is the day-01 base label for the DSA curriculum domain |
| 15 | `Linear Algebra` | `Mathematics for ML` | `PROPOSED_ALIAS` | `false` | 4 | 1,676 | 232 | 1,444 | linear algebra is a Mathematics for ML topic |
| 16 | `Optimization` | `Mathematics for ML` | `PROPOSED_ALIAS` | `false` | 4 | 1,383 | 183 | 1,200 | optimization is a Mathematics for ML topic |
| 17 | `discrete_mathematics` | `Mathematics for ML` | `PROPOSED_ALIAS` | `false` | 3 | 3,798 | 3,795 | 3 | discrete maths is taught inside Mathematics for ML in the canonical scheme |
| 18 | `Probability` | `Probability & Statistics` | `PROPOSED_ALIAS` | `false` | 3 | 226 | 226 | 0 | probability is half of the canonical domain |
| 19 | `Statistics` | `Probability & Statistics` | `PROPOSED_ALIAS` | `false` | 4 | 1,595 | 192 | 1,403 | statistics is half of the canonical domain |
| 20 | `Distributed Systems` | `null` (none) | `NO_CANONICAL_DOMAIN` | `false` | 3 | 1,607 | 1,607 | 0 | no canonical curriculum domain covers distributed systems; the mapping cannot be inferred |
| **Total** | **20 release labels** | **9 mapped canonical + 1 null** | **5 exact / 14 proposed / 1 unmapped** | **5 true / 15 false** | **80** | **23,352** | **13,504** | **9,848** | `provenance.py` (`silent_fallback: none`) |

---

## 4. `Distributed Systems` Investigation

### 4.1 Exact V5 Sources and Counts

`Distributed Systems` accounts for **3 ingested sources** and **1,607 ingested passages**, all **1,607 development-staged** (`CONDITIONAL_TEXT_SCOPE_REVIEW`), **0 quarantined**, **0 evidence-qualified**, and **0 serving-eligible** (`production_authorized=false; PROHIBITED_BY_CAMPAIGN_POLICY`).

Every record below is verified against `/home/pratay-karali/archipelago_phase1_phase2_audit_20261207/SOURCE_MASTER_REGISTRY.csv` and `docs/releases/v5/source_passage_reconciliation.json`:

| `source_id` | File Path | SHA-256 | Source Type | License | Attribution Metadata in Registry | Ingestion Status | Passages | Staged | Quarantined | `document_id` Status |
|---|---|---|---|---|---|---|---:|---:|---:|---|
| `ASPNES-DISTRIBUTED-SYSTEMS-2020` | `sigir2027_verified_v5/documents/books/ASPNES-DISTRIBUTED-SYSTEMS-2020.pdf` | `dcff0c1b18677ea3f22b410220d40aeec9145fe74f9d51049011c9a0952fb754` | `books` | `CC-BY-SA-4.0` (`https://creativecommons.org/licenses/by-sa/4.0/`) | `MISSING(title,author,source_url)` (`title=MISSING`, `author_or_org=MISSING`, `acquisition_provenance=MISSING`, `publication_year=UNVERIFIED`) | `INGESTED_AND_DECLARED` | 1,138 | 1,138 | 0 | `missing_doc_id` (1,138) |
| `HIRVONEN-SUOMELA-DA2020-2025` | `sigir2027_verified_v5/documents/books/HIRVONEN-SUOMELA-DA2020-2025.pdf` | `69a5174523b23e045d59577406f724aba267f41f71a3cca7e59cbde30e1777fc` | `books` | `CC-BY-4.0` (`https://creativecommons.org/licenses/by/4.0/`) | `MISSING(title,author,source_url)` (`title=MISSING`, `author_or_org=MISSING`, `acquisition_provenance=MISSING`, `publication_year=UNVERIFIED`) | `INGESTED_AND_DECLARED` | 382 | 382 | 0 | `missing_doc_id` (382) |
| `LIPICS-DISC-2025-6` | `sigir2027_verified_v5/documents/papers/LIPICS-DISC-2025-6.pdf` | `c46d89a3a30385c34c68b82814af97fabf255844729555fba05fa411cc8783dc` | `papers` | `CC-BY-4.0` (`https://creativecommons.org/licenses/by/4.0/`) | `MISSING(title,author,source_url)` (`title=MISSING`, `author_or_org=MISSING`, `acquisition_provenance=MISSING`, `publication_year=UNVERIFIED`) | `INGESTED_AND_DECLARED` | 87 | 87 | 0 | `missing_doc_id` (87) |
| **Total** | **3 files** | — | **2 books, 1 paper** | **1 CC-BY-SA-4.0, 2 CC-BY-4.0** | **All 3 missing title, author, source_url** | **All 3 `INGESTED_AND_DECLARED`** | **1,607** | **1,607** | **0** | **1,607 missing `document_id`** |

**Adjacent label boundary note:** Another DISC paper in `SOURCE_MASTER_REGISTRY.csv`, `LIPICS-DISC-2025-38` (`79` passages, `INGESTED_UNMANIFESTED`, `CC-BY-4.0`, `sha256: 53982a786a9ec8cc511a3b0eec51e136dc136f8a929f7856c0752825a3508f55`), carries `domain = Computer Networks`, as do four `LIPICS-OPODIS-*` papers (`LIPICS-OPODIS-2024-38`, `LIPICS-OPODIS-2025-20`, `LIPICS-OPODIS-2025-28`, `LIPICS-OPODIS-2025-31`). Thus conference-level labeling of distributed computing papers in V5 was split inconsistently between `Distributed Systems` and `Computer Networks`.

### 4.2 Why `Distributed Systems` Has No Canonical Domain

Both `CANONICAL_DOMAINS` (`archipelago/corpus/catalog_types.py`) and `ACADEMIC_DOMAINS` (`okf/graph/d14_schema.py`) define a fixed 12-subject CS/AI undergraduate curriculum that contains `Operating Systems` and `Computer Networks`, but no `Distributed Systems` domain. Because distributed systems spans networking, operating systems concurrency, and distributed algorithms, `archipelago/release/provenance.py` marks `Distributed Systems` as `NO_CANONICAL_DOMAIN` (`canonical_domain: None`, `approved: false`) rather than inferring a silent reassignment.

### 4.3 Decision Options for Author Selection (Unranked — Do Not Silently Reassign)

1. **Option 1 — Add a 13th canonical domain (`Distributed Systems`):**
   - Add `"Distributed Systems"` to `CANONICAL_DOMAINS`, `ACADEMIC_DOMAINS`, `evidence_selection.py::CANONICAL_DOMAIN_MAP`, `suggestions.py::_KNOWLEDGE_AREA_SPECS`, and UI domain drawers/filters.
   - Preserves all 1,607 staged passages under their original domain identity without splitting books or reassigning conference venues, while changing the project's 12-domain contract to 13 domains.
2. **Option 2 — Map to `Computer Networks` or `Operating Systems` (uniformly or per source):**
   - Assign `Distributed Systems` (or split the 3 sources individually after reading their contents/bibliographic metadata) into existing canonical domains—for example `Computer Networks` (matching the V5 labeling of `LIPICS-DISC-2025-38` and `LIPICS-OPODIS-*`) or `Operating Systems` (for concurrency/systems abstractions).
   - Preserves the 12-domain ceiling, but requires an explicit author ruling on whether `ASPNES-DISTRIBUTED-SYSTEMS-2020`, `HIRVONEN-SUOMELA-DA2020-2025`, and `LIPICS-DISC-2025-6` map uniformly or split across `Computer Networks` / `Operating Systems` / `Data Structures & Algorithms`.
3. **Option 3 — Isolate as out-of-canonical-scope (`OUT_OF_CANONICAL_SCOPE`):**
   - Keep `Distributed Systems` mapped to `canonical_domain: null` (`OUT_OF_CANONICAL_SCOPE`) in V5 provenance and exclude its 1,607 passages from 12-domain curriculum coverage tables and domain-filtered retrieval/UI, surfacing it separately as supplementary/unmapped material until curriculum expansion is approved.
   - Preserves strict 12-domain accounting and avoids forcing a semantic merger, while excluding 1,607 staged passages from canonical-domain metrics.

---

## 5. Absent Canonical Domains in V5

Three domains in `CANONICAL_DOMAINS` have **0 ingested sources** and **0 ingested passages** in V5 (`provenance_v5.json::domain_identity.canonical_domains_with_no_release_label`):

| Canonical Domain (`CANONICAL_DOMAINS`) | `ACADEMIC_DOMAINS` Label | V5 Ingested Sources | V5 Ingested Passages | D14.1 (`corpus_v3_d14`) Spec Status |
|---|---|---:|---:|---|
| `Automata Theory` | `Automata & Computation` | 0 | 0 | Has OA specs in `archipelago/corpus/oa_sources_systems.py` (`maheshwari_smid_toc`, `critchlow_eck_foundations`) |
| `Compiler Design` | `Compilers & Languages` | 0 | 0 | Has OA specs in `archipelago/corpus/oa_sources_systems.py` (`gnu_bison_manual`, `llvm_langref`, `nystrom_crafting_interpreters`) |
| `Information Security` | `Information Security` | 0 | 0 | Has OA specs in `archipelago/corpus/oa_sources_theory_se.py` (`rosulek_joy_of_cryptography`, `ietf_rfc8446_tls13`, `ietf_rfc8017_rsa`, `nist_fips197_aes`) |

---

## 6. Silent `"AI & Machine Learning"` Fallback Audit

### 6.1 Batch 1 Removals (Observed in Current Workspace)

| File & Location | Previous Silent Fallback | Current Observed Behavior | Status |
|---|---|---|---|
| `archipelago/corpus/pipeline.py:89` (`_load_parent_baseline`) | Defaulted unmapped `doc_id` to `"AI & Machine Learning"` | `domain = doc_to_domain.get(doc_id, "UNKNOWN")` | Removed |
| `host_inference/hostapp/routes/candidate_corpus.py:17-27` (`_domain_key`) | Hard-indexed / defaulted unknown domains to `"ai"` | Returns deterministic normalized slug or `"other"` | Removed |
| `host_inference/hostapp/routes/library.py:186` (`_catalog_document_domain`) | Returned `"ai"` when no keyword matched | `return "unknown"` | Removed |
| `host_inference/hostapp/routes/library.py:427` (Pearson entries in `catalog_all`) | Defaulted `_DOMAIN_LABELS.get(dom_key, ...)` to `"AI & Machine Learning"` | `"dom_label": _DOMAIN_LABELS.get(dom_key, "UNKNOWN")` | Removed |
| `host_inference/hostapp/routes/library.py:476` (HF paths in `catalog_all`) | Defaulted `_DOMAIN_LABELS.get(dom_key, ...)` to `"AI & Machine Learning"` | `"dom_label": _DOMAIN_LABELS.get(dom_key, "UNKNOWN")` | Removed |
| `host_inference/hostapp/routes/library.py:524` (`corpus_v3_d14_oa` in `catalog_all`) | Defaulted `_DOMAIN_LABELS.get(dom_key, ...)` to `"AI & Machine Learning"` | **Still `"dom_label": _DOMAIN_LABELS.get(dom_key, "AI & Machine Learning")`** | **Remaining (Batch 2)** |
| `host_inference/hostapp/routes/library.py:554` (`excluded_commercial_metadata_only` in `catalog_all`) | Defaulted `_DOMAIN_LABELS.get(dom_key, ...)` to `"AI & Machine Learning"` | **Still `"dom_label": _DOMAIN_LABELS.get(dom_key, "AI & Machine Learning")`** | **Remaining (Batch 2)** |

### 6.2 Remaining Batch 2 Normalization Targets (UI, Search/Retrieval, Graph, Eval/Reporting)

1. **Routes / Catalog (`host_inference/hostapp/routes/`):**
   - `library.py:524` and `library.py:554`: replace the two remaining `_DOMAIN_LABELS.get(dom_key, "AI & Machine Learning")` fallbacks with `"UNKNOWN"`.
   - `library.py:70-83` (`CANONICAL_DOMAINS`) and `library.py:99-186` (`_catalog_document_domain`): reconcile the 3 `ACADEMIC_DOMAINS` label differences (`Compilers & Languages`, `Automata & Computation`, `Mathematics for Computing`) with `catalog_types.CANONICAL_DOMAINS`, add explicit coverage for V5 release labels (`Linear Algebra`, `Optimization`, `Probability`, `Statistics`, `DSA_Discrete_Mathematics`, `discrete_mathematics`, `algorithms`, `data_structures`, `Deep Learning`, `Computer Vision`, `Information Retrieval`, `Natural Language Processing`, and post-decision `Distributed Systems`), and surface `"unknown"` in `domains_summary` (lines 591-599) instead of dropping unknown counts silently.
   - `candidate_corpus.py:10-27` (`DOMAIN_KEYS`): expand beyond the 5 V4.3 domains using the shared canonical domain table.

2. **UI (`host_inference/ui/`):**
   - `host_inference/ui/js/04-start-new-chat.js:240` (`getCategory`): **active silent `"ai"` fallback** (`return 'ai';`) for unmatched `docId` / `titleOrDomain`; replace with `'unknown'` and align `DOM_SECTIONS` (lines 180-193) with canonical labels.
   - `host_inference/ui/fragments/chat-operations.html:121-145`: hardcodes `"All Domains (12)"` and 6 quick-filter buttons (`ai`, `os`, `dbms`, `dsa`, `net`, `math`); update dynamically if a 13th domain is adopted or to render an `"Unknown"` bucket when unmapped documents exist.
   - `host_inference/ui/library.html:713` and `924-925`: falls back to `'Computer Science'` when `b.domain` is missing and uses ad-hoc fallback strings `'AI & ML'` / `'Transformers'`.
   - `host_inference/ui/academic_graph.html:242-264` (`populateDomainOptions`): currently mirrors raw `_DOMAIN_RULES` strings returned by `/api/graph/page` rather than canonical curriculum domains.

3. **Search & Evidence Selection (`host_inference/engine/`):**
   - `evidence_selection.py:95-111` (`CANONICAL_DOMAIN_MAP`) & `450-476` (`infer_doc_domains`):
     - Currently collapses `"automata theory"` and `"automata & computation"` into `DOMAIN_COMPILERS` (`"COMPILERS"`), conflating two separate canonical domains.
     - Lacks mappings for 15 of the 20 V5 release labels (`Artificial Intelligence`, `Computer Vision`, `Deep Learning`, `Information Retrieval`, `Machine Learning`, `Natural Language Processing`, `DSA_Discrete_Mathematics`, `algorithms`, `data_structures`, `discrete_mathematics`, `Linear Algebra`, `Optimization`, `Probability`, `Statistics`, and `Distributed Systems`), causing `infer_doc_domains` to fall through `explicit_domain` to filename/text regex heuristics.
   - `suggestions.py:44-205` (`_KNOWLEDGE_AREA_SPECS`, `_DOMAIN_LABEL_TO_KEY`): uses `ACADEMIC_DOMAINS` labels for 3 domains and lacks mappings for most V5 sub-labels (including `Deep Learning`, `Computer Vision`, `Information Retrieval`, `Natural Language Processing`, `Optimization`, `Probability`, `Statistics`, `DSA_Discrete_Mathematics`, `algorithms`, `data_structures`, `discrete_mathematics`, `Distributed Systems`).

4. **Knowledge Graph (`host_inference/hostapp/routes/graph.py`, `okf/graph/d14_schema.py`, `host_inference/fixtures/okf_graph_v2_d14.json`):**
   - `graph.py:36-59` (`_DOMAIN_RULES` & `_infer_domain`): uses an independent 9-label taxonomy (`LLMs & Alignment`, `Retrieval & RAG`, `Machine Learning & AI`, `Algorithms & Data Structures`, `Compilers & Languages`, etc.) and falls back to `"General Computer Science"` instead of canonical domain keys.
   - `d14_schema.py:57-73` & `okf_graph_v2_d14.json`: normalize node `domain` values and reconcile `ACADEMIC_DOMAINS` + `General Computer Science` / `Natural Sciences` against the single canonical domain table.

5. **Release Provenance & Reporting / Eval (`archipelago/release/provenance.py`, `archipelago/corpus/reports.py`):**
   - Ratify or revise the 14 `PROPOSED_ALIAS` entries (`approved: false`) in `provenance.py::DOMAIN_MAP`.
   - Implement the author's chosen option (Option 1, 2, or 3 in Section 4.3) for `Distributed Systems` across `provenance.py`, `catalog_types.py`, and corpus coverage/eval reporting.
   - Add a single shared canonical normalizer module consumed by corpus ingestion, release provenance, retrieval/evidence gating, graph routes, and UI/eval scripts so no component maintains a diverging regex or silent fallback.
