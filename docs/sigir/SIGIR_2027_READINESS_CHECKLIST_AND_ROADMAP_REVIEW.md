# Archipelago — SIGIR 2027 Readiness Checklist, Roadmap Review & Runtime Surface Matrix

**Recorded:** 2026-12-13 (UTC+05:30)  
**Repository Root:** `/home/pratay-karali/Desktop/archipelago`  
**Baseline Anchor:** `sigir/vercel-layout-v1` @ `fe059e0c24b6b6f3de54130d77cca1e0522bbd57` (`REMEDIATION_BASELINE.md`)  
**Pinned HF Release (`460654496f423d88`, `FIX01H_V1`):** `Prataykarali/Library_books@0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` (`524` files, `0.81` GB; `117` payload files) · `Prataykarali/graphier@3aa89d8875c9ad673ee86c39b76fb15b57399efe` (`543` files, `7.77` GB; `117` payload files)  
**Target Venue & Scope:** ACM SIGIR 2027 (`sigconf`, double-blind) — academic full-text + metadata retrieval, evidence-qualified typed relation graph navigation, Demo (`D17`), and manuscript + reproducibility package (`D18`).  
**Standard:** Plain-English, evidence-first (`/egm-draft`); no gate may be checked off without a dated verification artifact, command output, or file digest. Any unverified metric, absent artifact, or external CFP rule is marked `MISSING` or `UNKNOWN`.

**Consolidated Source Reports:**
- `D14_D18_ROADMAP_AUDIT.md`
- `docs/reports/SIGIR_2027_READINESS_CHECKLIST.md`
- `docs/sigir/PAPER_ORCHESTRA_PIPELINE_D16_D18.md`
- `/home/pratay-karali/archipelago_phase1_phase2_audit_20261207/RUNTIME_SURFACE_CHECKLIST_AND_VERIFICATION_MATRIX.md`

---

## 1. Verified Baseline Snapshot & Discrepancy Ledger (Observed 2026-12-13)

Executing the pasted D14–D18 sequence as written would run an underpowered 4-arm experiment on an unqualified V5 graph (`0` accepted semantic edges) and an unmatched corpus (`0/36` D10 and `0/38` held-out answerability), while conflating two separate 36-item suites and leaving four domains quarantined. The baseline table separates V5 runtime/HF artifacts from D14/D10/V1 legacy artifacts so corpus populations are not conflated.

| Artifact / Contract | Verified State / Count | Digest / Status | Source Path |
| --- | --- | --- | --- |
| V5 Corpus (`cumulative_passages.jsonl`) | **105** declared docs (`33` books, `72` papers); **80** ingested sources (`62` overlap, `18` ingested-only, `43` declared-only PDFs with `0` passages); **23,352** passages: **13,504** dev-staged (`CONDITIONAL_TEXT_SCOPE_REVIEW`, `61` sources), **9,848** quarantined (`HOLD`, `20` sources / `19` 100%-quarantined), **0** serving-eligible, **0** evidence-qualified (`quality_flags` empty; `quality_review` `PENDING` on `5,452`, `null` on `17,900`; `production_authorized=false` on all `23,352`) | Verified (`902626255e9647212a0dd326d00b3da8a615d11bbf691a11cd0a66a93b0646e7`) | `/home/pratay-karali/archipelago_v5_runtime_stage/cumulative_passages.jsonl`, `docs/releases/v5/provenance_v5.json` |
| V5 Rights & Quarantine Ledgers | `fix01h_passage_processing_manifest`: `13,504` dev-staged, `9,848` hold, `0` serving-eligible; `fix07_00_semantic_quarantine_ledger`: `1,728` FIX07 slots (`DEFER_DIAGNOSTIC_FLAG`: `576`, `STANDARD_PILOT_PENDING_QUALIFICATION`: `864`, `DEFER_DRAFT_IDENTITY`: `288`), `approved_slots = 0` | Verified (`df71639ef28821e2329727d82d1042c2fa4cba3f5381fb65be81073262150130`; `67f5eadf654cb715e6e9f62a880871ef3af17d135b8fc6adf68d01209ee72e72`) | `/home/pratay-karali/archipelago_v5_runtime_stage/fix01h_passage_processing_manifest_df71639ef28821e2.json`, `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` |
| V5 Candidate Graph (`*.kuzu`) | **22,987** `CandidateConcept` nodes (all `status='QUARANTINED'`, `production_authorized=false`), **78,828** `CandidatePair` nodes, **11,540** `EvidencePassage` nodes, **945,936** `CANDIDATE_SLOT` edges, **85,125** `PAIR_CONTEXT` edges, **36,560** `MENTIONED_IN` edges, **0** accepted semantic edges | Verified (`05b00dabb29621f2db5a3035a88f05e2b6d53b573412eaefbaa5eb1869d0bd0c`) | `/home/pratay-karali/archipelago_v5_runtime_stage/private_structural_candidate_graph_05b00dabb29621f2.kuzu` |
| V5 Concept Inventory Discrepancy | `22,987` Kùzu `CandidateConcept` vs `51,842` rows (`50,960` distinct lowercased names) in `cumulative_concepts.jsonl` (`18,928` overlap, `3,839` Kùzu-only, `32,032` JSONL-only, `0` `canonicalization_verified`) | **UNKNOWN** (cause unresolved) | `private_structural_candidate_graph_05b00dabb29621f2.kuzu`, `cumulative_concepts.jsonl` |
| V5 Embeddings (`arctic_v5_safe_passages.npy`) | Shape `(13504, 768)` `<f4`; `arctic_v5_safe_passages.meta.json` is **MISSING** | Verified (`4aea0f9268ccab6e612d9d934352b54b722b9a107db6eda4e1c440d6e66f613e`) | `docs/releases/v5/provenance_v5.json` |
| Release Verifier (`RELEASE_VERIFIER_FULL.json`) | `PASS=10 UNKNOWN=0 FAIL=0 exit_code=0` at `fe059e0` (`12` recorded checks: `10 PASS`, `2 UNKNOWN` `doc_drift` on `README.md`) | Verified (`doc_drift` = **UNKNOWN**) | `docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json` |
| D14 Source Inventory & License Register | **82** total rows across **12** canonical domains: **68** `FULL_TEXT_RETRIEVABLE` (`APPROVED_OA`, `11,768` passages, `12/12` covered), **2** `ACQUISITION_FAILED` (`paper_lecun1998_convnets`, `paper_rumelhart1986_backpropagation`), **12** `METADATA_ONLY_CATALOG_CARD` | Verified | `docs/reports/d14/D14_SOURCE_INVENTORY.csv`, `docs/reports/d14/D14_SOURCE_LICENSE_REGISTER.csv`, `docs/reports/d14/D14_CORPUS_V3_MANIFEST.json`, `archipelago/corpus/catalog_types.py` |
| D10 Candidate Passage & Legacy Graph | **43** documents, **3,025** passages; legacy Kùzu & JSON graph baseline: **6,186** Kùzu nodes / **20,160** edges; **610** exported concepts / **1,988** concept edges (`REQUIRES`: `267`, `UNLOCKS`: `387`, `RELATED`: `1,334`); `775` embedded passages, `60` docs in `okf_graph.json` v1 lineage | Verified (index `93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52`; graph `9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76`) | `docs/reports/D10_S4_CANDIDATE_PASSAGE_MANIFEST.json`, `docs/reports/S3_GRAPH_RECONCILIATION.md` |
| Edge Quarantine & Suppression Guard | **54** edges quarantined (`pending_human_review`); **3** hardcoded suppressed passage IDs (`3854`, `7675`, `10008`); `human_gold_qualified=False` | Verified | `docs/reports/D10_S4_GRAPH_EDGE_QUARANTINE.csv`, `archipelago/inference/state.py`, `archipelago/inference/suppression_guard.py` |
| V5 Read-Only Graph Adapter | **5** `NAVIGATION_ALLOWED_RELATIONS` (`REQUIRES`, `ENABLES`, `USES`, `PART_OF`, `CONTRASTS_WITH`), excluding `RELATED_TO`; `ARCHIPELAGO_V5_GRAPH_ENABLED=0`, `human_gold_qualified=False` | Verified | `okf/graph/v5_readonly_adapter.py` |
| Policy Modes, Templates & Epistemic States | **12** `ResponseMode` values (`10` numbered templates `T1`–`T10`, modes `7` & `12` unnumbered), **4** `source_kind` values, **6** `evidence_state` values, **5** epistemic states | Verified | `host_inference/engine/intent_modes.py`, `response_templates_v2.py`, `provenance.py`, `reply_plan.py` |
| Institutional Pearson Bookshelf | **40** catalog entries (`total_books: 40`, `8` subject groups / `7` catalog domains); **0** ingested passages; OD-2 Option C eligibility gate enforced (`version=1.0.317.1`, `/page/{n}` anchors) | Verified | `data/catalogs/pearson_bookshelf.json`, `host_inference/library_registry.py`, `host_inference/remote_cache.py` |
| Pinned HF Dataset Revisions & Manifests | `GRAPH_REVISION = 3aa89d8875c9ad673ee86c39b76fb15b57399efe`; `LIBRARY_REVISION = 0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`; `hf_dataset_manifest.json` has **105** files (`33` books, `72` papers); `hf_files.json` has **86** paths (`43` titled OA docs + `9` `librarian_uploads`); **62** V5 docs untitled in `OPEN_CORPUS_TITLES` | Verified | `host_inference/hf_revision.py`, `data/catalogs/hf_dataset_manifest.json`, `host_inference/fixtures/hf_files.json`, `host_inference/engine/corpus_titles.py` |
| SLM Extraction Eval (`lib-qwen:latest`) | Alias-aware F1 **0.125** vs `0.35` gate on `11` probes (`ready_for_pilot_ingest: False`) | Verified (FAIL) | `docs/guides/SLM_EXTRACTION_EVAL.md`, `archipelago/eval/extract_eval.py` |
| D10 36Q Regression Set | **36** rows (`12` domains × `3` types: `A_definition=12`, `B_technical_evidence=12`, `C_prereq_relation=12`); **0/36** V5 answerability; **0/36** gold answers/citations; **0/36** human judgments | Verified (`c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99`) | `docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` |
| Day-6 Golden Set (`day6_golden_queries.json`) | **21/36** (`58.33%`) recorded; **21/34** (`61.76%`, `DESCRIPTIVE_ONLY_NOT_A_BENCHMARK`) excluding `#22` (vs `Q39`, Jaccard `0.40`) and `#24` (vs `Q49`, Jaccard `0.125`); `9/12` modes observed (modes `5`, `8`, `10` never emitted) | Verified (`a7ff57bbc7e57be193c3f1aced44964dbefa5e475c4f98eaada91c17f2685f91`) | `tests/evaluation/golden_queries.yaml`, `docs/reports/cleansing/day6_golden_queries.json`, `docs/sigir/DAY6_CONTAMINATION_EXCLUSIONS.md` |
| Protected Held-Out 50 (`queries_heldout_50.json`) | **50** records (`20` core concept, `18` relational, `12` unsupported/abstention; `38` supported, `12` unsupported); **0/38** V5 answerable; **0/50** human judgments (`0/731` pool); `445` algorithmic qrels across `37` queries (`Q39–Q50` + `Q19` unjudged); Arm C unimplemented | Verified (`9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a`) | `research/d5_sigir_evaluation/queries_heldout_50.json`, `docs/reports/D10_S4_FINAL_GO_HOLD.md` |
| Missing Paper / Eval / Runtime Artifacts | `RETRIEVAL_BENCHMARK_REPORT`, 4-arm paired outputs, `D14-N` matrix & `.bib`, `scripts/paper/render_*.py`, `D15_EXPERIMENTAL_DESIGN_DRAFT.md`, `D11_A_AUTHOR_DIAGNOSTIC_WORKSHEET.xlsx`, `training_data/okf_test_pairs_v4_4.jsonl`, `artifacts/validation/cikm_qa_pilot_candidates.jsonl` ("24 additional diagnostic challenges"), `"150–200 question cohort"` plan, `fix01h_source_processing_review_manifest.json`, `arctic_v5_safe_passages.meta.json`, `sigconf` LaTeX manuscript, `D17`/`D18` docs, `https://*.hf.space` in `middleware.py` `frame-src` | **MISSING** | Checked repository & handoff docs |
| External / Uninspected Runtime State | Official SIGIR 2027 CFP page limits; Vercel deployed commit SHA (`403` under `sigir1`); `doc_drift` on `README.md`; V5 counts not in workspace (`18` curriculum+subdomains, `20` raw labels, `1,607` Distributed Systems staged unmapped — user-reported); unexecuted `test_source_links.py` (`25`) & `test_cross_system_integrity.py` (`7`) user-reported `PASS` | **UNKNOWN** | External CFP / Vercel / absent V5 workspace artifacts |

