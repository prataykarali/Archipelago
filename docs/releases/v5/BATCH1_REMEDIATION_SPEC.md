# Batch 1 Remediation Specification & Batch 2 Execution Plan

- **Document Path:** [BATCH1_REMEDIATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/BATCH1_REMEDIATION_SPEC.md)
- **Date:** 2026-12-13
- **Research Branch:** `sigir/vercel-layout-v1` (Batch 1 commits `c04eb4c`, `b996491`, `7e6615f`, `c5dc90e` ahead of baseline `fe059e0`)
- **Production Branch:** `origin/session3-stable` (`4c8f6e901fd6a70a01ce085d9581795e681e7a95`, isolated; zero SIGIR commits)
- **Audited Release:** `460654496f423d88` (`FIX01H_V1`)
- **Status:** Batch 1 diagnostics, Phase A, candidate HF branch verification (`7e6615f`), and exact-page redirect repairs complete; Batch 2 blocked pending escalated Author Decision Gates 1–6 (`ESCALATE`).

---

## Feature Specification & Architecture

### 1. Problem Statement & Verified Baseline Invariants

The V5 research release (`460654496f423d88`) stores real extracted files, passages, embeddings, and structural Kùzu tables, but none of its corpus passages or graph edges are qualified for serving or research claims. Batch 1 established the following verified baseline invariants without mutating the corpus, graph, rights flags, or protected evaluation sets:

#### 1.1 Source Control & Hugging Face Release Invariants

