# OKF-to-V5 Kùzu Compatibility Report

**Evidence sources:**
- [okf_kuzu_compatibility.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/okf_kuzu_compatibility.json)
- [d14_schema.py](file:///home/pratay-karali/Desktop/archipelago/okf/graph/d14_schema.py)
- V5 Kùzu baseline counts (22,987 `CandidateConcept` nodes, 78,828 `CandidatePair` edges) and V5 `cumulative_passages.jsonl` (80 ingested sources out of 105 declared manifest PDFs).

**Verdict:** Do **not** merge `okf_graph.json` (`graph_v1_okf610`) or `okf_graph_v2_d14.json` (`graph_v2_d14`) into V5 Kùzu. Keep both OKF files isolated as legacy fixture lineage. While 26 of OKF's document references appear in V5's 105 declared manifest PDFs, **0 of 64 (v1) / 130 (v2) document references appear in V5's 80 ingested sources** (`doc_refs_in_v5_ingested_80 = 0`), leaving OKF edges with zero V5 passage backing.

---

## 1. Corpus & Graph Inventory Comparison

| Metric | OKF v1 (`okf_graph.json`) | OKF v2_d14 (`okf_graph_v2_d14.json`) | V5 Kùzu / `cumulative_passages.jsonl` |
| :--- | :--- | :--- | :--- |
| Fixture / Target Path | `host_inference/fixtures/okf_graph.json` | `host_inference/fixtures/okf_graph_v2_d14.json` | V5 Kùzu + `cumulative_passages.jsonl` |
| Schema ID / Version | `graph_v1_okf610` (SHA-256: `9818ac0e...8bae42f76`) | `graph_v2_d14` (`2.0.0-d14`) | V5 Kùzu (`CandidateConcept` / `CandidatePair`) |
| Node Count | 610 (610 distinct lowercased labels) | 631 (631 distinct lowercased labels) | 22,987 `CandidateConcept` (22,767 distinct lowercased names) |
| Edge Count | 1,988 | 1,943 | 78,828 `CandidatePair` |
| Node Domains | `UNKNOWN`: 610 (100%) | 14 domain labels (12 `ACADEMIC_DOMAINS` + 2 fallbacks) | Not mapped via D14 domain taxonomy |
| Edge Relation Types | 13 mixed-case raw strings (incl. 891 `co_mention`) | 6 canonical uppercase types (`RELATED_TO`: 921) | `CandidatePair` (unpromoted candidate pairs) |
| Edge Review Status | `UNSPECIFIED`: 1,988 (100%) | `PENDING_REVIEW`: 1,943 (100%) | N/A (V5 candidate stage) |
| Evidence Field Coverage | 1,890 with evidence field; 0 inherited-only | 1,852 with evidence field; 91 inherited-marker-only | Backed by 80 ingested sources in `cumulative_passages.jsonl` |
| Distinct `doc_refs` | 64 | 130 | 80 ingested sources / 105 declared manifest PDFs |
| Lowercased Concept Overlap w/ V5 Kùzu | 56 (554 OKF-only) | 56 (575 OKF-only) | 22,711 V5-only lowercased names |
| `doc_refs` in V5 Declared (105) | 26 | 26 | 105 declared manifest PDFs |
| `doc_refs` in V5 Ingested (80) | **0** | **0** | 80 ingested sources |

---

## 2. Schema, Domain, and Relation Comparison

### 2.1 Node Domains (`d14_schema.py` vs. OKF Fixtures)
- **OKF v1 (`okf_graph.json`):** All 610 nodes carry `UNKNOWN` as their domain (`"node_domains": {"UNKNOWN": 610}`).
- **OKF v2_d14 (`okf_graph_v2_d14.json`):** All 631 nodes are assigned across the 14 domain strings defined in [d14_schema.py](file:///home/pratay-karali/Desktop/archipelago/okf/graph/d14_schema.py#L57-L73):
  - **12 `ACADEMIC_DOMAINS`:** `AI & Machine Learning` (122), `Probability & Statistics` (42), `Computer Networks` (34), `Operating Systems` (27), `Information Security` (25), `Mathematics for Computing` (23), `Database Systems` (15), `Automata & Computation` (15), `Compilers & Languages` (12), `Computer Architecture` (11), `Data Structures & Algorithms` (10), `Software Engineering` (9).
  - **2 Fallback Domains:** `General Computer Science` (`FALLBACK_DOMAIN_CS`, 282 nodes — 44.7% of v2_d14) and `Natural Sciences` (`FALLBACK_DOMAIN_SCI`, 4 nodes).
- Because `General Computer Science` absorbs 282 of 631 nodes (44.7%), nearly half of the v2_d14 node set lacks specific disciplinary placement even after D14 classification.

### 2.2 Edge Relations & Review Status
- **OKF v1 (`okf_graph.json`):** Contains 1,988 edges across 13 inconsistent, mixed-case relation strings, all with `UNSPECIFIED` review status (`1,988 / 1,988`):
  - `co_mention`: 891 (44.8% of all v1 edges)
  - `enables`: 357, `unlocks`: 8, `UNLOCKS`: 22
  - `requires`: 196, `prerequisite`: 39, `REQUIRES`: 32
  - `part_of`: 156, `variant_of`: 1
  - `uses`: 144
  - `contrasts_with`: 96
  - `RELATED`: 44, `evaluated_by`: 2
  - Evidence fields exist on 1,890 edges; 98 edges have no evidence field (`1,988 - 1,890 = 98`).
- **OKF v2_d14 (`okf_graph_v2_d14.json`):** `normalize_edge_relation` in [d14_schema.py](file:///home/pratay-karali/Desktop/archipelago/okf/graph/d14_schema.py#L102-L126) collapses the 13 v1 strings into 6 canonical uppercase relations (`VALID_TYPED_RELATIONS`):
  - **Prerequisite relations (`PREREQUISITE_RELATIONS`, DAG-constrained):** `ENABLES` (331), `REQUIRES` (263) — 594 total.
  - **Associative relations (`ASSOCIATIVE_RELATIONS`, non-prerequisite):** `RELATED_TO` (921 — 47.4% of v2_d14), `PART_OF` (176), `USES` (153), `CONTRASTS_WITH` (99) — 1,349 total.
  - **Review status:** All 1,943 edges are `PENDING_REVIEW` (`0` `HUMAN_VERIFIED`). Per `d14_schema.py` line 47, *"Machine-generated edges are NEVER auto-promoted."*
  - **Evidence & inheritance:** 1,852 edges carry an evidence field; 91 edges have only an inherited marker (`edges_with_inherited_marker_only: 91`, corresponding to `v1_okf610_inherited` lineage from `GRAPH_V1_ID = "graph_v1_okf610"`).

---

## 3. Concept Overlap & Vocabulary Divergence

From [okf_kuzu_compatibility.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/okf_kuzu_compatibility.json):
- **V5 Kùzu vocabulary:** 22,767 distinct lowercased names (across 22,987 `CandidateConcept` nodes).
- **Exact lowercased overlap:** Only **56** lowercased concept labels overlap between OKF and V5 Kùzu — identical across both v1 (56 / 610 = 9.2%) and v2_d14 (56 / 631 = 8.9%).
- **OKF-only concepts:** **554** in v1 and **575** in v2_d14 have no lowercased match in V5 Kùzu.
- **Implication:** Direct label-based graph union would introduce 554–575 disconnected or ungrounded nodes into V5 Kùzu while leaving >99.7% of V5's 22,767 lowercased concepts untouched.

---

## 4. Document Provenance & Corpus Lineage Audit

Every `doc_ref` in both OKF versions fails ingestion grounding in V5:
- **V5 declared manifest overlap:** **26** of OKF's 64 v1 `doc_refs` (and 26 of 130 v2 `doc_refs`) match entries in V5's 105 declared manifest PDFs, including:
  - OSTEP chapters: `archipelago-books-cs/ostep_three_easy_pieces/06_Address_Spaces.pdf`, `07_Address_Translation.pdf`, `08_Paging.pdf`
  - Open-access ML/AI papers: `papers/Vaswani2017_Attention_Is_All_You_Need.pdf`, `papers/Hu2021_LoRA.pdf`, `papers/Devlin2018_BERT.pdf`, `papers/Bahdanau2014_Attention.pdf`, `papers/Kwon2023_vLLM.pdf`, `papers/Rafailov2023_DPO.pdf`, `papers/Ho2020_DDPM.pdf`, `papers/Kipf2016_GCN.pdf`, `papers/Velickovic2017_GAT.pdf`, `papers/Lewis2020_RAG.pdf`, `papers/Wei2022_ChainOfThought.pdf`, `papers/Yao2022_ReAct.pdf`, etc.
- **V5 ingested source overlap (`cumulative_passages.jsonl`):** **0** of 64 (v1) and **0** of 130 (v2) `doc_refs` appear in V5's 80 ingested sources (`doc_refs_in_v5_ingested_80 = 0`).
- **Non-ingestible, commercial, and artifact-polluted `doc_refs` in OKF:**
  1. **Pearson / commercial textbook stubs (`doc_*` and `pearson_batch1`):** `doc_computer_networks_6_e`, `doc_compilers_principles_techniques_and_tools`, `doc_fundamentals_of_database_system_7e`, `doc_operating_systems_internals_and_design`, `doc_cryptography_and_network_security_principles`, `doc_data_and_computer_communications`, `doc_digital_signal_processing_4e`, `doc_electronic_devices_and_circuit_theory`, `doc_engineering_chemistry`, `doc_lehninger_principles_of_biochemistry`, `doc_concepts_of_modern_physics`, `doc_8051_microcontroller_and_embedded_systems`, `doc_computer_system_architecture_revised_3_e`, `doc_introduction_to_the_design_and`, `doc_mathematics_for_machine_learning`, `pearson_batch1`, etc. (License status and source PDF paths in V5: MISSING / absent from V5 ingested corpus).
  2. **Back-of-book index and front/back-matter PDFs:** `data_science_2019/Index_2019_Data-Science.pdf`, `data_science_2019/About-the-Authors_2019_Data-Science.pdf`, `knowledge_representation_and_reasoning_2004/Index_2004_Knowledge-Representation-and-Reasoning.pdf`, `predictive_analytics_and_data_mining_2015/Index_2015_Predictive-Analytics-and-Data-Mining.pdf`, `pattern_recognition_2009/No-title-available_2009_Pattern-Recognition.pdf`, plus `__structure` suffixes.
  3. **Opaque upload and pilot stubs:** `upload_17869808`, `upload_863f97ee`, `upload_cb7badb2`, `upload_e02d0e4e`, `upload_f6dc1de1`, `librarian_upload`, `pilot/silberschatz_3nf_card.txt`.
  4. **Unresolvable free-text citation strings (66 entries added in v2_d14):** Strings such as `"OSTEP Ch. 18: stores VPN-to-PFN translations for paging."`, `"Vaswani et al. (2017): Transformer built from multi-head self-attention."`, `"Dragon Book Ch. 4.7: LALR(1) is a bottom-up shift-reduce parser."`, and `"RFC 8446: authentication and key establishment."` These are prose annotations rather than canonical file IDs or passage hashes, and cannot be automatically joined to `cumulative_passages.jsonl`.

---

## 5. Migration vs. Rejection Matrix

| Artifact / Data Class | Count / Scope | Disposition | Rationale | Required Gate Before Any V5 Use |
| :--- | :--- | :--- | :--- | :--- |
| **OKF v1 fixture** (`okf_graph.json`) | 610 nodes, 1,988 edges | **ISOLATE (Do Not Merge)** | All 610 domains `UNKNOWN`; all 1,988 edges `UNSPECIFIED`; 13 unnormalized relation strings; 0 V5 ingested sources. | Retain frozen (`GRAPH_V1_SHA256`) solely for backward-compatible `host_inference` tests (`resolve_graph_path` default). |
| **OKF v2_d14 fixture** (`okf_graph_v2_d14.json`) | 631 nodes, 1,943 edges | **ISOLATE (Do Not Merge)** | All 1,943 edges are `PENDING_REVIEW`; 0 of 130 `doc_refs` are in V5's 80 ingested sources; 282 nodes fall back to `General Computer Science`. | Keep strictly in `host_inference/fixtures/` behind `ARCHIPELAGO_GRAPH_VERSION=v2_d14`. |
| **v1 `co_mention` / v2 `RELATED_TO` edges** | 891 (`co_mention` in v1) / 921 (`RELATED_TO` in v2) | **REJECT for V5 Graph Promotion** | High-volume co-occurrence noise with `UNSPECIFIED` / `PENDING_REVIEW` status and zero V5 passage backing. | Do not migrate; re-extract from V5 passages if associative links are needed. |
| **v2 `edges_with_inherited_marker_only`** (`v1_okf610_inherited`) | 91 edges in v2_d14 | **REJECT for V5 Graph Promotion** | No direct evidence field; inherited solely from unverified v1 baseline (`graph_v1_okf610`). | Discard unless re-derived with passage-level evidence in V5. |
| **Pearson / commercial `doc_*` & `pearson_batch1` stubs** | `doc_*` stubs + `pearson_batch1` | **REJECT** | Commercial textbook stubs absent from V5's 80 ingested sources; licensing and full-text provenance MISSING. | Exclude permanently unless a verified license and manifest entry exist. |
| **Index, front-matter, and `upload_*` stubs** | `Index_*.pdf`, `About-the-Authors_*.pdf`, `No-title-available_*.pdf`, 5 `upload_*` IDs, `librarian_upload` | **REJECT** | Back-of-book index PDFs, untitled stubs, and opaque upload hashes cannot ground semantic relations. | Purge from migration scope; never ingest index-only PDFs as concept evidence. |
| **26 V5-declared OA PDFs** (OSTEP 06–08, Vaswani2017, Devlin2018_BERT, Hu2021_LoRA, etc.) | 26 `doc_refs` in V5's 105 declared manifest | **CONDITIONAL (Ingest First, Re-validate Edges)** | Declared in V5's 105-PDF manifest but **0** are in V5's 80 ingested `cumulative_passages.jsonl` sources. | 1. Ingest the 26 OA PDFs into `cumulative_passages.jsonl`.<br>2. Re-ground candidate edges against V5 passages via evidence-entailment.<br>3. Pass DAG check (`PREREQUISITE_RELATIONS`) & `HUMAN_VERIFIED` review. |
| **56 overlapping concepts** (OKF ∩ V5 Kùzu lowercased) | 56 lowercased labels | **CONDITIONAL (Seed Alias Index Only)** | Labels match V5 Kùzu `CandidateConcept`, but OKF edges attached to them lack V5 passage evidence. | Use only as an evaluation/benchmark seed list; never auto-link OKF edges onto these 56 V5 nodes. |
| **554 (v1) / 575 (v2) OKF-only concepts** | 554 / 575 labels | **ISOLATE / DEFER** | Absent from V5 Kùzu's 22,767 lowercased names; mostly anchored to uningested or rejected `doc_refs`. | Introduce into V5 only if generated organically by ingesting the 26 declared OA PDFs. |

---

## 6. Safe Integration Path

1. **Maintain strict fixture isolation:** Keep `okf_graph.json` and `okf_graph_v2_d14.json` confined to `host_inference/fixtures/` under [d14_schema.py](file:///home/pratay-karali/Desktop/archipelago/okf/graph/d14_schema.py) version selection (`resolve_graph_path`). Do not write any bulk importer from OKF JSON into V5 Kùzu.
2. **Ingest missing open-access sources first:** Prioritize ingesting the **26** open-access PDFs present in V5's 105 declared manifest (including `archipelago-books-cs/ostep_three_easy_pieces/06_Address_Spaces.pdf`, `07_Address_Translation.pdf`, `08_Paging.pdf`, `papers/Vaswani2017_Attention_Is_All_You_Need.pdf`, `papers/Devlin2018_BERT.pdf`, `papers/Hu2021_LoRA.pdf`, and the remaining declared `papers/*.pdf` entries) into `cumulative_passages.jsonl` so V5 reaches full passage coverage over those sources.
3. **Require dual validation before any edge promotion:** Only after those 26 OA PDFs are present in `cumulative_passages.jsonl` may any overlapping or matching `REQUIRES` / `ENABLES` / `USES` / `PART_OF` / `CONTRASTS_WITH` edges be considered — and only if they:
   - Pass passage-level **evidence-entailment** against V5 chunks (no `v1_okf610_inherited`-only markers, no raw `co_mention` bulk promotion);
   - Satisfy `d14_schema.py` DAG invariants for `PREREQUISITE_RELATIONS` and `INTERDISCIPLINARY_BRIDGES` quarantine rules; and
   - Receive explicit `HUMAN_VERIFIED` status (never auto-promoting `PENDING_REVIEW` or `UNSPECIFIED` edges).