---

## 2. D14–D18 Roadmap Audit — 6 Required Pre-Execution Changes & Re-Sequenced Gates

**Audited Sequence:** `Phase 1` D14 prep → `Phase 2` D14.11-B6 → `Phase 3` D14.12-A → `Phase 4` D14.12-B → `Phase 5` D14.13 36-case → `Phase 6` D14.14 manual 36-case → `Phase 7` D14.15 24 unseen → `D14-N` literature → `Phase 8` D15 50-query → `Phase 9` Scientific validation & BIG TEST V2 → `Phase 10` D16 Manuscript → `Phase 11` D17 Demo → `Phase 12` D18 Submission.

### 2.1 Six Structural Changes Required Before Execution

1. **Swap Phase 9A (Graph Qualification) BEFORE Phase 8 (D15):**
   - *Defect:* `Phase 8` (D15 50-query comparison) runs before `Phase 9` (Scientific validation & BIG TEST V2 / graph qualification).
   - *Verified evidence:* `private_structural_candidate_graph_05b00dabb29621f2.kuzu` holds `22,987` `CandidateConcept` nodes (all `QUARANTINED`, `production_authorized=false`), `78,828` `CandidatePair` nodes, `11,540` `EvidencePassage` nodes, `945,936` `CANDIDATE_SLOT` edges, `85,125` `PAIR_CONTEXT` edges, `36,560` `MENTIONED_IN` edges, and `0` accepted semantic edges. `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` records `1,728` FIX07 slots with `approved_slots = 0` (`DEFER_DIAGNOSTIC_FLAG`: `576`, `STANDARD_PILOT_PENDING_QUALIFICATION`: `864`, `DEFER_DRAFT_IDENTITY`: `288`). `okf/graph/v5_readonly_adapter.py` and `okf/evidence_bounds/policy.py::_navigation_offers` gate Arm D behind `graph_enabled AND human_gold_qualified` (both `false`). Across `180` runs of `archipelago/inference/five_arm_retrieval.py` on the 36-case dev packet, `graph_assisted` vs `graph_disabled_ablation` produced exact `36/36` parity (`0` leakage, `approved_slots = 0`).
   - *Required change:* Move **Phase 9A (Graph Qualification & Human-Gold Edge Promotion)** strictly before `Phase 8 (D15)`; run and log a sampled human adjudication protocol (e.g., ~300 sampled pairs from `78,828` `CandidatePair` / `1,728` FIX07 slots with an explicit acceptance rule and `HUMAN_VERIFIED` status per `okf/graph/d14_schema.py`); reconcile the `22,987` Kùzu `CandidateConcept` vs `51,842` JSONL rows (`50,960` distinct lowercased names; `0` `canonicalization_verified`) and remediate `0 / 23,352` evidence-qualified passages.

2. **Untangle Phase 5 Conflation (D10 36Q vs Day-6 36Q):**
   - *Defect:* `Phase 5` (`D14.13 36-case`) and `Phase 6` (`D14.14 manual 36-case`) treat two incompatible 36-query sets as one instrument:
     - **D10 36Q** (`docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`): `12` domains × `3` question types (`A_definition`: `12`, `B_technical_evidence`: `12`, `C_prereq_relation`: `12`). Has `0/36` V5 answerability (`0/36` expected works ingested), `0/36` gold answers/citations, `0/36` human judgments, and `MISSING` expected response mode, hop label, multi-source requirement, conflict/ambiguity flag, and abstention expectation.
     - **Day-6 36Q** (`tests/evaluation/golden_queries.yaml`, SHA-256 `50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3`; `docs/reports/cleansing/day6_golden_queries.json`): response-mode golden set across `12` defined modes (`9` observed; modes `5`, `8`, `10` never emitted). Yielded `21/36` (`58.33%`) recorded and `21/34` (`61.76%`, `DESCRIPTIVE_ONLY_NOT_A_BENCHMARK`) in `docs/sigir/DAY6_CONTAMINATION_EXCLUSIONS.md` after excluding `#22` (Spanner TrueTime API, mode `8`, overlaps `Q39` at Jaccard `0.40`) and `#24` (Paxos internals, mode `8`, overlaps `Q49` at Jaccard `0.125`), both with inverted expectations vs `queries_heldout_50.json` and unrecorded in `D14_BENCHMARK_EXPOSURE_AUDIT.json`.
   - *Required change:* Freeze D10 36Q strictly as a deterministic regression/smoke suite (route/grounding/citation-locator checks; add missing expectation columns without altering query text or historical outputs). Classify Day-6 36Q as `NOT_REPORTABLE_AS_CLEAN_EVALUATION` / `DESCRIPTIVE_ONLY_NOT_A_BENCHMARK` and quarantine `#22` and `#24` from any dev gate. Never cite `21/34` under D10 36Q or report `Phase 6` manual inspection of D10 36Q as V5 scientific validation.

3. **Resolve `0/36` and `0/38` Corpus Mismatch in Phase 3 (`D14.12-A`) & Replace Phase 7:**
   - *Defect:* `Phase 3` proceeds without resolving that evaluation suites target documents absent from the `80` ingested V5 sources (`43` declared-only PDFs in `corpus_manifest.json` have `0` passages ingested, including OSTEP chapters, `Vaswani2017`, `Devlin2018_BERT`, `Karpukhin2020_DPR`, `Hu2021_LoRA`, `Dettmers2023_QLoRA`, `Lewis2020_RAG`, `Edge2024_GraphRAG`, `Dao2022_FlashAttention`, `Kwon2023_vLLM`, `Velickovic2017_GAT`, `Ba2016_LayerNormalization`, `Robertson2009_BM25`, `Nogueira2019_Passage_Reranking`, `Rafailov2023_DPO`, `Ho2020_DDPM`, `Strang`, `Manning IR`). `0/36` D10 expected works and `0/38` protected 50Q supported questions match V5 (`27/38` docs and `31/50` concepts reside in `okf_graph.json` v1). Furthermore, `17,900 / 23,352` V5 passages lack `document_id` (`5,452` populated), and `62` released docs lack bibliographic titles in `OPEN_CORPUS_TITLES` (`86` entries in `hf_files.json` vs `105` in `hf_dataset_manifest.json`).
   - *Required change:* Insert a mandatory **Phase 3 (`D14.12-A`) Corpus Alignment Gate** choosing one of two mutually exclusive paths before `Phase 4`:
     - **Path A (Ingest OA into V5):** Ingest the OA-cleared subset of the `43` declared-only PDFs into V5, populate `document_id` on the `17,900` missing passages, and add titles for the `62` untitled documents. Commercial textbooks referenced in D10 (`CLRS`, `Tanenbaum`, `Aho`/Dragon Book, `Silberschatz`, `Hopcroft`, `Sommerville`, `Stallings`) remain blocked by `archipelago/corpus/license_gate.py::PROHIBITED_TITLE_PATTERNS`.
     - **Path B (Freeze to 80 ingested sources):** Freeze all D14–D15 evaluation instruments strictly against the `80` ingested V5 sources and retire V1-lineage (`okf_graph.json`) and missing-source claims from V5 reporting.
   - Replace `Phase 7` (`D14.15 24 unseen`): `"24 additional diagnostic challenges"` does not exist (`artifacts/validation/cikm_qa_pilot_candidates.jsonl` is `MISSING`). Repurpose `Phase 7` into a 24-item diagnostic gap-filling suite covering the `3` absent domains and `4` zero-rights domains post-remediation (diagnostic only, no inferential claims).