| Component | Verified Value | Reference |
|---|---|---|
| Baseline code commit (pre-Batch 1) | `fe059e0c24b6b6f3de54130d77cca1e0522bbd57` (code `c5e0012`) | [REMEDIATION_BASELINE.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_BASELINE.md) |
| Batch 1 commits | `c04eb4c` (baseline/changelog), `b996491` (Phase A + exact-page redirects), `7e6615f` (`sigir2027-verified-v5-1` 116/116 PASS receipt), `c5dc90e` (Batch 1 diagnostics, fallback audit, live Vercel check, SIGIR checklist) | [HEAD](file:///home/pratay-karali/Desktop/archipelago/.git/logs/HEAD#L278-L281) |
| Remote branches (`origin/*`) | `24` branches + `origin/HEAD` (`12` merged into `origin/sigir/vercel-layout-v1`, `12` unmerged incl. `session3-stable`) | [packed-refs](file:///home/pratay-karali/Desktop/archipelago/.git/packed-refs) |
| `Prataykarali/Library_books` (private) | Pinned `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` (`main` = `sigir2027-layout-v1`); `524` total files (`0.81 GB`), `117` in `sigir2027_verified_v5/` | [hf_revision.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hf_revision.py) |
| `Prataykarali/graphier` (private) | Pinned `3aa89d8875c9ad673ee86c39b76fb15b57399efe` (`main` = `sigir2027-layout-v1`); `543` total files (`7.77 GB`), `117` in `sigir2027_verified_v5/` | [hf_revision.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hf_revision.py) |
| Frozen corpus (`cumulative_passages.jsonl`) | SHA-256 `902626255e9647212a0dd326d00b3da8a615d11bbf691a11cd0a66a93b0646e7` (`23,352` passages) | [provenance_v5.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/provenance_v5.json#L5-L6) |
| Embeddings (`arctic_v5_safe_passages.npy`) | SHA-256 `4aea0f9268ccab6e612d9d934352b54b722b9a107db6eda4e1c440d6e66f613e` (`13504 x 768`, `<f4`); `meta.json` `MISSING` | [RELEASE_VERIFIER_FULL.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json#L71-L75) |
| Kùzu DB (`private_structural_candidate_graph_05b00dabb29621f2.kuzu`) | SHA-256 `05b00dabb29621f2db5a3035a88f05e2b6d53b573412eaefbaa5eb1869d0bd0c` | [REMEDIATION_BASELINE.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_BASELINE.md#L45) |
| Protected eval (`queries_heldout_50.json`) | SHA-256 `9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a` (`50` items: `38` supported, `12` unsupported) | [REMEDIATION_BASELINE.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_BASELINE.md#L49) |
| Dev 36Q (`D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`) | SHA-256 `c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99` (`36` cases) | [REMEDIATION_BASELINE.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_BASELINE.md#L50) |

#### 1.2 CI, Deployment & Database Baseline

- **CI Suite (at `c5e0012`):** The research branch was already red prior to remediation: `ruff check` exit `1` (`306` pre-existing errors, `0` in G-A/B/D files), `ruff format --check` exit `1` (`118` files), `mypy` exit `1` (`1,137` errors across `230` files, `0` in `archipelago/release`), `scripts/quality_gate.py` exit `1` (`4` pre-existing gates failed), `tests/unit` (`-k "not test_heavy_gpu"`) exit `1` (`159` failed, `2,795` passed, `13` skipped, `22` errors), `tests/integration` exit `1` (`5` failed, `57` passed), `scripts/validate_graph.py` exit `0` (`610` nodes, `1,988` edges on `okf_graph.json`), and `bandit` not installed (`not run`). See [GA_GB_GD_RECEIPT.md](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/GA_GB_GD_RECEIPT.md#L45-L60).
- **Vercel Deployment Parity (`DIVERGENT`):** Live SIGIR deployment is verified at `https://archipelago-sigir.vercel.app/` (`sigir1` team / `archipelago-sigir`, `id = dpl_GQYKdvMiGFPd76Sr675gLiP42v62`, `readyState = READY`, `meta = null`), where `/api/library/data` serves `105` `sigir2027_verified_v5/documents/...` paths while `/api/health` reports `release_sha = 10773fbeb9ec67fa855f8ad718fcd006b1288b1f` (not an ancestor of `sigir/vercel-layout-v1`), `concepts = 631` (`graph_version = 939cc30a68cb`), and `candidate_passages = corpus_v4_3_minimum_retest_candidate` (`364` passages / `7` docs). Legacy [.vercel/repo.json](file:///home/pratay-karali/Desktop/archipelago/.vercel/repo.json) still points to `prj_yVvxBExHYiLa67oqnABK2vW9FfCS` (`archipelago`, `team_MYgmprJMXuVV1rVJEaZxbOPr`), returning `403 "Not authorized"` for `narcist841-6395` (`sigir1`). See [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L10-L42).
- **Supabase Read-Only State:** Both projects are `ACTIVE_HEALTHY` with RLS enabled on all `public` tables: `spllaastejfwclllfndp` (`Archipelago`, Postgres `17.6.1.166`, `20` `public` tables) and `edokbtmhztkhndmxetpy` (`Archipelago Research Staging`, Postgres `17.11.0.003`, `9` `public` tables). Both emit Security Advisor `rls_enabled_no_policy` (`INFO`: `31` and `19` tables across `public` + `research_intelligence`) and `auth_leaked_password_protection` (`WARN`). See [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L45-L53).

---

### 2. Batch 1 Completed Fixes: Phase A & Exact-Page Redirects

Batch 1 executed under commits `c04eb4c`, `b996491`, `7e6615f`, and `c5dc90e` without mutating corpus passages, graph edges, rights flags, or protected evaluation data:

1. **Pre-Remediation Baseline & Tracking (`c04eb4c`):**
   - Recorded SHA-256 digests, branch pointers, HF pins, and initial deliverable matrix in [REMEDIATION_BASELINE.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_BASELINE.md) and [REMEDIATION_CHANGELOG.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_CHANGELOG.md).
2. **Release Verifier `doc_drift` & Candidate Branch Support (`b996491`, `7e6615f`):**
   - Repaired `check_sums` in [hf_release_verify.py](file:///home/pratay-karali/Desktop/archipelago/scripts/ops/hf_release_verify.py#L185-L298) so outside-payload targets (`README.md`) are fetched and compared against `SHA256SUMS.json` (`doc_drift` recorded at `L292-L298`). In [RELEASE_VERIFIER_FULL.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json), all `10` payload/revision/corpus/embedding checks return `PASS`, both outside-payload `README.md` checks report `doc_drift` = `UNKNOWN` (`2` of `12` checks, not silently skipped), and `FAIL = 0` (`exit_code = 0`).
   - Added `--library-revision` and `--graph-revision` flags plus `check_refs` candidate-branch checks (`pinned_main_intact` + `candidate_revision`) in [hf_release_verify.py](file:///home/pratay-karali/Desktop/archipelago/scripts/ops/hf_release_verify.py#L111-L165) (`CLI` flags at `L408-L417`) to verify candidate branch `sigir2027-verified-v5-1` without disturbing `main`. Commit `7e6615f` stored [RELEASE_VERIFIER_CANDIDATE_V5_1.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_CANDIDATE_V5_1.json#L1-L65) (`exit_code: 0`: `pinned_main_intact: PASS`, `candidate_revision: PASS` at `1a6fb1f43f9f` on `Library_books` [`529` files] and `57b2e7931541` on `graphier` [`543` files], `sha256sums: PASS` `116/116` payload all files match (`0` skipped) on both repos, `frozen_corpus: PASS`, `embeddings: PASS`).
3. **Checksum Ledger Rename Reconciliation (`b996491`):**
   - Added `RENAMED_SAME_CONTENT` (unique SHA-256 matching) in [checksums.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/release/checksums.py#L25-L166) and tested it in [test_release_checksums.py](file:///home/pratay-karali/Desktop/archipelago/tests/unit/test_release_checksums.py#L137-L206).
   - In [CHECKSUM_MANIFEST_RECONCILIATION.md](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/CHECKSUM_MANIFEST_RECONCILIATION.md), `Prataykarali/Library_books` (`117` payload files vs `10` shipped entries) reconciles to `MATCH = 4`, `MOVED_SAME_CONTENT = 2`, `RENAMED_SAME_CONTENT = 3` (the three digest-suffixed `ledgers/*_<hash>.json` files now in `manifests/*.json`), `OUTSIDE_PAYLOAD = 1` (`README.md`), `UNRESOLVABLE_PATH = 0`, `CONTENT_MISMATCH = 0`, and `108` unmanifested payload files. `Prataykarali/graphier` (`117` payload files vs `110` shipped entries) reconciles to `MATCH = 103`, `MOVED_SAME_CONTENT = 6`, `OUTSIDE_PAYLOAD = 1`, `UNRESOLVABLE_PATH = 0`, `CONTENT_MISMATCH = 0`, and `8` unmanifested payload files (`cumulative_concepts.jsonl`, `SHA256SUMS.json`, and 6 `tables/*.parquet`), with `0` Hub LFS digest disagreements.
4. **Eight-Population Provenance Reporting (`b996491`):**
   - Extended [provenance.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/release/provenance.py#L329-L543) and [release_provenance.py](file:///home/pratay-karali/Desktop/archipelago/scripts/ops/release_provenance.py#L63-L106) (tested in [test_release_provenance.py](file:///home/pratay-karali/Desktop/archipelago/tests/unit/test_release_provenance.py#L208-L235)) to emit both the 6-tier qualification funnel and the Phase A3 8-population breakdown in [provenance_v5.md](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/provenance_v5.md) and [provenance_v5.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/provenance_v5.json): `1_declared_documents` (`105`), `2_discovered_documents` (`548` = `105` canonical + `403` archive/legacy + `40` Pearson), `3_ingested_documents` (`80` sources / `23,352` passages), `4_rights_qualified_sources` (`61`), `5_development_staged` (`61` sources / `13,504` passages), `6_evidence_qualified_passages` (`0`, `UNMEASURED`), `7_serving_eligible_passages` (`0`, `MEASURED`), `8_quarantined_passages` (`9,848` across `20` sources with any hold / `19` fully quarantined sources).
5. **Exact-Page Redirect Fixes (`b996491`):**
   - [reader.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/reader.py#L295-L418): `_resolve_reader_target` anchors HF PDFs at `/read?doc=<encoded>&page=N#page=N` (currently hardcoding `"author": "Archipelago Research Holding (HF Dataset)"` at `L304`), `read_page` appends `#page=N` when redirecting active candidate PDFs, and `open_pearson` ([reader.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/reader.py#L565-L600)) serves `/open/<book_id>?page=N&direct=1` as a `302` redirect to [remote_cache.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/remote_cache.py#L148-L160)`::pearson_page_url` (`#book/{id}/page/{n}` with pinned `version=1.0.317.1`).
   - [pearson.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/resolver/pearson.py#L149-L286) (`PEARSON_READER_VERSION` at `L16`) & [test_source_links.py](file:///home/pratay-karali/Desktop/archipelago/tests/unit/test_source_links.py#L245-L385): enforce pinned Pearson reader version (`1.0.317.1`), `#book/{id}/page/{n}` anchors on direct redirects, and exact HF `/blob/<pinned_rev>/` URLs.

---

### 3. Corpus, Rights, Attribution, Passage Identity & Domain Findings

#### 3.1 Corpus Set Reconciliation & Missing `document_id` Identity (`17,900` Passages)

Per [CORPUS_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CORPUS_RECONCILIATION_REPORT.md) and [source_passage_reconciliation.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/source_passage_reconciliation.json):

| Population / Intersection | Sources | Passages | Staging / Quarantine |
|---|---:|---:|---|
| Declared in `corpus_manifest.json` | `105` | `18,360` | `62` ingested + `43` zero-passage PDFs |
| Ingested in `cumulative_passages.jsonl` | `80` | `23,352` | `13,504` staged + `9,848` quarantined |
| `INGESTED_AND_DECLARED` | `62` | `18,360` | `8,925` staged + `9,435` quarantined |
| `INGESTED_UNMANIFESTED` (`ABSENT_FROM_CORPUS_MANIFEST`) | `18` | `4,992` | `4,579` staged + `413` quarantined (`MISSING(title,author,source_url)`, `document_id=MISSING`) |
| `DECLARED_ONLY_ZERO_PASSAGES` | `43` | `0` | `17` OSTEP chapters (`00_Dialogue`, `06_Address_Spaces` missing sha256) + `Deisenroth_Math_For_ML` + `25` AI/IR papers |
| Pearson `catalogue-only` (`pearson_bookshelf.json`) | `40` | `0` | Excluded commercial metadata only |

- **Root Cause of `17,900` Passages Missing `document_id`:** Only the `5` `day01_base` books (`5,452` passages: `MIT-MCS-2018` `2,165`, `ERICKSON-ALGORITHMS` `1,116`, `KELLER-TROTTER-COMB-2017` `861`, `LEVIN-DMOI3-2021` `772`, `ODS-PSEUDOCODE` `538`) populated `document_id`, `section`, `passage_sha256`, complete bibliographic attribution, and `quality_review=PENDING`. The remaining `17,900` passages (`76.65%`, across `75` sources: `531` from `day01_papers` [10 `LIPICS-*` papers] and `17,369` from `UNKNOWN` origin) omitted `document_id`, `section`, `passage_sha256`, and set `quality_review=null`. All `17,900` retain `document_sha256`, `page`, `text_sha256`, and a `fix01h` rights row via `pilot_passage_key` (`9,709` staged, `8,191` quarantined). Passages lacking verified `document_id` and attribution are never serving-eligible.

#### 3.2 Rights, Licences, Campaign Policy & Attribution Matrix

Per [SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md) and [SOURCE_MASTER_REGISTRY.csv](file:///home/pratay-karali/Desktop/archipelago/SOURCE_MASTER_REGISTRY.csv):

- **Licences:** Every passage in `cumulative_passages.jsonl` records a Creative Commons licence (`CC-BY-4.0`: `11,830` total across `63` sources, of which `62` pure `CC-BY-4.0` sources sum to `11,646` passages; `CC-BY-SA-3.0`: `5,097`, `CC-BY-SA-4.0`: `3,971`, `CC-BY-SA-2.5`: `1,444` [totaling `10,512` ShareAlike passages, or `11,050` with `CC-BY-2.5-CA` `538`], `CC-BY-3.0`: `472`), and `80/80` sources carry `license_url`. However, `WATT-ENG-DBDESIGN-2014` (`184` passages) carries conflicting audit signals including `CC-BY-NC-SA-3.0`, and `HILDEBRAND-OPTIMIZATION-BOOK1` (`1,200` passages) carries conflicting versions (`CC-BY-3.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`).
- **Campaign Policy vs. Legal Rights:** All `23,352/23,352` passages across `80/80` sources have `production_authorized=false`, `redistribution_authorized=false`, `production_answer_exposure=HOLD`, and `original_pdf_redistribution=PROHIBITED_BY_CAMPAIGN_POLICY`. That is an internal administrative block, separate from the `19` fully quarantined sources (`9,845` passages under `FIX01F_SOURCE_RIGHTS_HOLD`, plus `3` locator-held passages in `LEVIN-DMOI3-2021` = `9,848`).
- **Four Zero-Rights Domains & Three Absent Canonical Domains:** Quarantine holds completely empty four raw domains (`algorithms`: `1,116` in `ERICKSON-ALGORITHMS`; `data_structures`: `538` in `ODS-PSEUDOCODE`; `Machine Learning`: `2,085` across 3 Springer titles; `Artificial Intelligence`: `265` across 2 Springer surveys) and thin 11 others (e.g., `Linear Algebra` `86.2%` held, `Statistics` `88.0%` held, `Optimization` `86.8%` held). Three canonical curriculum domains have `0` ingested sources and `0` passages: `Automata Theory`, `Compiler Design`, and `Information Security`.
- **Attribution Deficit:** Only `5/80` ingested sources (`day01_base`) satisfy `title + author + source_url`. `65/80` lack `title` and `source_url`; `75/80` lack `author` (the 10 `LIPICS-*` `day01_papers` carry `title` and `source_url` but `author=MISSING`). Lifting campaign policy alone would violate CC-BY/CC-BY-SA attribution terms on `75/80` sources.

#### 3.3 Domain Taxonomy Divergence & Silent-Fallback Audit

Per [DOMAIN_NORMALIZATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/DOMAIN_NORMALIZATION_SPEC.md) and [provenance.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/release/provenance.py#L39-L155):

- **Taxonomy Mismatch:** Five distinct domain schemes coexist (`12` `CANONICAL_DOMAINS` in `catalog_types.py`, `12` `ACADEMIC_DOMAINS` in `d14_schema.py` differing on 3 strings [`Compiler Design` vs `Compilers & Languages`, `Automata Theory` vs `Automata & Computation`, `Mathematics for ML` vs `Mathematics for Computing`], `20` V5 raw release labels, `14` `okf_graph_v2_d14.json` labels including `General Computer Science` [`282` nodes] and `Natural Sciences` [`4`], plus ad-hoc route subsets). Among the `20` V5 release labels, `5` are `EXACT_MATCH` (`approved: true`), `14` are `PROPOSED_ALIAS` (`approved: false`), and `1` (`Distributed Systems`, `3` sources, `1,607` staged passages across `ASPNES-DISTRIBUTED-SYSTEMS-2020`, `HIRVONEN-SUOMELA-DA2020-2025`, `LIPICS-DISC-2025-6`) is `NO_CANONICAL_DOMAIN`.
- **Silent-Fallback Removals & Remaining Targets:** Batch 1 removed `7` silent `"AI & Machine Learning"` / `"ai"` defaults (`pipeline.py:89`, `candidate_corpus.py:17-27`, `library.py:186,427,476,524,554`). Remaining active defaults/divergences targeted for Batch 2 are:
  - [library.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/library.py#L70-L186): `CANONICAL_DOMAINS` (`L70-L83`) and `_catalog_document_domain` (`L99-L186`) lack V5 sub-labels, and `domains_summary` ([library.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/library.py#L591-L599)) silently drops `"unknown"` counts (`L524` and `L554` already return `"UNKNOWN"`).
  - [04-start-new-chat.js](file:///home/pratay-karali/Desktop/archipelago/host_inference/ui/js/04-start-new-chat.js#L240): `getCategory()` defaults unmatched documents to `'ai'`; `chat-operations.html:121-145` hardcodes `"All Domains (12)"` and 6 quick filters; `library.html:713,924-925` falls back to `'Computer Science'` / `'AI & ML'`.
  - [evidence_selection.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/engine/evidence_selection.py#L95-L111): folds `"automata theory"` and `"automata & computation"` into `DOMAIN_COMPILERS` and omits `15/20` V5 release labels; [suggestions.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/engine/suggestions.py#L44-L205) uses `ACADEMIC_DOMAINS` and omits V5 sub-labels.
  - [graph.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/graph.py#L36-L59): uses an independent 9-label `_DOMAIN_RULES` taxonomy and defaults to `"General Computer Science"`.

---

### 4. Graph & OKF Diagnosis

#### 4.1 Unreconciled Concept Populations (`22,987` Kùzu vs. `51,842` JSONL)

Per [CONCEPT_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CONCEPT_RECONCILIATION_REPORT.md) and [v5_graph_diagnostics.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/v5_graph_diagnostics.json):

- **Authoritative Concept Count Status:** `UNKNOWN`.
- **Kùzu `CandidateConcept`:** `22,987` nodes (`22,987` raw names, `22,767` lowercased names with `220` case collisions), spanning `16` domains (`0` in `algorithms`, `data_structures`, `Machine Learning`, `Artificial Intelligence` because their sources are 100% quarantined). Every node has `status='QUARANTINED'`, `production_authorized=False`, and `>=1` `MENTIONED_IN` edge (`36,560` edges to `11,540` `EvidencePassage` nodes across `60` sources).
- **JSONL `cumulative_concepts.jsonl`:** `51,842` rows (`51,459` raw, `50,960` lowercased, `0/51,842` `canonicalization_verified=True`, `352` cross-domain collisions) across `20` domains, concatenating `12,874` source-backed `day01_base` rows (`6,261` `LC`, `1,709` `v5b_`, `4,904` `v5c_` with `mention_count > 0`) and `38,968` unlinked `r5_*` rows (16 hex shards `r5_0`–`r5_f` with `mention_count=0`, `passage_count=0`).
- **Set Overlap (Lowercased):** `18,928` shared, `3,839` Kùzu-only, `32,032` JSONL-only (`54,799` union). Neither deletion of `r5_*`/Kùzu-only concepts nor lowercased string deduplication is permitted; reconciliation must preserve provenance via explicit mapping tables and domain-scoped IDs.

#### 4.2 Why Zero Accepted Semantic Edges & `36/36` Graph Parity Hold

Per [GRAPH_RELATIONSHIP_QUALITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/GRAPH_RELATIONSHIP_QUALITY_REPORT.md):

- **Structural Instantiation vs. Semantic Assertion:** Kùzu contains `78,828` `CandidatePair` nodes (`QUARANTINED`, `graph_expansion_allowed=False`), `945,936` `CANDIDATE_SLOT` edges (`78,828 * 2 directions * 6 types = 157,656` per type, all `QUARANTINED`, `semantic_verified=False`, `graph_promotion_approved=False`), and `85,125` `PAIR_CONTEXT` links (`semantic_support_verified=False`, `production_authorized=False`).
- **FIX07 Hold Despite Existing Model Scores:** `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` holds `1,728` recovered slots (`288` per relation type across `STANDARD_PILOT_PENDING_QUALIFICATION` `864`, `DEFER_DIAGNOSTIC_FLAG` `576`, `DEFER_DRAFT_IDENTITY` `288`). Automated scores exist (`425/1,728` NLI entailment `>= 0.8`; `59/288` CPL `REQUIRES >= 0.5`), but `recovery_05` enforces `D15="LOCKED"`, `human_gold_qualified=false`, `full_slot_evidence_mapping_verified=false`, `calibrated_semantic_probabilities_available=false`, `graph_promotion_authorized=false`, and `semantic_acceptance="HOLD"`, keeping `accepted=False` and `production_eligible=False` on `1,728/1,728` slots.
- **Consequence (`36/36` Parity):** With `approved_slots = 0`, retrieval/navigation arms gated on qualified edges (`Arm B` with unvalidated offers disabled, `Arm D`) traverse an empty edge set, yielding exact `36/36` parity between graph-on and graph-off runs on the 36-case D10 packet (`180` runs across 5 retrieval arms). Meanwhile, `Arm C` (CourseMapper-style retry) is not implemented.

#### 4.3 Why OKF v1 & OKF v2_d14 Cannot Merge Blindly Into V5 Kùzu

Per [OKF_KUZU_COMPATIBILITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/OKF_KUZU_COMPATIBILITY_REPORT.md) and [okf_kuzu_compatibility.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/okf_kuzu_compatibility.json):

| Property | OKF v1 (`okf_graph.json`) | OKF v2_d14 (`okf_graph_v2_d14.json`) | V5 Impact of Blind Merge |
|---|---|---|---|
| Nodes / Edges | `610` / `1,988` (`13` relation strings, `891` `co_mention`) | `631` / `1,943` (`6` uppercase types, `921` `RELATED_TO`) | Injects `554` (v1) / `575` (v2) unmatched nodes (`56` overlap) |
| Node Domains | `100%` `UNKNOWN` | `12` `ACADEMIC_DOMAINS` + `282` `General CS` (`44.7%`) + `4` `Natural Sciences` | Pollutes V5 with `44.7%` coarse fallback labels |
| Review / Lineage | `100%` `UNSPECIFIED`; `98` edges lack evidence field | `100%` `PENDING_REVIEW`; `91` `v1_okf610_inherited`-only edges | Violates `d14_schema.py` ("never auto-promoted") |
| V5 Passage Backing | `0 / 64` `doc_refs` in V5 `80` ingested (`26` in declared `105`) | `0 / 130` `doc_refs` in V5 `80` ingested (`26` in declared `105`; `66` prose strings) | `0` V5 passage backing; imports Pearson/index/`upload_*` stubs |

Both OKF fixtures must remain isolated under `host_inference/fixtures/` via `d14_schema.py::resolve_graph_path`.

#### 4.4 Evaluation Discrepancy & Day-6 Contamination

Per [ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md](file:///home/pratay-karali/Desktop/archipelago/ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md) and [DAY6_CONTAMINATION_EXCLUSIONS.md](file:///home/pratay-karali/Desktop/archipelago/docs/sigir/DAY6_CONTAMINATION_EXCLUSIONS.md):

- **0% Corpus Overlap with Evaluation Sets:** `0/36` D10 reference works and `0/38` supported `queries_heldout_50.json` documents have any V5 ingested passage (`27/38` heldout docs map to legacy `okf_graph.json`), and `0/36`, `0/50`, `0/731` items carry human judgments.
- **Day-6 Contamination:** `tests/evaluation/golden_queries.yaml` cases `#22` (Spanner TrueTime, expects mode 8) and `#24` (Paxos, expects mode 8) paraphrase protected abstention questions `Q39` and `Q49` with inverted labels. Historical `21/36` (`58.33%`) is `NOT_REPORTABLE_AS_CLEAN_EVALUATION` and `21/34` (`61.76%`) is `DESCRIPTIVE_ONLY_NOT_A_BENCHMARK`. In `day6_golden_queries.json`, `10` of `12` modes were emitted (`{1: 5, 2: 5, 3: 2, 4: 3, 6: 3, 7: 2, 8: 1, 9: 5, 11: 8, 12: 2}`, with case `n = 3` emitting mode `8`), and only modes `5` and `10` were never emitted (modes `5`, `8`, and `10` had `0` expected-mode matches).

---

### 5. Escalated Author Decision Gates (`ESCALATE` — Required Before Batch 2)

All six gates below are escalated (`ESCALATE`) and require explicit author selection before Batch 2 code or corpus mutations begin. Options are presented unranked.

#### Gate 1 — `Distributed Systems` Disposition & Canonical Domain Harmonization
`Distributed Systems` has `3` ingested sources (`ASPNES-DISTRIBUTED-SYSTEMS-2020`, `HIRVONEN-SUOMELA-DA2020-2025`, `LIPICS-DISC-2025-6`), `1,607` staged passages, `3,972` Kùzu concepts, and `3,792` JSONL concepts, while `14` `PROPOSED_ALIAS` mappings remain `approved: false` and `CANONICAL_DOMAINS` diverges from `ACADEMIC_DOMAINS` on 3 names.
- **Option 1A:** Add `"Distributed Systems"` as a 13th canonical domain across `catalog_types.py`, `d14_schema.py`, `evidence_selection.py`, `suggestions.py`, and UI filters; ratify/revise the `14` proposed aliases and pick one spelling for each of the 3 diverging labels.
- **Option 1B:** Preserve the 12-domain ceiling by assigning `Distributed Systems` uniformly or per-source into `Computer Networks`, `Operating Systems`, and/or `Data Structures & Algorithms` (aligning with `LIPICS-DISC-2025-38` and `LIPICS-OPODIS-*` currently labeled `Computer Networks`).
- **Option 1C:** Isolate `Distributed Systems` as `OUT_OF_CANONICAL_SCOPE` (`canonical_domain: null`), excluding its `1,607` passages from 12-domain curriculum coverage metrics while surfacing them separately.

#### Gate 2 — `43` Declared-Only PDFs: Ingest vs. Evaluation Retarget
`43` entries in `corpus_manifest.json` (`17` OSTEP chapters, `Deisenroth_Math_For_ML`, `25` AI/IR papers) have `0` passages in `cumulative_passages.jsonl`, leaving `0/36` D10 and `0/38` heldout-50 questions answerable from V5.
- **Option 2A:** Ingest the `43` declared-only PDFs (or at minimum the `26` overlapping OKF/benchmark OA PDFs plus remaining OSTEP/Deisenroth/AI papers with verified `sha256` and licences) into V5, rebuild passages/embeddings/concepts, and backfill `00_Dialogue` / `06_Address_Spaces` digests.
- **Option 2B:** Leave V5 frozen at `80` ingested sources (removing or marking uningested manifest entries as deferred) and retarget evaluation benchmarks onto the `80` ingested V5 sources.
- **Option 2C:** Hybrid: ingest the open-access subset of the `43` PDFs that clears rights/attribution gates, and construct a fresh stratified evaluation cohort anchored to the combined ingested V5 corpus while keeping D10 36Q strictly as a regression suite.

#### Gate 3 — `4` Zero-Rights Domains, `CC-BY-4.0` Campaign Policy Hold & Attribution Remediation
`19` quarantined sources empty `algorithms`, `data_structures`, `Machine Learning`, and `Artificial Intelligence`, while `PROHIBITED_BY_CAMPAIGN_POLICY` blocks all `80` sources and `75/80` sources lack complete CC attribution metadata (`65` missing `title`/`source_url`, `75` missing `author`).
- **Option 3A:** Keep the campaign production hold active (`production_authorized=false`, research/dev-only release) while resolving `FIX01F_SOURCE_RIGHTS_HOLD` on the priority sources (`ERICKSON-ALGORITHMS`, `ODS-PSEUDOCODE`, Springer ML/AI titles, `HEFFERON-LINALG-4E`, `OPENINTRO-STATISTICS-4E`) and backfilling attribution metadata.
- **Option 3B:** Remediate attribution metadata (`title`, `author`, `source_url`, `document_id`) across staged CC-BY/CC-BY-SA sources and lift `PROHIBITED_BY_CAMPAIGN_POLICY` for verified CC-BY/CC-BY-SA sources, while keeping `WATT-ENG-DBDESIGN-2014` (`CC-BY-NC-SA-3.0` conflict) and `HILDEBRAND-OPTIMIZATION-BOOK1` (version conflict) quarantined until edition-level rights resolution.
- **Option 3C:** Exclude the `4` zero-rights domains and all `19` quarantined sources from SIGIR paper claims, reporting only over the currently staged domains (`Computer Networks`, `discrete_mathematics`, `Software Engineering`, `Operating Systems`, and optionally `Distributed Systems`).

#### Gate 4 — Semantic Promotion Sample Size & Acceptance Threshold
`1,728` FIX07 slots (`864` in `STANDARD_PILOT_PENDING_QUALIFICATION`, `576` `DEFER_DIAGNOSTIC_FLAG`, `288` `DEFER_DRAFT_IDENTITY`) have `0` accepted edges.
- **Option 4A *(DROPPED)*:** ~~Stratified `~300`-slot pilot with model-calibrated auto-promotion on remaining slots.~~ **Dropped:** violates `okf/graph/d14_schema.py:47` (*"Machine-generated edges are NEVER auto-promoted"*) and `~50` slots/relation split is underpowered for calibration.
- **Option 4B:** Require 100% human double-annotation and adjudication over all `864` `STANDARD_PILOT_PENDING_QUALIFICATION` slots (zero model-calibrated auto-promotion).
- **Option 4C:** Keep V5 FIX07 at `0` accepted edges (`HOLD`) and run semantic extraction + human double-annotation/adjudication directly on the post-reconciliation V5.1 corpus/concept set before enabling Arm B / Arm D.

#### Gate 5 — Re-Pinning `host_inference/hf_revision.py` to `sigir2027-verified-v5-1`
Reconstructed `SHA256SUMS.json` manifests (covering all `117` payload files in each HF repo) exist locally in [docs/releases/v5/checksums/](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/CHECKSUM_MANIFEST_RECONCILIATION.md), and candidate branch `sigir2027-verified-v5-1` passed `hf_release_verify.py --full` (`116/116 PASS` in [RELEASE_VERIFIER_CANDIDATE_V5_1.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_CANDIDATE_V5_1.json)), while `hf_revision.py` pins `0bd19a9b...` and `3aa89d88...` (and `ResourceRecord.hf_revision` in [resource_registry.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/resolver/resource_registry.py#L35) remains `"main"` while `PROMINENT_EBOOKS` at `L68-L91` uses `0bd19a9b...`).
- **Option 5A:** Re-pin `hf_revision.py`, `huggingface.py`, `resource_registry.py`, [part03_prominent.py](file:///home/pratay-karali/Desktop/archipelago/archipelago/inference/library_catalog/part03_prominent.py), and `test_source_links.py` to the verified `sigir2027-verified-v5-1` commit SHAs (`1a6fb1f43f9f` on `Library_books`, `57b2e7931541` on `graphier`).
- **Option 5B:** Leave `hf_revision.py` pinned to `0bd19a9b...` and `3aa89d88...` (`main`), and attach [RELEASE_VERIFIER_CANDIDATE_V5_1.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/RELEASE_VERIFIER_CANDIDATE_V5_1.json) and Batch 1 reconciliation artifacts as external verification receipts without mutating code pins.

#### Gate 6 — Unmerged Remote Branches Cleanup
`origin/*` contains `24` branches (`12` merged into `origin/sigir/vercel-layout-v1`, `12` with unmerged commits including `origin/session3-stable`).
- **Option 6A:** Delete only the `12` remote branches already merged into `origin/sigir/vercel-layout-v1`; keep `session3-stable`, `main`, `codex/blue-research-v2`, and all unmerged branches intact.
- **Option 6B:** Create archival `archive/<branch>` tags for stale unmerged sprint branches, delete those remote branches, and retain only `session3-stable`, `main`, `sigir/vercel-layout-v1`, and active work branches.
- **Option 6C:** Defer all remote branch deletions until final SIGIR submission tag freeze.

---

## Detailed Implementation Plan

Batch 2 executes strictly in dependency order after Author Decision Gates 1–6 are recorded. Every phase produces a versioned artifact or verification receipt without overwriting frozen Batch 1 baselines (`cumulative_passages.jsonl`, `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json`, `okf_graph.json`, `okf_graph_v2_d14.json`, `queries_heldout_50.json`, blank human worksheets).

```
Author Gates 1-6 + Vercel Access
  │
  ▼
D14.11-B6 (Domain Normalization & Fallback Closure)
  │
  ▼
D14.12-A (Corpus, Manifest, Rights, Attribution & 17,900-Passage ID Repair)
  │
  ▼
Graph Qualification (Concept Reconciliation + FIX07 Human Adjudication + OKF Isolation)
  │
  ▼
D14.12-B (Versioned V5.1 Freeze, Embeddings & Retrieval Rebuild)
  │
  ▼
D14.13 / D14.14 / D14.15 (12 Response Modes, Arm C Scope, Disjoint Eval & Day-6 Hygiene)
  │
  ▼
D15 (Independent Human Annotation, Adjudication & Multi-Arm Ablations)
  │
  ▼
D16-D18 (Vercel Parity, Supabase Posture, CI Closure, Branch Cleanup & E2E Acceptance)
```

### Phase 0 — Pre-Execution Prerequisites (Author Gates & Vercel Project Alignment)
- Record written author rulings on escalated Gates 1–6 (`ESCALATE`) in [REMEDIATION_CHANGELOG.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_CHANGELOG.md).
- Re-link local `.vercel/` from legacy `team_MYgmprJMXuVV1rVJEaZxbOPr` / `prj_yVvxBExHYiLa67oqnABK2vW9FfCS` (`403`) to `sigir1` / `archipelago-sigir` (`dpl_GQYKdvMiGFPd76Sr675gLiP42v62`), verify `auth_leaked_password_protection` on Supabase projects `spllaastejfwclllfndp` and `edokbtmhztkhndmxetpy`, and confirm live parity per [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L56-L59).

### Phase 1 — `D14.11-B6`: Domain Normalization & Silent-Fallback Closure
- **Owner Scope:** [DOMAIN_NORMALIZATION_SPEC.md](file:///home/pratay-karali/Desktop/archipelago/DOMAIN_NORMALIZATION_SPEC.md) §6.2.
- **Implementation Tasks:**
  1. Sync `archipelago/release/provenance.py::DOMAIN_MAP` and `host_inference` domain registries via a static JSON/catalog artifact or `/api/domains` contract (no cross-root Python import from `archipelago/` into Vercel `"root": "host_inference"` per [vercel.json](file:///home/pratay-karali/Desktop/archipelago/vercel.json#L3-L14)), reconciling `CANONICAL_DOMAINS` vs `ACADEMIC_DOMAINS` (3 label divergences) and encoding Gate 1 (`Distributed Systems` + 14 `PROPOSED_ALIAS` rulings).
  2. Remove remaining silent `"ai"` / `"Computer Science"` / `"General Computer Science"` fallbacks in `host_inference/ui/js/04-start-new-chat.js:240`, `host_inference/ui/library.html:713,924-925`, and `host_inference/hostapp/routes/graph.py:36-59` (`library.py:524,554` already return `"UNKNOWN"`); surface `"unknown"` counts explicitly in `host_inference/hostapp/routes/library.py:591-599`.
  3. Fix `host_inference/engine/evidence_selection.py:95-111` (separate `Automata Theory` from `DOMAIN_COMPILERS` and map all 20 V5 release labels) and align `host_inference/engine/suggestions.py:44-205` and `host_inference/ui/fragments/chat-operations.html:121-145`.
- **Exit Criteria:** `0` silent `"AI & Machine Learning"` / `"ai"` fallbacks in Python/JS routes; unit tests verify all 20 V5 labels + unknown handling + Automata/Compiler separation.

### Phase 2 — `D14.12-A`: Corpus, Manifest, Rights, Attribution & Identity Remediation
- **Owner Scope:** [CORPUS_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CORPUS_RECONCILIATION_REPORT.md), [SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md).
- **Implementation Tasks:**
  1. **Manifest Reconciliation:** Register the `18` `INGESTED_UNMANIFESTED` sources (`4,992` passages) in `corpus_manifest.json` and execute Gate 2 for the `43` `DECLARED_ONLY_ZERO_PASSAGES` PDFs (reusing `D14_CORPUS_V3_MANIFEST.json` OA metadata where applicable and filling missing `sha256` on `00_Dialogue` and `06_Address_Spaces` if retained).
  2. **17,900-Passage Identity Backfill:** Backfill deterministic `document_id` across the `75` sources (`531` `day01_papers` + `17,369` `UNKNOWN` origin) joined via `document_sha256` and `pilot_passage_key` after Step 1 manifest registration; keep any unmatched passage excluded from serving (defer `section` and `passage_sha256` backfill unless a deterministic PDF re-parse formula is specified).
  3. **Attribution & Title Remediation:** Populate verified `title`, `author`, `source_url` (for the `65` missing title/URL and `75` missing author ingested sources; replace `reader.py:304` hardcoded `"author": "Archipelago Research Holding (HF Dataset)"` with verified per-source attribution) and update `host_inference/engine/corpus_titles.py::OPEN_CORPUS_TITLES` + `data/catalogs/hf_dataset_manifest.json` (`105` entries) without widening `host_inference/fixtures/hf_files.json` (`86` entries).
  4. **Rights & Policy Execution (Gate 3):** Resolve `FIX01F_SOURCE_RIGHTS_HOLD` on the `4` zero-rights domains (`ERICKSON-ALGORITHMS`, `ODS-PSEUDOCODE`, Springer ML/AI titles) and priority books (`HEFFERON-LINALG-4E`, `OPENINTRO-STATISTICS-4E`); resolve or keep quarantined conflicting-licence sources (`WATT-ENG-DBDESIGN-2014`, `HILDEBRAND-OPTIMIZATION-BOOK1`); track `CC-BY-SA-*` copyleft separately (`10,512` / `11,050` passages); apply Gate 3 campaign-policy flag updates in a new versioned rights manifest (`FIX01H_V2` / V5.1).
  5. **HF Release Branch & Pinning (Gate 5):** Execute Gate 5A (`hf_revision.py`, `resource_registry.py:35` `"main"` default) or Gate 5B (receipt-only) per author ruling.

### Phase 3 — Graph Qualification: Concept Reconciliation, Edge Adjudication & OKF Isolation
- **Owner Scope:** [CONCEPT_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CONCEPT_RECONCILIATION_REPORT.md) §6, [GRAPH_RELATIONSHIP_QUALITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/GRAPH_RELATIONSHIP_QUALITY_REPORT.md) §4, [OKF_KUZU_COMPATIBILITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/OKF_KUZU_COMPATIBILITY_REPORT.md) §5–6.
- **Implementation Tasks:**
  1. **Non-Destructive Concept Reconciliation:** Generate a provenance mapping ledger classifying all concepts (`22,987` Kùzu + `51,842` JSONL) into `BOTH_GROUNDED`, `KUZU_GROUNDED_ONLY`, `JSONL_DAY01_ONLY`, and `JSONL_R5_UNLINKED`; backfill `MENTIONED_IN` / `passage_count` for the `38,968` `r5_*` rows against the Phase 2 passage corpus (flagging unmatched items as `UNATTESTED_IN_V5`); disambiguate the `352` cross-domain collisions under approved Phase 1 domains; run double-annotated concept gold evaluation with IAA ($\alpha$ / $\kappa$) before setting `canonicalization_verified=True`.
  2. **Semantic Edge Qualification (Gate 4B / 4C):** Isolate adjudication to `STANDARD_PILOT_PENDING_QUALIFICATION` (`864` slots; keep `DEFER_DIAGNOSTIC_FLAG` `576` and `DEFER_DRAFT_IDENTITY` `288` locked; zero model-calibrated auto-promotion per `d14_schema.py:47`); verify slot-to-`EvidencePassage` bindings (`full_slot_evidence_mapping_verified`); collect 100% double-blind human judgments + third-reviewer adjudication + IAA (or re-extract on V5.1 under Gate 4C) and emit a separate versioned acceptance manifest (`docs/releases/v5/GRAPH_VALIDATION_PROTOCOL.md`) without mutating `fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` in place.
  3. **OKF Isolation Enforcement:** Keep `okf_graph.json` and `okf_graph_v2_d14.json` strictly confined to `host_inference/fixtures/`; reject `co_mention`, `RELATED_TO`, `v1_okf610_inherited`-only, Pearson `doc_*`, `Index_*.pdf`, and `upload_*` stubs; re-extract any candidate edges for the `26` overlapping declared OA PDFs solely from Phase 2 passages under `d14_schema.py` DAG + `HUMAN_VERIFIED` rules.

### Phase 4 — `D14.12-B`: Post-Qualification Corpus/Graph Freeze & Retrieval Rebuild
- **Implementation Tasks:**
  1. Freeze the Phase 2–3 corpus, concepts, qualified Kùzu graph, and dense embeddings (`arctic` 768-d, including `meta.json` sidecar absent in V5) with deterministic SHA-256 manifests (`corpus_v3_d14` / V5.1 release lineage).
  2. Rebuild BM25, dense vector, hybrid RRF, and qualified graph retrieval indexes.
  3. Defer final retrieval benchmarking (`docs/reports/RETRIEVAL_BENCHMARK_REPORT.md`, respecting `docs/sigir/D14_BENCHMARK_ISOLATION_CONTRACT.md`) until Phase 5–6 human qrels and frozen cohorts are locked (zero `IR-04` leakage).

### Phase 5 — `D14.13 / D14.14 / D14.15`: Response Modes, Arm Alignment & Disjoint Evaluation Prep
- **Implementation Tasks:**
  1. **Response Mode Coverage (`D14.13`, `docs/reports/RESPONSE_MODE_IMPLEMENTATION_REPORT.md`):** Diagnose and wire triggers/scaffolding across `response_policy.py`, `intent_modes.py`, and `signal_producers.py` for modes `5` and `10` (never emitted in `day6_golden_queries.json`) and mode `8` (`0` expected-mode matches; emitted once on `n = 3`) using qualified graph edges and multi-document conflict/synthesis signals.
  2. **Arm & Citation Integrity (`D14.14`):** Implement `Arm C` (CourseMapper-style related-concept retry) or formally document its exclusion; wire `V5ReadOnlyGraphAdapter`, `five_arm_retrieval.py`, and `policy.py::decide()` for distinct `Arm A`, `Arm B`, and `Arm D` gating against Phase 3 qualified edges; verify exact-page reader redirects on all Phase 2 documents.
  3. **Disjoint Evaluation & Leakage Closure (`D14.15`, `docs/sigir/EVALUATION_PROTOCOL.md`):** Remove or quarantine Day-6 `#22` (Spanner) and `#24` (Paxos) from `golden_queries.yaml`; construct the stratified paired research cohort (`>= 40` items per evidence condition across `fully supported`, `partially supported`, `conflicting`, `unsupported` = `~160` items, re-sized if required for Holm-Bonferroni power, plus `~24` diagnostic gap-filling items covering `Automata Theory`, `Compiler Design`, `Information Security`, and restored domains) per [ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md](file:///home/pratay-karali/Desktop/archipelago/ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md#L443-L468); record missing expectation fields (`expected_mode`, `gold_citation`, `hop_count`, `evidence_condition`) in a separate sidecar CSV without mutating byte-frozen `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`.

### Phase 6 — `D15`: Independent Human Annotation, Adjudication & Controlled Ablation Execution
- **Implementation Tasks:**
  1. Execute independent double-blind human annotation and third-reviewer adjudication over the Phase 5 evaluation pool (and any supplemental candidate pool under `research/d14_evaluation/`, leaving `research/d5_sigir_evaluation/` Tier 1/Tier 2 files byte-identical); compute and report Krippendorff's $\alpha \ge 0.70$ / Cohen's $\kappa$ in `docs/reports/ANNOTATION_AND_ADJUDICATION_REPORT.md`.
  2. Run the 4-cell controlled ablation (`docs/sigir/D14_BENCHMARK_ISOLATION_CONTRACT.md` §3) and paired multi-arm comparisons (`McNemar` / exact sign test + Holm-Bonferroni correction) with pre-registered primary outcomes (`D15_EXPERIMENTAL_DESIGN_DRAFT.md`) and zero synthetic gold labels.

### Phase 7 — `D16–D18`: Deployment Parity, CI Closure, Branch Cleanup & Acceptance
- **Implementation Tasks:**
  1. **Deployment & DB Verification (`D16`):** Re-link `.vercel/` to `sigir1` (`archipelago-sigir`), verify live Deployment URL, ID (`dpl_GQYKdvMiGFPd76Sr675gLiP42v62`), and `release_sha` parity against `sigir/vercel-layout-v1`; confirm Supabase service-role `rls_enabled_no_policy` posture and enable `auth_leaked_password_protection` on `spllaastejfwclllfndp` and `edokbtmhztkhndmxetpy`.
  2. **CI & Quality Gate Closure (`D17`):** Triage and resolve `ruff check` (`306`), `ruff format` (`118`), `mypy` (`1,137`), `quality_gate.py` (`4`), unit (`159`), and integration (`5`) failures in all modified and release-critical paths; run `bandit` in CI; execute Author Decision Gate 6 for remote branch cleanup.
  3. **Final Acceptance & Release Closure (`D18`):** Run full `hf_release_verify.py --full`, `validate_graph.py`, and end-to-end browser/API acceptance checks; publish `docs/reports/END_TO_END_ACCEPTANCE_REPORT.md` and finalize [REMEDIATION_CHANGELOG.md](file:///home/pratay-karali/Desktop/archipelago/REMEDIATION_CHANGELOG.md).

---

## Glossary of Ledger, Release & Evaluation Terms

| Term / Identifier | Definition |
|---|---|
| `FIX01H_V1` / `FIX01F_SOURCE_RIGHTS_HOLD` | V5 passage-rights policy stamp (`460654496f423d88`); `FIX01F_SOURCE_RIGHTS_HOLD` is the source-level quarantine holding `19` sources (`9,845` passages, plus `3` locator-held passages in `LEVIN-DMOI3-2021` = `9,848`). |
| `PROHIBITED_BY_CAMPAIGN_POLICY` | Internal administrative block setting `production_authorized=false`, `redistribution_authorized=false`, and `production_answer_exposure=HOLD` across all `80` V5 sources (`23,352` passages), independent of CC legal terms. |
| `FIX07` / `STANDARD_PILOT_PENDING_QUALIFICATION` | Semantic edge quarantine ledger (`1,728` recovered slots across `6` relation types: `864` pilot-qualification, `576` `DEFER_DIAGNOSTIC_FLAG`, `288` `DEFER_DRAFT_IDENTITY`), `0` accepted (`approved_slots=0`). |
| `CandidatePair` / `CANDIDATE_SLOT` / `PAIR_CONTEXT` | V5 Kùzu candidate graph structures: `78,828` concept pairs, `945,936` directional relation slots (`78,828 × 2 × 6`), and `85,125` passage-context links (all `QUARANTINED`). |
| `6-tier` vs `8-population` | Provenance reporting in `provenance_v5.json`: `6` cumulative funnel tiers (`declared`, `ingested`, `rights_qualified`, `development_staged`, `evidence_qualified`, `serving_eligible`) plus `discovered_documents` (`548`) and `quarantined_passages` (`9,848`). |
| `doc_drift` / `outside-payload` | `hf_release_verify.py` check comparing files outside `sigir2027_verified_v5/` (such as root `README.md`) against `SHA256SUMS.json`; reports `UNKNOWN` when superseded after manifest creation. |
| `D10`–`D18` | Project milestone series: `D10` (`36Q` regression suite), `D11`–`D13` (prior diagnostics/baseline), `D14` (`D14.11–D14.15` corpus/domain/mode/eval remediation), `D15` (human annotation & 4-arm ablation), `D16`–`D18` (SIGIR `sigconf` manuscript, demo & reproducibility release). |
| `Arm A`–`D` & `5 retrieval arms` | Retrieval arms (`bm25_only`, `dense_only`, `hybrid_rrf`, `graph_assisted`, `graph_disabled_ablation`) vs post-abstention policy arms: **Arm A** (graph-off), **Arm B** (unrestricted graph), **Arm C** (CourseMapper `RELATED_TO` retry, unimplemented), **Arm D** (`human_gold_qualified` typed-relation navigation). |
| `12 Response Modes` / `Day-6` | Policy modes `1–12` (`T1`–`T10`, `7`, `12`) tested in `day6_golden_queries.json` (`36` rows: `21/36` overall, `21/34` excluding contaminated `#22`/`#24`; `10/12` emitted, modes `5` and `10` never emitted). |
| `36/36` / `21/36` / `21/34` / `0/731` | `36/36` = D10 graph-on/graph-off parity (`0` accepted edges); `21/36` (`21/34` clean) = Day-6 descriptive run; `0/731` = `0` human judgments in the `731`-item evaluation pool (`queries_heldout_50.json` has `50` items, `0/50` human judgments). |
| `OKF v1` / `OKF v2_d14` / `Pearson` | Legacy Open Knowledge Format fixtures (`okf_graph.json` `610` nodes; `okf_graph_v2_d14.json` `631` nodes) isolated from V5; `Pearson` = `40` commercial catalog titles under Option C metadata/deep-link rules only. |
| Acronyms (`SIGIR`, `HF`, `OSTEP`, `OA`, `IAA`, `NLI`, `CPL`) | `SIGIR` = ACM Special Interest Group on Information Retrieval; `HF` = Hugging Face; `OSTEP` = *Operating Systems: Three Easy Pieces*; `OA` = Open Access; `IAA` = Inter-Annotator Agreement ($\alpha$/$\kappa$); `NLI` = Natural Language Inference; `CPL` = Candidate Pair Likelihood/Logic score. |