4. **Fix D15 Statistical Power, Missing Arm C, and Unjudged Qrels:**
   - *Defect:* `Phase 8` runs a 4-arm comparison on `queries_heldout_50.json` and references a `"150–200 question cohort"` plan that is `MISSING`. `queries_heldout_50.json` uses boolean `is_supported` (`38` true, `12` false; `0` partial-support, `0` conflicting-evidence, no domain/hop/response-mode fields). Post-abstention arms diverge only on `n = 12` abstention-eligible items (95% Wilson CI `±28 pp` at 50%; two-sided exact sign/McNemar test at `α = 0.05`, power `0.80` requires `11–12` discordant pairs). Even at `n = 38`, 95% Wilson CI half-width is `±15.9 pp`. Only `21` distinct expected concepts appear (`30/38` supported queries share concepts across `15` groups; `Q22`/`Q29` share verbatim triple `self_attention REQUIRES matrix_multiplication`; `Q08`/`Q25` share identical `gold_relevant_concepts`). `445` qrels across `37` queries (`Q39–Q50` + `Q19` unjudged) are `ALGORITHMIC_RULE_BASED_CANDIDATE` (`human_reviewed: false`; `0/50` human judgments; `0/731` pool). **Arm C** (CourseMapper-style related-concept retry) is unimplemented; `D15_EXPERIMENTAL_DESIGN_DRAFT.md`, `D11_A_AUTHOR_DIAGNOSTIC_WORKSHEET.xlsx`, and `training_data/okf_test_pairs_v4_4.jsonl` are `MISSING`.
   - *Required change:* Preserve `queries_heldout_50.json` and the `731`-item pool as an immutable historical artifact (zero synthetic population, zero cross-corpus V5-to-`corpus_v1_okf775` remapping). Implement **Arm C** and a unified 4-arm runner (`A`, `B`, `C`, `D`). Author `D15_EXPERIMENTAL_DESIGN_DRAFT.md` pre-registering the primary outcome and paired test. Build the primary inferential evaluation as a new `≥ 160`-item stratified paired cohort (`≥ 40` items per condition: `supported`, `partial`, `conflicting`, `unsupported`, holding domain constant within strata; `n ≥ 40` abstention-eligible gives ~90% power for a 25-point paired difference), double-annotated with Krippendorff's `α` and excluding algorithmic qrels. Keep external generalization as a separate `40–60`-item instructor-written cohort on an independent corpus.

5. **Lock Domain Ontology (`12` vs `18` vs `20`) & Unblock 4 Zero-Rights Domains in Phase 3:**
   - *Defect:* Four conflicting domain schemes exist: (1) `archipelago/corpus/catalog_types.py::CANONICAL_DOMAINS` (`12` labels); (2) `okf/graph/d14_schema.py::ACADEMIC_DOMAINS` (`12` labels, `3` naming mismatches vs `CANONICAL_DOMAINS`); (3) `cumulative_passages.jsonl` (`20` free-text release labels: `5` exact matches, `14` `PROPOSED_ALIAS` with `approved: false`, `1` `NO_CANONICAL_DOMAIN` = `Distributed Systems` with `1,607` staged passages); (4) `okf_graph_v2_d14.json` (`12` canonical + `General Computer Science` `282` + `Natural Sciences` `4`).
   - *Absent & zero-rights domains:* `3` canonical domains have `0` passages, `0` sources, `0` concepts in V5 (`Compiler Design`, `Automata Theory`, `Information Security`, while D10 36Q has `9` cases across them). `4` domains have `0` staged passages due to `19` 100%-quarantined sources (`9,848` quarantined passages):
     - `algorithms` (`0/1,116` staged): `ERICKSON-ALGORITHMS` (`1,116` quarantined).
     - `data_structures` (`0/538` staged): `ODS-PSEUDOCODE` (`538` quarantined).
     - `Machine Learning` (`0/2,085` staged): `SPRINGER-METALEARNING`, `SPRINGER-AUTOML-2019`, `SPRINGER-AUTOML-SURVEY-2024` (`2,085` quarantined).
     - `Artificial Intelligence` (`0/265` staged): `SPRINGER-DISTRIBUTED-DRL-SURVEY`, `SPRINGER-INVERSE-RL-SURVEY` (`265` quarantined).
     - Other quarantined sources: `HEFFERON-LINALG-4E` (`1,444/1,676`), `OPENINTRO-STATISTICS-4E` (`1,403/1,595`), `HILDEBRAND-OPTIMIZATION-BOOK1` (`1,200/1,383`), `WATT-ENG-DBDESIGN-2014` (`184/538`), plus `10` other sources (`613` passages).
   - *Policy hold vs real rights & attribution gap:* `80/80` sources carry `original_pdf_redistribution: PROHIBITED_BY_CAMPAIGN_POLICY` and `production_answer_exposure: HOLD` — a campaign policy hold rather than a licence barrier for the `62` pure CC-BY-4.0 sources (`11,830` CC-BY-4.0 passages; other licences: `3,971` CC-BY-SA-4.0, `5,097` CC-BY-SA-3.0, `1,444` CC-BY-SA-2.5, `538` CC-BY-2.5-CA, `472` CC-BY-3.0; `1` source with a `CC-BY-NC-SA-3.0` component is quarantined). Real rights resolution applies to `14` `UNRESOLVED_SOURCE_SCOPE` and `5` `MATERIAL_OR_EDITION_REVIEW` sources. Additionally, `65/80` sources lack `title` and `source_url` on any passage and `75/80` lack `author` (`5` sources have all three).
   - *Required change:* Lock one canonical domain ontology, approve/amend the `14` `PROPOSED_ALIAS` entries in `archipelago/release/provenance.py::DOMAIN_MAP`, resolve `Distributed Systems` (`1,607` staged), and align `license_gate.py`; separate `PROHIBITED_BY_CAMPAIGN_POLICY` from the `19` real rights holds; remediate targeted zero-rights sources and backfill `65/75` attributions before serving or multi-domain claims; ingest OA sources for the `3` absent domains or narrow the paper's domain claim.

6. **Enforce Pearson Option C Across Phases 2–12:**
   - *Defect:* `data/catalogs/pearson_bookshelf.json` records `40` commercial Pearson eLibrary titles (`ingestion_tier: "deep"`, `8` subject groups; `pearson_public.json` strips subscription IDs). Live portal verification on 2026-12-13 issued a single-user token (`EU` / `SINGLEUSER`), returned `AccessDenied` on `/catalogue`, and failed to load the reader shell in automation. Current ingested Pearson passages = `0`, and `license_gate.py` blocks `pearson` and `SourceFormat.CATALOG_CARD`.
   - *Required change:* Enforce **Pearson Option C** as a hard boundary across `Phase 3`, `Phase 10 (D16)`, `Phase 11 (D17)`, and `Phase 12 (D18)`: ISBN-matched catalogue and reader-link metadata ONLY (`/wr/pdfviewer.html?subscriptionId=…#book/{id}/page/{n}`), zero full-text Pearson ingestion, and removal of `"ingestion_tier": "deep"` assumptions so Pearson remains `DISCOVERED` / `METADATA_ONLY`.

### 2.2 Re-Sequenced Phase 1–12 Release Gates

| Original Phase | Required Change / Pre-Condition | Blocking Baseline State |
|---|---|---|
| `Phase 1` (`D14 prep`) | Publish reconstructed `SHA256SUMS.json` (`117` files each) on a new HF branch (`sigir2027-verified-v5-1`); resolve Library digest-suffix naming (`3` skipped), `arctic_v5_safe_passages.meta.json` (`MISSING`), and verifier `doc_drift` (`UNKNOWN`). | Shipped HF `SHA256SUMS.json` stale (`109/110` paths moved in `graphier`; `3` unresolvable in `Library_books`). |
| `Phase 2` (`D14.11-B6`) | Enforce read-only V5 isolation (`V5ReadOnlyGraphAdapter`) and Pearson Option C (`METADATA_ONLY`). | Baseline CI red at `fe059e0`/`c5e0012` (`306` lint, `118` format, `1,137` mypy, `4` quality gates, `159` unit, `5` integration, `bandit` not run). |
| `Phase 3` (`D14.12-A`) | Decide Path A (OA ingest) vs Path B (80-source freeze) for `43` declared-only PDFs; lock single 12-domain map; unblock `4` zero-rights domains; backfill `65/75` attributions + `17,900` `document_id`s + `62` titles; lift CC-BY-4.0 policy hold separately from `19` rights holds. | `13,504` staged / `9,848` quarantined / `0` serving-eligible; `4` domains at `0` staged passages; `3` domains absent. |
| `Phase 4` (`D14.12-B`) | Verify evidence qualification (`quality_flags` + non-`PENDING` `quality_review`) and response-mode coverage (`modes 5, 8, 10` currently unemitted). | `0 / 23,352` evidence-qualified passages; `3 / 12` response modes never observed. |
| `Phase 5`–`6` (`D14.13`–`14`) | Untangle D10 36Q (freeze as deterministic regression; add missing expectation fields) from Day-6 36Q (`21/34` `DESCRIPTIVE_ONLY_NOT_A_BENCHMARK`; quarantine `#22`/`#24`). | `0/36` D10 answerability in V5; `#22`/`#24` leak into `Q39`/`Q49`. |
| `Phase 7` (`D14.15 24 unseen`) | Replace non-existent `"24 additional diagnostic challenges"` with a 24-item gap-filling suite covering the `3` absent + `4` zero-rights domains. | `"24 additional diagnostic challenges"` does not exist; `cikm_qa_pilot_candidates.jsonl` `MISSING`. |
| `Phase 9A` *(moved before Phase 8)* | Human-gold edge adjudication (e.g., ~300 pairs from `78,828` pairs / `1,728` slots) + Kùzu/JSONL concept reconciliation (`22,987` vs `51,842`). | `0` accepted semantic edges (`approved_slots=0`); `36/36` graph-on vs graph-off parity. |
| `Phase 8` (`D15`) | Implement **Arm C** + 4-arm runner; author `D15_EXPERIMENTAL_DESIGN_DRAFT.md`; evaluate on `≥ 160` stratified paired items (`≥ 40`/stratum, human-adjudicated), preserving `queries_heldout_50.json` (`n=12` abstention, `0/50` human). | Arm C unimplemented; `0/38` V5 answerability on `50Q`; `D15_EXPERIMENTAL_DESIGN_DRAFT.md` `MISSING`. |
| `Phase 9B`–`10` (`BIG TEST V2` / `D16`) | Cite only post-`9A` / post-`8` qualified metrics (`training_data/okf_test_pairs_v4_4.jsonl` `MISSING`, prior F1 unreproducible). | `0` serving-eligible passages; `0` human gold in baseline. |
| `Phase 11`–`12` (`D17` Demo / `D18`) | Resolve Vercel deployed commit SHA (`UNKNOWN`, `403` under `sigir1`), enforce Pearson Option C deep-link metadata only, and confirm CC-BY attribution before public serving. | Deployed Vercel SHA = `UNKNOWN`; `serving_eligible_passages = 0`. |

---

## 3. Runtime Surface Verification Matrix & Technical Checklists

*Inspection boundary: Static file inspection across `archipelago/`, `host_inference/`, `data/catalogs/`, and `tests/unit/` (`run_command` not used). Test pass statuses (`test_source_links.py`, `test_cross_system_integrity.py`) and workspace-absent V5 metrics (`18` active curriculum+subdomains, `20` V5 raw labels, `1,607` staged unmapped `Distributed Systems`) are marked user-reported or `UNKNOWN` from workspace files alone.*

### 3.1 Summary Verification Matrix

| # | Runtime Surface Requirement | Verified Code / Manifest Evidence | Verified Counts | Status | Primary Gaps / Runtime Caveats |
|---|---|---|---|---|---|
| 1 | **All Domains** (`12` canonical / `18` active curriculum+subdomains / `20` V5 raw labels) | `archipelago/corpus/catalog_types.py` (`L14-L27`), `docs/reports/d14/D14_CORPUS_V3_MANIFEST.json` (`L22-L23`, `L323-L468`), `host_inference/hostapp/routes/library.py` (`L70-L84`), `host_inference/engine/suggestions.py` (`L44-L187`), `host_inference/engine/evidence_selection.py` (`L80-L123`), `okf/graph/v5_readonly_adapter.py` (`L1-L35`), `archipelago/corpus/passage_rights_gate.py` (`L1-L34`) | `12` canonical domains in D14 (`68` OA docs, `11,768` passages, `12/12` covered); `7` Pearson catalog domains; `9` graph UI fallback domains; `5` V4.3 hardcoded keys; V5 (`18` curriculum+subdomains, `20` raw labels, `1,607` Distributed Systems staged unmapped): user-reported (`UNKNOWN` in workspace) | **PARTIAL / GAP** | `Automata Theory`, `Compiler Design`, `Information Security` absent in V5 (`2`, `3`, `4` docs in D14). `algorithms`, `data_structures`, `ML`, `AI` 100% quarantined in V5 via FIX01H. `Distributed Systems` (`1,607` staged) lacks a canonical key in `library.py`, `catalog_types.py`, `suggestions.py`. V5 graph disabled (`ARCHIPELAGO_V5_GRAPH_ENABLED=0`, `human_gold_qualified=False`). |
| 2 | **HF Books & Papers** (`Prataykarali/Library_books` @ `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`) | `archipelago/resolver/huggingface.py` (`L30-L36`, `L46-L71`, `L99-L167`), `host_inference/hf_revision.py` (`L8-L10`), `host_inference/fixtures/hf_files.json` (`L1-L90`), `host_inference/cache/hf_files.json` (`L1-L90`), `data/catalogs/hf_dataset_manifest.json` (`L1-L852`), `host_inference/engine/corpus_titles.py` (`L16-L158`), `host_inference/library_index.py` (`L177-L236`) | `105` files in `hf_dataset_manifest.json` (`33` books + `72` papers) at `0bd19a9b...`; `43` deduplicated titled OA docs (`17` OSTEP + `1` Deisenroth + `25` papers) + `9` `librarian_uploads` across `86` paths in `hf_files.json`; `62` untitled released docs (`15` books + `8` ACL + `32` LIPIcs + `7` Springer) | **VERIFIED (MANIFEST) / SYNC GAP** | `62` V5 documents lack entries in `corpus_titles.py::OPEN_CORPUS_TITLES` and `hf_files.json` (fall back to stem parsing). `host_inference/library_index.py::_load_hf_repo_map` reads `library_manifest.json` and falls back to `host_inference/cache/hf_files.json` (`86` legacy paths), not `hf_dataset_manifest.json` (`105` V5 paths). |
| 3 | **Exact-Page Redirects** (`#page=N` / `/api/page-view` / `/read`) | `archipelago/inference/evidence_contract.py` (`L47-L108`), `archipelago/inference/citations/__init__.py`, `part02_payloads.py` (`L38-L174`), `archipelago/inference/routes_page_view.py` (`L37-L304`), `host_inference/hostapp/routes/reader.py` (`L127-L144`, `L269-L327`, `L372-L563`), `host_inference/ui/reader.js` (`L26-L137`), `tests/unit/test_source_links.py` (`L1-L385`) | `25` unit test functions in `tests/unit/test_source_links.py` (user-reported `25/25 PASS`; not run); `MAX_REASONABLE_PAGE = 2500` in `reader.py` | **PASS (UNIT) / HOSTED CAVEAT** | `routes_page_view.py::_resolve_pdf_url` checks only local `PDF_DIR / doc_id` (`404` without local PDF or Kuzu chunk). Vercel (`host_inference/`) has no `pdfs/`; `/api/page-view` redirects (`302`) to `/read?doc=...&page=N#page=N`, and PDF.js streams `/papers/<path>` from HF (`12s` timeout). For the `62` new V5 docs absent from `DOCUMENT_PAGE_MAP` and `D14_SOURCE_INVENTORY.csv`, `reader.py` skips physical page clamping (`2500` cap). |
| 4 | **HF Spaces iframe & `spaces/` resolver + Pearson Option C** | `archipelago/resolver/huggingface.py` (`L241-L292`), `host_inference/hostapp/middleware.py` (`L51-L60`), `host_inference/library_registry.py` (`L1-L58`, `L109-L277`), `host_inference/remote_cache.py` (`L148-L182`), `archipelago/resolver/pearson.py` (`L16-L27`, `L244-L305`), `data/catalogs/pearson_bookshelf.json` (`L1-L571`), `host_inference/hostapp/routes/library.py` (`L308-L320`, `L385-L396`, `L575-L589`), `tests/unit/test_cross_system_integrity.py` (`L1-L184`) | `40` Pearson catalog titles (`total_books: 40`); `10`/`13`-char ISBN normalization; `7` test functions in `test_cross_system_integrity.py` + `25` in `test_source_links.py` (user-reported `PASS`; not run) | **PASS (PEARSON/RESOLVER) / CSP GAP (SPACES IFRAME)** | `huggingface.py` handles `hf://spaces/<owner>/<space>/<path>` (`p_type="space"`), but omits `reader_url` in the `hf://` return branch and hardcodes `tree/main` in HTTP fallback. `middleware.py` `frame-src` allows `https://huggingface.co` only — `https://*.hf.space` is **MISSING**, and no Spaces `<iframe>` exists in `host_inference/ui/*.html`. Pearson Option C (`isbn` + `id`/`slug` match) and `/page/{n}` anchors are wired across all `40` titles (`version=1.0.317.1`). |

### 3.2 Domain Taxonomy Breakdown & Technical Checks

- **D14 12-Domain Inventory (`archipelago/corpus/catalog_types.py:L14-L27`, `docs/reports/d14/D14_CORPUS_V3_MANIFEST.json:L323-L468`):** `Operating Systems` (`19` docs, `781` passages), `Database Systems` (`2` docs, `223` passages), `Data Structures & Algorithms` (`2` docs, `1,145` passages), `Computer Networks` (`3` docs, `455` passages), `Compiler Design` (`3` docs, `1,478` passages), `Automata Theory` (`2` docs, `725` passages), `Mathematics for ML` (`2` docs, `1,213` passages), `Probability & Statistics` (`2` docs, `1,058` passages), `Information Security` (`4` docs, `868` passages), `AI & Machine Learning` (`24` docs, `1,985` passages), `Software Engineering` (`3` docs, `887` passages), `Computer Architecture` (`2` docs, `950` passages). Total: `68` full-text OA docs, `11,768` passages.
- **Additional In-Code Domain Maps:** `library.py:L70-L84` (`12` keys: `os`, `dbms`, `dsa`, `net`, `cmp`, `aut`, `math`, `prob`, `sec`, `ai`, `se`, `coa`; unmatched → `"unknown"`); `suggestions.py:L44-L187` (`12` regex specs); `evidence_selection.py:L80-L123` (collapses `compiler design` + `automata theory` into `DOMAIN_COMPILERS`); `part05_payload.py:L39-L47` (`7` Pearson strings); `graph.py:L36-L59` (`9` UI labels + `"General Computer Science"`); `candidate_corpus.py:L10-L27` (`5` V4.3 keys).

- [ ] **SURF-DOM-01:** Map `Distributed Systems` (`1,607` staged concepts) to an explicit canonical key (`dist` or documented `os`/`net` split) in `catalog_types.py`, `library.py::CANONICAL_DOMAINS`, `suggestions.py::_KNOWLEDGE_AREA_SPECS`, and `evidence_selection.py::CANONICAL_DOMAIN_MAP`.
- [ ] **SURF-DOM-02:** Verify `ASPNES-DISTRIBUTED-SYSTEMS-2020.pdf` and `SPRINGER-DISTRIBUTED-DRL-SURVEY.pdf` (`hf_dataset_manifest.json:L10,L105`) route to a target domain rather than `"unknown"` in `library.py::_catalog_document_domain` (`L99-L186`).
- [ ] **SURF-DOM-03:** Reconcile V5 domain gaps against D14 V3 OA sources (`Automata Theory` `2` docs, `Compiler Design` `3` docs, `Information Security` `4` docs; replace quarantined `algorithms`/`data_structures`/`ML`/`AI` with FIX01H-cleared OA passages).
- [ ] **SURF-DOM-04:** Audit `20` V5 raw labels → `18` curriculum+subdomains → `12` (or `13`) canonical domains with zero unmapped labels before enabling `ARCHIPELAGO_V5_GRAPH_ENABLED`.
- [ ] **SURF-DOM-05:** Separate `DOMAIN_COMPILERS` and `DOMAIN_AUTOMATA` in `evidence_selection.py:L100-L103` if strict 12-domain isolation is required.

### 3.3 HF Books & Papers (`Prataykarali/Library_books` @ `0bd19a9b...`) Technical Checks

- `archipelago/resolver/huggingface.py:L34` and `host_inference/hf_revision.py:L8-L10` pin `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` (`DOCUMENTS_ROOT = "sigir2027_verified_v5/documents"`; `catalog_types.py:L12` references D10 parent `b0561c76a4c5a7a8cb1fe3bd91b389280d504cbd`).
- `hf_files.json` (`86` entries: `8` root mirror PDFs, `17` OSTEP chapters, `25` `books/papers/*.pdf` + `25` `papers/*.pdf`, `1` + `1` Deisenroth, `9` `books/librarian_uploads/*.pdf`) vs `hf_dataset_manifest.json` (`105` files: `33` books = `17` OSTEP + `1` Deisenroth + `15` new books; `72` papers = `25` titled + `8` `ACL-*` + `32` `LIPICS-*` + `7` `SPRINGER-*`).

- [ ] **SURF-HF-01:** Populate bibliographic metadata (`title`, `authors`, `year`, `domain`) for the `62` untitled V5 documents in `host_inference/engine/corpus_titles.py::OPEN_CORPUS_TITLES`.
- [ ] **SURF-HF-02:** Update `host_inference/library_index.py::_load_hf_repo_map()` (`L194-L228`) and `host_inference/cache/hf_files.json` / `library_manifest.json` to include all `105` `sigir2027_verified_v5/documents/` paths offline.
- [ ] **SURF-HF-03:** Confirm `books/librarian_uploads/` (`9` PDFs) stays excluded from `/api/library/data`, `/api/catalog/all`, `open_access` mode, and `hf_dataset_manifest.json` (`0` present).
- [ ] **SURF-HF-04:** Verify SHA-256 and `HF_LIBRARY_REVISION=0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` parity between `archipelago/resolver/huggingface.py` and `host_inference/hf_revision.py` on deploy.

### 3.4 Exact-Page Redirects, HF Spaces & Pearson Option C Technical Checks

- **Route & auth caveats:** `archipelago/inference/routes_page_view.py:L209` redirects to `/read/<encoded_doc_id>?page=N#page=N` (404 if local `PDF_DIR` and Kuzu `Chunk` are both absent), whereas `host_inference/hostapp/routes/reader.py:L299` redirects to `/read?doc=<encoded_doc_id>&page=N#page=N` and `hosted_paper` (`L451-L563`) streams HF PDFs within `HF_STREAM_TIMEOUT_SEC = 12` (`%PDF-` check). `middleware.py:L205-L207` gates `/read`, `/open/`, `/papers/`, `/pdfs/` under auth while `/api/page-view` remains public.
- **Reflowable UI caveat:** `host_inference/ui/pearson-handoff.js:L80` drops `/page/{targetPage}` on the client fallback URL when `book_type === "reflowable"`, whereas `remote_cache.py::pearson_page_url` and `archipelago/resolver/pearson.py::build_reader_url` retain `/page/{n}` when `book.reader_url` is returned by `/api/reader/info`.

- [ ] **SURF-LINK-01:** Verify `HF_TOKEN` and `HF_LIBRARY_REVISION=0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` are set in Vercel for `host_inference` so `/papers/<doc_path>` streams all `105` manifest PDFs within `12s`.
- [ ] **SURF-LINK-02:** Populate `page_count` metadata for the `62` new V5 docs so `reader.py::_validate_page_number` (`L140-L144`) does not fall back to `MAX_REASONABLE_PAGE = 2500`.
- [ ] **SURF-LINK-03:** Align `archipelago/inference/routes_page_view.py` with `evidence_contract._known_hf_pdf_keys()` when `PDF_DIR` is absent, and unify `/read?doc=...` vs `/read/<doc>` across both services.
- [ ] **SURF-SPACE-01:** Add `https://*.hf.space` to `CONTENT_SECURITY_POLICY` `frame-src` in `host_inference/hostapp/middleware.py:L58` before mounting any HF Spaces iframe (and verify upstream Space `X-Frame-Options` / CSP).
- [ ] **SURF-SPACE-02:** Decide whether `huggingface.py` `spaces/` resolver should emit an embed URL and include `reader_url` in the `hf://` branch (`L277-L292`), and fix `get_hf_repo_files()` (`L152`) so HTTP fallback honors `p_rev` instead of `tree/main`.
- [ ] **SURF-PEARSON-01:** Confirm production loads `source="huggingface"` (not `"local-fallback"`) so `pearson_eligibility()` validates against pinned `Prataykarali/Library_books@0bd19a9b...`, and re-run `pytest tests/unit/test_source_links.py tests/unit/test_cross_system_integrity.py` (`25` + `7` tests) in CI/shell after edits.

---

## 4. SIGIR 2027 6-Axis Readiness Checklist (30 Gates)

### Axis 1: IR Methodology & Statistical Rigor
*Gap: Held-out 50Q human grades and paired ablations are `MISSING` (`HANDOFF.md`, `D10_S4_FINAL_GO_HOLD.md`).*

- [ ] **IR-01 — Paired Significance Testing & Multiple-Comparison Correction**
  - *Scope:* Binary per-query outcomes (abstention correctness, claim support, retrieval hit@k, mode accuracy) and graded scores across system arms on the frozen evaluation query set (`N` currently `MISSING`).
  - *Exit criterion:* Paired McNemar's test (or exact binomial sign test for `b + c < 25`) for binary metrics and Wilcoxon signed-rank or paired permutation test for graded metrics; raw two-sided p-values, Holm-Bonferroni adjusted p-values (`alpha = 0.05`), and exact discordant counts `(b, c)` exported in a reproducible table.
- [ ] **IR-02 — Bootstrap 95% Confidence Intervals**
  - *Scope:* All headline IR effectiveness, faithfulness, abstention, and latency/cost metrics in manuscript tables and plots.
  - *Exit criterion:* Stratified or cluster-aware nonparametric bootstrap (`>= 10,000` resamples, fixed random seed logged) computes 95% percentile or BCa intervals alongside point estimates, with `N` per stratum stated explicitly.
- [ ] **IR-03 — Inter-Annotator Agreement (`Krippendorff's alpha >= 0.70`) & Adjudication Logs**
  - *Scope:* Independent double annotation on query-passage relevance, claim-level entailment/support, and graph prerequisite/edge validity (currently `MISSING` in `D10_S4_BEFORE_AFTER_REGRESSION.csv` / `D10_S4_AUTHOR_TEST_WORKSHEET.csv`).
  - *Exit criterion:* At least two blind domain-qualified annotators double-annotate the full evaluation set (or pre-registered stratified overlap `>= 25%`, minimum `100` items) with a written codebook; Krippendorff's `alpha >= 0.70` per label dimension (with confusion matrix), and 100% of disagreements adjudicated with timestamps prior to final scoring.
- [ ] **IR-04 — Strict Dev / Test Leakage Firewall**
  - *Scope:* Separation between dev tuning (`36` D10 diagnostics, `11` `tests/fixtures/extraction_probes.jsonl`, `dual_ingest_multisource_v2/v3` splits, `RES-*` routing in `intent.py` and `route_logic.py`) and the held-out test set.
  - *Exit criterion:* Automated leakage audit verifies zero exact/near-duplicate query overlap, zero document/passage ID overlap where document-disjoint splits apply, and zero tuning commits touching heuristic regexes, thresholds (`SEMANTIC_ANCHOR_THRESHOLD`, `REJECT_SIMILARITY_THRESHOLD`, `KILL_SWITCH_THRESHOLD`), or `RULES` in `response_policy.py` after test-set unsealing; signed leakage audit log archived.
- [ ] **IR-05 — Orthogonal Evaluation of Retrieval Relevance vs. Claim Entailment vs. Mode Selection**
  - *Scope:* `evidence_selection.py`, `math_guard.py` + `provenance.py` (`verify_claim_support`, `claim_support_status`), and `response_policy.py` (`ResponseMode` `1–12`).
  - *Exit criterion:* Separate metric families reported without conflation: (1) Retrieval relevance (precision/recall/nDCG@k/MRR vs human relevance), (2) Claim entailment & citation faithfulness (entailment rate, unsupported-citation rate, abstention F1), and (3) Mode selection accuracy (`12`-class confusion matrix vs gold `EvidenceProfile`, never using `claim_support_status` as a retrieval proxy).

### Axis 2: Corpus, Attribution & Legal Provenance
*Gap: `fix01h_source_processing_review_manifest.json` is `MISSING` in the repo; `65/75` V5 attribution deficit.*

- [ ] **CORP-01 — Reconciled Single-Source-of-Truth Source Registry**
  - *Scope:* Reconciling `D14_SOURCE_INVENTORY.csv` (`82` rows; `68` retrievable), `D10_S4_CANDIDATE_PASSAGE_MANIFEST.json` (`43` PDFs, `3,025` passages), `docmap.py`, and HF `Library_books` (`105` V5 docs).
  - *Exit criterion:* One reconciled manifest maps every `source_id`, `doc_id`, `sha256`, `page_count`, and `content_availability` (`FULL_TEXT_RETRIEVABLE`, `METADATA_ONLY_CATALOG_CARD`, `ACQUISITION_FAILED`) with zero orphan `doc_id`s; `paper_lecun1998_convnets` and `paper_rumelhart1986_backpropagation` excluded or re-acquired with verified hashes.
- [ ] **CORP-02 — License & CC-BY Attribution Compliance**
  - *Scope:* All `APPROVED_OA` sources in `D14_SOURCE_LICENSE_REGISTER.csv` (CC-BY-4.0, CC-BY-SA-4.0, CC-BY-3.0, CC-BY-NC-3.0, CC-BY-NC-SA-3.0/4.0, GFDL-1.2/1.3, MIT, Apache-2.0, PostgreSQL, Public Domain, IETF Trust, arXiv non-exclusive, Author Free Open) plus V5 `65/75` attribution backfill.
  - *Exit criterion:* Every served passage, UI card, evidence export (`engine/evidence_export.py`), and artifact bundle preserves author, title, canonical URL, license ID, and `attribution_notice`; `SA` and `NC` obligations respected; non-redistributable PDFs kept outside Git and blind bundles.
- [ ] **CORP-03 — Campaign / Profile Policy vs. Underlying License Separation**
  - *Scope:* `ARCHIPELAGO_ACCESS_PROFILE` (`open_access` vs `institutional` in `access_profile.py`) and `PassageRightsGate` (`production_mode` vs dev) vs `LicenseStatus` (`APPROVED_OA`, `PROHIBITED_COMMERCIAL`, `METADATA_ONLY` in `license_gate.py`).
  - *Exit criterion:* Legal license fields remain immutable source attributes independent of deployment policy (`open_access`, `PROHIBITED_BY_CAMPAIGN_POLICY`, `withdrawn`); no policy override can mark `PROHIBITED_COMMERCIAL` or `METADATA_ONLY` as `APPROVED_OA`.
- [ ] **CORP-04 — Zero Quarantined, Suppressed, or Excluded Passages in Serving & Eval**
  - *Scope:* `PassageRightsGate` (`FIX01H`), `SuppressionOverlay` (`FIX07/R05`, hardcoded `{"3854", "7675", "10008"}` in `state.py`), `CitationExclusion` (`FIX02B`), `LEVIN-DMOI3-2021` (`3` quarantined / `769` conditional), and `12` excluded commercial textbooks (`CLRS`, `Tanenbaum`, `Dragon Book`, `Silberschatz`, `Hopcroft`, `Ross`, `Stallings`, `Sommerville`, `Mano`, `Russell & Norvig`, Pearson holdings).
  - *Exit criterion:* Production `fix01h_source_processing_review_manifest.json` (`MISSING` in repo) and per-source quarantined passage ID sets are checked in or checksum-pinned; `ARCHIPELAGO_REQUIRE_RIGHTS_GATE=1` fails closed when absent; tests and eval pre-flight scans prove `0` quarantined, suppressed, withdrawn, or excluded-commercial passages in serving or eval pools.
- [ ] **CORP-05 — Pearson OD-2 Option C ISBN & Edition Boundary**
  - *Scope:* `host_inference/library_registry.py` (`normalize_isbn`, `pearson_eligibility`, `eligible_pearson_entries`) and `data/catalogs/pearson_bookshelf.json` (`40` entries).
  - *Exit criterion:* Every exposed card under `institutional` mode passes `pearson_eligibility()` (normalized 10/13-digit ISBN in pinned dataset + `id`/`slug` edition match); `0` full-text Pearson chunks in any index; `open_access` mode yields `pearson_books == 0` in `/api/readiness`.

### Axis 3: Graph Evidence & Negative Controls
*Gap: `0` accepted V5 semantic edges; `54` quarantined D10 edges; `lib-qwen:latest` extraction F1 = `0.125` < `0.35` gate.*

- [ ] **GRAPH-01 — Human-Validated Edge Promotion Gate**
  - *Scope:* Promotion of `CANDIDATE_SLOT` (V5) and `REQUIRES`/`UNLOCKS` (`okf_graph.db`) from staging to active navigation.
  - *Exit criterion:* Zero unreviewed SLM-extracted edges active; every promoted edge carries `graph_promotion_approved=true`, `graph_expansion_allowed=true`, `semantic_verified=true`, reviewer decision digest, and traceable `source` chunk/page provenance ID; `V5ReadOnlyGraphAdapter.approved_slot_count()` and `accepted_semantic_edges` match the signed human gold ledger.
- [ ] **GRAPH-02 — Directionality Accuracy for Prerequisite (`REQUIRES` / `ENABLES`) Edges**
  - *Scope:* Orientation contract (`target -> prerequisite` in `REQUIRES` vs `prerequisite -> target` in `UNLOCKS`/`ENABLES`; `citations.py:L129`, `structural.py:L73-89`, `response_templates_v2.py` T6).
  - *Exit criterion:* Orientation audit across 100% of promoted `REQUIRES` and `UNLOCKS`/`ENABLES` edges verifies zero reversed-dependency errors (cf. `minibatch_sgd -> sgd` defect in `S4_D2L_SCIENTIFIC_CORRECTION.md`); directionality precision reported separately from undirected pair F1.
- [ ] **GRAPH-03 — Mandatory Ablation Arms (Graph-Off, Unrestricted-Graph Arm B, CourseMapper-Retry Arm C)**
  - *Scope:* Head-to-head comparison under identical decoding (`REPLY_TEMPERATURE=0.2` or pinned), corpus snapshot, and query set: **Arm A** (Graph-Off / Corpus-Only), **Arm B** (Unrestricted-Graph without promotion gate / `V5ReadOnlyGraphAdapter`), **Arm C** (CourseMapper-style `RELATED` / `RELATED_TO` retry — currently unimplemented), and **Arm 4 / D** (`human_gold_qualified=True`, `NAVIGATION_ALLOWED_RELATIONS = {REQUIRES, ENABLES, USES, PART_OF, CONTRASTS_WITH}`, `PassageRightsGate -> SuppressionOverlay -> CitationExclusion`).
  - *Exit criterion:* All four arms run end-to-end with per-arm logs (`graph_enabled`, `graph_used`, `expansion_operations`, `accepted_semantic_edges`) and paired statistical tests (Axis 1) showing whether Arm 4 outperforms Arms A, B, and C without increasing hallucinated or reversed-edge claims.
- [ ] **GRAPH-04 — Structural Cycle, Self-Edge, Orphan & Quarantine Suppression Checks**
  - *Scope:* `scripts/validate_graph.py`, `okf/eval/structural.py` (`structural_audit`), and `UnifiedSafetyFilterChain` (`suppression_guard.py`).
  - *Exit criterion:* `structural_audit()` reports `0` self-edges, `0` directed cycles across `REQUIRES`/`UNLOCKS`/`ENABLES`, `0` broken endpoints, `0` edges missing `source`, and `0` leaked quarantined edges (`D10_S4_GRAPH_EDGE_QUARANTINE.csv` `54` rows + `quarantined_slot_ids` + `held_lexical_pair_keys`); CI `graph-integrity` passes.

### Axis 4: System & Demo Track Readiness (`D17`)
*Gap: `D17` acceptance artifacts are `MISSING`; remote Vercel parity previously diverged (`537` hosted vs `610` local concepts in `S4_ACADEMIC_AUTOMATION.md`).*

- [ ] **D17-01 — Live Streaming Framing & End-to-End Deadline Compliance**
  - *Scope:* `hostapp/routes/chat.py` (`\n[STREAM_START]\n`, `\n[STREAM_META:...]\n`, `\n[STREAM_DONE]\n`, `X-Accel-Buffering: no`) and `engine/llm.py` (`STREAM_CONNECT_TIMEOUT_SECONDS=5`, `STREAM_FIRST_TOKEN_TIMEOUT_SECONDS=6`, `STREAM_READ_TIMEOUT_SECONDS=10`, `PRE_FIRST_TOKEN_BUDGET_SECONDS=12.0`, `STREAM_TOTAL_DEADLINE_SECONDS=45`).
  - *Exit criterion:* Live streaming test verifies progressive rendering, valid JSON head + `[STREAM_META]` + `[STREAM_DONE]`, `visible_ttft_ms` / `provider_ttft_ms` within SLA, and explicit UI termination on `truncated_token_limit`, `incomplete_eof`, and `stream_deadline_exceeded`.
- [ ] **D17-02 — Post-Generation Citation Scrubbing & Closed-World Enforcement**
  - *Scope:* `citation_format.py` (`assign_canonical_citations`, `validate_response_citations`), `math_guard.py` (`strip_unsupported_citations`, `verify_claim_support`), and `response_scrubber.py` (`scrub`).
  - *Exit criterion:* Adversarial probes confirm out-of-set `[S#]`/`[P#]` markers and out-of-registry `doc_id`s are stripped, `UNREPAIRABLE` outputs downgrade to `ABSTENTION` (mode `11` / `T10`), and internal `"passage"` jargon is scrubbed while `protected_titles` stay intact.
- [ ] **D17-03 — Exact-Page Deep-Links & Physical-vs-Printed Page Fidelity**
  - *Scope:* `hostapp/routes/reader.py` (`/api/page-view`, `/read`, `/api/reader/info`, `/papers/<doc_path>`), `provenance.py` (`DOCUMENT_PAGE_MAP`, `printed_to_pdf_page`), and `tests/unit/test_source_links.py`.
  - *Exit criterion:* Clicking verified full-text citations opens exact `#page=N` or canonical OA anchors with `%PDF-` / HTTP 200; offset docs (`deisenroth_math_for_ml.pdf` `-16` / `417` pages, `hochreiter1997_lstm.pdf` `+1734`) display both `PDF p.` and `printed p.`; out-of-bounds pages, TOC stubs, and `METADATA_ONLY` holdings return non-clickable cards / `404` JSON (`reader_resolvable: false`).
- [ ] **D17-04 — Honest Abstention UI (`T10` / `ABSTAINED` / `UNAVAILABLE_OR_UNCERTAIN`)**
  - *Scope:* Out-of-domain queries, unindexed concepts, zero-safe-passage responses (`UnifiedSafetyFilterChain` → `STATUS_ABSTAINED`), and withdrawn sources (`withdrawn_notice` in `withdrawal.py` / `answer.py`).
  - *Exit criterion:* Live demo renders explicit abstention copy (`ResponseMode.ABSTENTION` / `T10` or `withdrawn_notice`), disables `render_graph` (`anchor_concept: null`), sets `follow_up_eligible: false`, and emits zero fabricated citations or fallback cards.
- [ ] **D17-05 — Partial, Ambiguous & Conflicting Evidence UI (`T7` / `T8` / `T9` / Clarification)**
  - *Scope:* `signal_producers.py` (`detect_ambiguity`, `detect_conflict`, `detect_adjacency`), `response_templates_v2.py` (`T7`, `T8`, `T9`, Mode `12`), and `host_inference/ui/` Inspector panel.
  - *Exit criterion:* Walkthrough exercises one turn each for `PARTIAL_SUPPORT` (`T8`), `CONFLICT` (`T9` with `CONDITION_TOKENS`), `QUALIFIED_EXPLORATION` (`T7`), and `CLARIFICATION` (Mode `12`), with matching Inspector `evidence_state`, `source_kind`, `claim_support.status`, and `signals`.
- [ ] **D17-06 — Vercel / Hugging Face Pinned Artifact Parity**
  - *Scope:* `hf_revision.py`, `corpus_bootstrap.py`, `/api/readiness`, and deployed Vercel/Docker instances.
  - *Exit criterion:* Deployed `/api/readiness` returns `ok: true`, `corpus.full: true` (not `fixture`), and exact `graph_version`, `corpus_sha256`, and `release_sha` matching the frozen bundle (`0` drift; deployed SHA currently `UNKNOWN`).
- [ ] **D17-07 — Provider Failover, Timeout & Rate-Limit Resilience**
  - *Scope:* `xkiro` → `nvidia` (`NVIDIA_ACTIVE_FALLBACK_MODEL` 404/410 retry) → `provider_unavailable_fallback` in `llm.py` and `answer.py`; `429 Retry-After` and `409 duplicate_request` in `chat.py`.
  - *Exit criterion:* Fault-injection tests pass: primary failure fails over within `12s`, total provider outage serves grounded deterministic draft or honest abstention, and zero stack traces or empty `200` bubbles reach the UI.

### Axis 5: Double-Blind Anonymization & Ethics / Broader Impact
*Observed leak inventory in inspected files: `Prataykarali`, `/home/pratay-karali/...`, `UEM Kolkata`, `UEMK`, `IEM`, `Institute of Engineering & Management Trust`, `uemk-opac.l2c2.co.in`, `iemcrp.com`, `archipelago-6383`, `archipelago-archipelago-6383.vercel.app`, `archipelago-blond.vercel.app`, `archipelago-gekz67pgk-archipelago-6383.vercel.app`, `dpl_*`, `antideploy.com`.*

- [ ] **ANON-01 — Author Names, Handles & Local Filesystem Paths Stripped**
  - *Scope:* Manuscript PDF, appendices, artifact tarball, commit metadata, PDF XMP metadata, and logs.
  - *Exit criterion:* Case-insensitive regex scan returns `0` hits for author names, emails, `/home/pratay-karali` (or `/home/<user>` / `/Users/<user>`), and local hostnames; `pdfinfo` / `exiftool` shows empty/anonymous `Author`, `Creator`, `Producer`.
- [ ] **ANON-02 — Institutional References (`UEM Kolkata` / `IEM`) Removed**
  - *Scope:* `pearson_connector.py`, `pearson_bookshelf.json`, `answer.py`, `test_source_links.py`, `access_profile.py`, `docs/reports/`.
  - *Exit criterion:* Automated grep returns `0` matches for `UEM`, `UEMK`, `Kolkata`, `IEM`, `Institute of Engineering`, `uemk-opac`, `l2c2`, `iemcrp`; placeholders use generic labels (e.g., `"Institutional Library Catalog"`).
- [ ] **ANON-03 — Repository URLs, Hugging Face Slug (`Prataykarali`), and Cloud IDs Stripped**
  - *Scope:* GitHub/GitLab URLs, `Prataykarali/Library_books`, `Prataykarali/graphier`, Vercel IDs (`archipelago-6383`, `*.vercel.app`, `dpl_*`), `antideploy.com` (`hostapp/config.py`), Supabase refs, job UUIDs, Pearson `subscriptionId` UUIDs.
  - *Exit criterion:* Automated grep returns `0` matches across blind PDF and anonymous reproducibility zip/link; any live `D17` review demo uses an anonymized domain with zero institutional branding.
- [ ] **ANON-04 — Zero Credentials or PII in Code, Logs, or Artifacts**
  - *Scope:* `.env`, `host_inference/.env`, `evidence_export.py` (`scrub_sensitive_object`), `log_redaction.py`, and CI `secret-scan`.
  - *Exit criterion:* `detect-secrets` and pattern scans (`Bearer`, `eyJ...`, `hf_`, `sk-`, `gsk_`, `AIza`, `nvapi-`, `SUPABASE_*_KEY`, `XKIRO_API_KEY`, `APIFY_TOKEN`, `PEARSON_ACCOUNT_PASSWORD`) report `0` findings across manuscript, bundle, trace exports, and git tree.
- [ ] **ANON-05 — Ethics, Licensing & Broader Impact Statement**
  - *Scope:* Manuscript Ethics, Copyright & Limitations section covering commercial non-redistribution (OD-2 Option C), `robots.txt` / ToS (`fetch_policy.py` default-deny), SLM extraction risks (`lib-qwen` `0.125` F1), and annotator protocol (IRB exemption/consent, compensation/role, zero student PII).
  - *Exit criterion:* Explicit Ethics & Broader Impact section + completed SIGIR/ACM ethical-considerations checklist included within CFP page rules.

### Axis 6: ACM `sigconf` Manuscript & Reproducibility Artifact (`D18`)
*Gap: `sigconf` manuscript, `D18` reproducibility README/SHA-256 table, and verified SIGIR 2027 CFP page limits are `MISSING` / `UNKNOWN`.*

- [ ] **D18-01 — ACM `sigconf` Template & SIGIR 2027 Track Page-Limit Compliance**
  - *Scope:* `\documentclass[sigconf,review,anonymous]{acmart}` for Research Full, Short, or Demo (`D17`) track.
  - *Exit criterion:* Verified SIGIR 2027 CFP page limits recorded in build manifest (`UNKNOWN` currently); LaTeX builds with `0` undefined references (`??`), `0` overfull `\hbox` > 5pt warnings, CCS Concepts + Keywords populated, and page count within track limit.
- [ ] **D18-02 — Frozen Dataset, Corpus, Graph & Query SHA-256 Manifest Table**
  - *Scope:* Cryptographic pinning for source inventory/license register, passage index JSONL (`93f6db39...2e52` V2; `90262625...46e7` V5), graphs (`okf_graph.json`, V5 Kùzu DB, quarantine ledgers), frozen dev/test query sets + gold annotations (`MISSING`), and anonymous code/Docker digest.
  - *Exit criterion:* Manuscript appendix and `SHA256SUMS.txt` map every artifact to file count, record count, license status, and 64-char SHA-256; `sha256sum -c SHA256SUMS.txt` passes 100% in a clean environment.
- [ ] **D18-03 — Reproducibility Artifact README & Clean-Room Execution Script**
  - *Scope:* Anonymized `ARTIFACT_README.md` + one-command reproduction script/Makefile/Docker target covering setup, offline tests, `validate_graph.py` / `structural_audit`, 4-arm ablations, statistical tests + bootstrap CIs, and `D17` demo startup.
  - *Exit criterion:* Independent reviewer in a clean container/venv can verify SHA-256 digests, run offline checks, and regenerate every paper table and figure without local paths or private tokens.
- [ ] **D18-04 — Zero Fabricated Numbers & Claim-to-Artifact Traceability Audit**
  - *Scope:* Every number, count, percentage, p-value, CI, latency, model version, and example in manuscript, figures, demo UI, and README.
  - *Exit criterion:* Line-by-line Claim-to-Artifact Traceability Table maps 100% of numeric claims to a checked-in script output, JSON/CSV artifact, or verified test log; `0` unverified or placeholder values remain at freeze.

---

## 5. PaperOrchestra (`google-research/paper-orchestra`) D16–D18 Pipeline

```mermaid
flowchart LR
    F["Frozen Artifacts + SHA-256 Manifests<br/>(REMEDIATION_BASELINE.md, provenance_v5.json,<br/>RELEASE_VERIFIER_FULL.json, BIG TEST V2 [MISSING],<br/>D14-N Matrix [MISSING])"]
    A1["Agent 1: Outline Generation<br/>(D16 -> 16-Section sigconf Outline)"]
    A2["Agent 2: D14-N Literature & Citation<br/>(D16 -> Verified BibTeX + Comparison Matrix)"]
    A3["Agent 3: Parallel Section Drafters<br/>(D17 -> Claim-Bound Draft Sections)"]
    A5["Agent 5: Code-Rendered Figures<br/>(D17 -> SHA-Stamped Plots & Mermaid)"]
    A4["Agent 4: Adversarial Refinement<br/>(D18 -> EGM Goldfish + Reversion Guardrails)"]
    G["SIGIR Manuscript Gate<br/>(0 Unverified Claims, 0 Synthetic Keys)"]

    F --> A1
    F --> A2
    F --> A5
    A1 --> A3
    A2 --> A3
    A5 --> A3
    A3 --> A4
    A5 --> A4
    A4 -->|"FAIL: Revert Edit"| A3
    A4 -->|"PASS"| G
```

### 5.1 Agent 1 — 16-Section SIGIR `sigconf` Outline (Phase D16)

| # | SIGIR `sigconf` Section | Primary Content Scope | Bound Frozen Artifact(s) | Current Gate Status |
|---:|---|---|---|---|
| 1 | Abstract | Problem statement, evidence-bounded architecture, headline measured numbers only | `provenance_v5.json`, `RETRIEVAL_BENCHMARK_REPORT` | **BLOCKED** (`RETRIEVAL_BENCHMARK_REPORT` `MISSING`) |
| 2 | Introduction & Contributions | Rights-gated, claim-separable retrieval; non-overclaiming contribution list | `okf/evidence_bounds/states.py`, `provenance_v5.json` | Ready for scope; metrics **BLOCKED** |
| 3 | Problem Formulation: Evidence-Bounded Retrieval | Formal separation of $S_V(v)$, $S_E(e)$, $S_Q(q, R_k)$, `CoverageScope`, `AnswerabilityDecision` | `okf/evidence_bounds/states.py`, `okf/evidence_bounds/policy.py` | **READY** (code-grounded) |
| 4 | Related Work: Educational KGs & Prerequisite Extraction | Comparison vs `LectureBank`, `Prerequisite-Relation extraction`, `CourseMapper`, `KnowLP` | `D14-N` literature matrix + verified `.bib` | **BLOCKED** (`D14-N` artifact `MISSING`) |
| 5 | Related Work: Provenance-Aware & Explainable GraphRAG | Comparison vs `EduChatQA`, `XGraphRAG`, `GraphRAGProv` | `D14-N` literature matrix + verified `.bib` | **BLOCKED** (`D14-N` artifact `MISSING`) |
| 6 | Corpus Acquisition, Licensing & Eight-Population Funnel | `105` declared → `80` ingested (`23,352` passages) → `13,504` dev-staged / `9,848` quarantined → `0` serving-eligible; `20` raw vs `12` canonical domains | `provenance_v5.json`, `fix01h_passage_processing_manifest_df71639ef28821e2.json`, `RELEASE_VERIFIER_FULL.json` | **READY** (all counts verified) |
| 7 | Evidence-Qualified Knowledge Graph Schema | 6-table Kùzu V5 schema (`CandidateConcept` `22,987`, `CandidatePair` `78,828`, `CANDIDATE_SLOT` `945,936`, `approved_slots = 0`) + single-direction `okf/evidence_bounds/schema.py` | `private_structural_candidate_graph_05b00dabb29621f2.kuzu`, `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json`, `okf/evidence_bounds/graph.py` | **READY** (`0` accepted edges disclosed) |
| 8 | Unified Safety Filter Chain & Read-Only Graph Adapter | `PassageRightsGate` → `SuppressionGuard` → `CitationExclusion`; `V5ReadOnlyGraphAdapter` (`NAVIGATION_ALLOWED_RELATIONS` excluding `RELATED_TO`) | `archipelago/inference/five_arm_retrieval.py`, `okf/graph/v5_readonly_adapter.py` | **READY** (code-grounded) |
| 9 | Four-Arm / Five-Arm Retrieval & Post-Abstention Policy | 5 retrieval arms (`bm25_only`, `dense_only`, `hybrid_rrf`, `graph_assisted`, `graph_disabled_ablation`) + 4 post-abstention policy arms (`A–D`) | `archipelago/inference/five_arm_retrieval.py`, `okf/evidence_bounds/policy.py` | Partial (**Arm C not implemented**; Arm D gated) |
| 10 | Experimental Setup, Leakage Controls & Split Isolation | `D14` 4-tier quarantine, Day-6 `#22`/`#24` overlap disclosure, `queries_heldout_50.json` vs `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` | `D14_BENCHMARK_ISOLATION_CONTRACT.md`, `DAY6_CONTAMINATION_EXCLUSIONS.md`, `D14_BENCHMARK_EXPOSURE_AUDIT.json` | **READY** (`0/38` V5 answerability disclosed) |
| 11 | Main Retrieval Benchmark Results (5-Arm) | Paired metrics (`MRR`, `nDCG@5`, `Recall@5`, latency) on aligned corpus + human qrels | `RETRIEVAL_BENCHMARK_REPORT` | **BLOCKED** (`MISSING`; `0/731` human qrels) |
| 12 | Post-Abstention Navigation Ablation (4-Arm Paired) | Paired comparison across Arms `A/B/C/D` on abstention-eligible items | 4-arm paired output JSON/CSV | **BLOCKED** (`MISSING`; Arm C unimplemented; `0` accepted edges) |
| 13 | Engineering Diagnostics & System Integrity Audits | CI baseline, `RELEASE_VERIFIER_FULL.json`, D10 36Q diagnostics, Day-6 `21/34` descriptive run (separated from research benchmarks) | `RELEASE_VERIFIER_FULL.json`, `GA_GB_GD_RECEIPT.md`, `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` | **READY** (marked non-benchmark) |
| 14 | Demo System Architecture & Reproducibility Artifacts | Local vs hosted inference (`host_inference/`), pinned HF revisions, Vercel SHA (`UNKNOWN`) | `REMEDIATION_BASELINE.md` §§2–3, `host_inference/hf_revision.py` | **READY** (Vercel SHA `UNKNOWN`) |
| 15 | Limitations, Threats to Validity & Unresolved Discrepancies | Corpus/query mismatch (`0/38`), `22,987` vs `51,842` concept discrepancy (`UNKNOWN`), `65/75` attribution gap, `0` `evidence_qualified_passages` | `provenance_v5.json`, `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md` | **READY** |
| 16 | Conclusion & Release Checklist | Verifiable artifact inventory, SHA-256 manifest, ethical/licensing compliance | `REMEDIATION_BASELINE.md`, `provenance_v5.json` | **READY** after Sections 1, 4, 5, 11, 12 unblock |

### 5.2 Agent 2 — `D14-N` Literature & Zero-Hallucination Citation Protocol (Phase D16)

All 7 named comparison systems have no checked-in bibliographic metadata or quantitative baseline table in inspected repo paths (`MISSING / UNKNOWN` until ingested from an authoritative registry: ACL Anthology, ACM DL, IEEE Xplore, Crossref, or arXiv API):

| System | BibTeX Key & Metadata Status | Axis 1: Corpus Rights & Attribution Gate | Axis 2: Channel-Separated Evidence ($S_V, S_E, S_Q$) | Axis 3: Typed Directed Relations & Acyclicity | Axis 4: Abstention & Post-Abstention Navigation | Axis 5: Leakage & SHA-256 Reproducibility Contract |
|---|---|---|---|---|---|---|
| **Archipelago (This Work)** | Verified in repo (`sigir/vercel-layout-v1` @ `fe059e0`) | Enforced (`fix01h`: `13,504` staged / `9,848` hold; `production_authorized=false` on `23,352`) | Enforced (`okf/evidence_bounds/states.py`: `3` channels, `5` `EvidenceState`s, `3` `CoverageScope`s) | `8` `RelationshipType`s; single stored direction + derived reverse view; cycle & direction-inconsistency detection (`graph.py`); `0` accepted V5 edges | `ANSWER` / `PARTIAL` / `ABSTAIN`; Arm D (`NAVIGATION_ALLOWED_RELATIONS`, excludes `RELATED_TO`), gated on `human_gold_qualified` | SHA-256 pinned HF revisions + `D14_BENCHMARK_ISOLATION_CONTRACT.md` |
| **LectureBank** | `MISSING` (title, authors, year, venue, DOI `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| **Prerequisite-Relation extraction** | `MISSING` (target paper(s) unspecified; fields `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| **EduChatQA** | `MISSING` (title, authors, year, venue, DOI `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| **CourseMapper** | `MISSING` (title, authors, year, venue, DOI `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` (`v5_readonly_adapter.py:30-31` notes Arm C = CourseMapper-style `RELATED_TO` retry; **Arm C unimplemented**) | `UNKNOWN` | `UNKNOWN` |
| **KnowLP** | `MISSING` (title, authors, year, venue, DOI `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| **XGraphRAG** | `MISSING` (title, authors, year, venue, DOI `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |
| **GraphRAGProv** | `MISSING` (title, authors, year, venue, DOI `UNKNOWN`) | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` | `UNKNOWN` |

Agent 2 requires 4 deterministic checks before emitting `references.bib` and `D14_N_LITERATURE_MATRIX.json`: (1) immutable registry source record (`fetched_at_utc`, `source_url`/`doi`), (2) byte-for-byte `title`/`author`/`year`/`venue` match, (3) SHA-256 key-to-prose binding (`[CITATION_MISSING: <system_name>]` on failure), and (4) claim fidelity bound to verified paper sections or repository files.

### 5.3 Agents 3, 4 & 5 — Section Drafting, Adversarial Refinement & Code-Rendered Figures (Phases D17–D18)

- **Agent 3 (Parallel Section Drafters, D17):** Operates over read-only frozen JSON manifests (`provenance_v5.json`, `cumulative_passages.jsonl`, `fix01h_passage_processing_manifest`, `fix07_00_semantic_quarantine_ledger`, `private_structural_candidate_graph*.kuzu`, `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`, `day6_golden_queries.json`, `queries_heldout_50.json`, `RELEASE_VERIFIER_FULL.json`; rejects `MISSING` `RETRIEVAL_BENCHMARK_REPORT` & 4-arm paired JSON/CSV). Enforces `<section>.claims.json` SHA-256 bindings, population non-conflation (`105` declared vs `548` discovered vs `23,352` ingested vs `13,504` dev-staged vs `0` evidence-qualified vs `0` serving-eligible), corpus-identity isolation (`okf_graph.json` `610` concepts / `775` passages vs V5 `23,352` passages), and `[PENDING_FROZEN_ARTIFACT: <artifact_name>]` placeholders.
- **Agent 4 (Adversarial Refinement, D18):** Pairs EGM Goldfish lenses (`egm-codebase-details`, `egm-design`, `egm-style`, `egm-comprehension`, `egm-structural`) with a pre-commit Python/regex reversion gate covering: (1) banned puffery denylist (`seamless`, `robust`, `brilliant`, `state-of-the-art`, `cutting-edge`, `revolutionary`, `effortless`, `holistic`, `superior`, `groundbreaking`, `unprecedented`, or uncalibrated `significant`), (2) ungrounded number detector, (3) synthetic citation detector, and (4) Tier 1 quarantine boundary guard (`queries_heldout_50.json`, `qrels.tsv`, `passage_qrels.json`, `worksheets/*.csv`, `human_annotation_worksheet.json`, `REMEDIATION_BASELINE.md` checksums).
- **Agent 5 (Code-Rendered Figures, D17):** Scripts under `scripts/paper/render_*.py` (`MISSING` at baseline) refuse execution on SHA-256 mismatch and emit `<figure_id>.meta.json` sidecars:

| Figure ID | Artifact Type | Frozen JSON Input(s) | Current Status |
|---|---|---|---|
| `fig1_corpus_funnel` | `matplotlib` horizontal funnel / stacked bar | `docs/releases/v5/provenance_v5.json` (`tiers`, `populations`, `by_release_label`) | **RENDERABLE NOW** (inputs frozen; script `MISSING`) |
| `fig2_release_integrity` | `matplotlib` status matrix / bar chart | `RELEASE_VERIFIER_FULL.json` + `CHECKSUM_MANIFEST_RECONCILIATION.json` | **RENDERABLE NOW** (inputs frozen; script `MISSING`) |
| `fig3_safety_chain_arch` | Mermaid (`mmd` → SVG/PDF) | `five_arm_retrieval.py`, `v5_readonly_adapter.py`, `okf/evidence_bounds/{states,policy}.py` | **RENDERABLE NOW** (code-verified; diagram file `MISSING`) |
| `fig4_five_arm_retrieval` | `matplotlib` grouped metric + CI plot | `RETRIEVAL_BENCHMARK_REPORT` (frozen JSON) | **BLOCKED** (`RETRIEVAL_BENCHMARK_REPORT` `MISSING`) |
| `fig5_four_arm_paired` | `matplotlib` paired outcome / abstention recovery plot | 4-arm paired output JSON (`n >= 40` abstention-eligible target) | **BLOCKED** (4-arm paired outputs `MISSING`; Arm C unimplemented) |

### 5.4 PaperOrchestra Pipeline Gate Checklist (Phases 10–12 / D16–D18)

- [ ] **D16.1 — Frozen Input Lock:** Verify `REMEDIATION_BASELINE.md`, `provenance_v5.json`, `RELEASE_VERIFIER_FULL.json`, and `BIG TEST V2` outputs (`RETRIEVAL_BENCHMARK_REPORT` [`MISSING`], 4-arm paired JSON [`MISSING`]) match recorded SHA-256 digests.
- [ ] **D16.2 — Agent 1 (16-Section `sigconf` Outline):** Generate outline mapping every section to a frozen artifact SHA-256; mark unmeasured/missing gates (`evidence_qualified_passages=0`, `accepted_semantic_edges=0`, Vercel SHA=`UNKNOWN`) explicitly.
- [ ] **D16.3 — Agent 2 (`D14-N` Literature & BibTeX Lock):** Populate verified metadata (`title`, `authors`, `year`, `venue`, `doi_or_url`) for `LectureBank`, `Prerequisite-Relation extraction`, `EduChatQA`, `CourseMapper`, `KnowLP`, `XGraphRAG`, `GraphRAGProv` into `D14_N_LITERATURE_MATRIX.json` and SHA-locked `references.bib` (`0` unverified BibTeX entries).
- [ ] **D17.1 — Agent 5 (Code-Rendered Figures):** Run deterministic `scripts/paper/render_*.py` against frozen JSONs (`RELEASE_VERIFIER_*.json`, `provenance_v5.json`, `RETRIEVAL_BENCHMARK_REPORT`, 4-arm paired JSON) and emit `<fig>.meta.json` SHA-256 sidecars.
- [ ] **D17.2 — Agent 3 (Parallel Section Drafting):** Draft sections bound to `<section>.claims.json` sidecars; reject any prose number without a traceable SHA-256 artifact path or with conflated corpus populations.
- [ ] **D18.1 — Agent 4 (Adversarial Refinement & Reversion Guardrail):** Run EGM Goldfish + reviewer simulation; enforce engineering-vs-benchmark separation (`D10 36Q` / `Day-6 21/34` non-benchmark), verify `0` banned adjectives, and auto-revert ungrounded edits.
