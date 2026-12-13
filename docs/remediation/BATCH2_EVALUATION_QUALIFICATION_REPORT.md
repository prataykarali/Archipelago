# Batch 2 Evaluation Qualification, Leakage Coverage & D14–D18 Roadmap Report

- **Date:** 2026-12-13 (UTC+05:30)
- **Status:** `READ-ONLY EVALUATION AUDIT — FROZEN INSTRUMENTS UNTOUCHED; ZERO BENCHMARKS MUTATED OR RE-SCORED`
- **Primary Evidence Sources:**
  - [D14_BENCHMARK_ISOLATION_CONTRACT.md](file:///home/pratay-karali/Desktop/archipelago/docs/reports/d14/D14_BENCHMARK_ISOLATION_CONTRACT.md)
  - [DAY6_CONTAMINATION_EXCLUSIONS.md](file:///home/pratay-karali/Desktop/archipelago/docs/sigir/DAY6_CONTAMINATION_EXCLUSIONS.md)
  - [D10_S4_FINAL_GO_HOLD.md](file:///home/pratay-karali/Desktop/archipelago/docs/reports/D10_S4_FINAL_GO_HOLD.md)
  - [ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md](file:///home/pratay-karali/Desktop/archipelago/ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md)
  - [SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md](file:///home/pratay-karali/Desktop/archipelago/docs/sigir/SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md)
  - Re-computed SHA-256 hashes & lexical overlaps in `/tmp/batch2_ro_audit.json`

---

## 1. Strict Separation of Existing Evaluation Instruments

These three 36Q/50Q instruments test **different populations and corpus lineages** and must NEVER be merged or cross-reported:

| Instrument | File Path & Verified SHA-256 | Structure | V5 Corpus Coverage | Human Judgments / Gold | Reportable Role |
|---|---|---|---|---|---|
| **A. D10 36Q** | `docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` (`c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99`) | `36` rows: `12` `ACAD.` domains × `3` types (`A_definition`: `12`, `B_technical_evidence`: `12`, `C_prereq_relation`: `12`). Missing `expected_mode`, `hop_label`, `multi_source`, `conflict/ambiguity`, `abstention`. | **0 / 36** V5-answerable (`0` expected works ingested in V5 `80` sources). | **0 / 36** gold answers, citations, or human judgments (`human_*` cols blank). | Deterministic route / grounding / locator regression smoke suite ONLY. Never report as V5 scientific evaluation. |
| **B. Day-6 36Q** | `tests/evaluation/golden_queries.yaml` (`50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3`) & `docs/reports/cleansing/day6_golden_queries.json` (`a7ff57bbc7e57be193c3f1aced44964dbefa5e475c4f98eaada91c17f2685f91`) | `36` cases testing `12` response modes (`10/12` observed in run: `{1:5, 2:5, 3:2, 4:3, 6:3, 7:2, 8:1, 9:5, 11:8, 12:2}`; modes `5` & `10` never emitted; `n=3` emitted mode `8`). | Contradicts Protected 50Q on `#22` (vs `Q39`, Jaccard `0.40`) & `#24` (vs `Q49`, Jaccard `0.125`) — both unlogged in `D14_BENCHMARK_EXPOSURE_AUDIT.json`. | **21/36** (`58.33%`) historical; **21/34 (`61.76%`)** descriptive arithmetic excluding `#22` & `#24` (`DESCRIPTIVE_ONLY_NOT_A_BENCHMARK`). | `NOT_REPORTABLE_AS_CLEAN_EVALUATION` / descriptive diagnostic arithmetic only. Never confuse with D10 36Q. |
| **C. Protected 50Q** | `research/d5_sigir_evaluation/queries_heldout_50.json` (`9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a`); `passage_qrels.json` (`b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2`); `qrels.tsv` (`ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1`) | `50` queries (`core_concept`: `20`, `relational`: `18`, `unsupported_abstention`: `12`; `is_supported`: `38` True, `12` False). No `domain`, `response_mode`, `evidence_condition`, or `hop` fields. | **0 / 38** V5-answerable (`27/38` docs & `31/50` concepts reside in legacy `okf_graph.json` `corpus_v1_okf775`). | **0 / 50** human judgments (`0/731` worksheet pool). `445` qrels across `37` queries are `ALGORITHMIC_RULE_BASED_CANDIDATE` (`Q19` + `Q39–Q50` unjudged). | Immutable historical/protected artifact. Cannot run as scientific 4-arm benchmark until corpus coverage, human judgments, leakage & protocol resolve. |

---

## 2. Leakage, Independence & Statistical Power Findings

1. **Cross-Set Lexical & Conceptual Overlap (D14 Isolation Audit + `/tmp/batch2_ro_audit.json`):**
   - `D10 36Q vs Held-Out 50Q`: `0` exact duplicates; `D14_BENCHMARK_ISOLATION_CONTRACT.md` confirms max TF-IDF `0.414`, max Jaccard `0.200`, `0` held-out concept mentions (our broad stopword-filtered token check at Jaccard ≥ 0.25 flagged only `D10:25` "What is public-key cryptography in RSA?" vs `H50:Q43` "What is quantum key distribution in cryptography?", sharing `{"cryptography", "key"}` — distinct algorithms).
   - `Day-6 36Q vs Held-Out 50Q`: **Critical contamination on `#22` (Spanner TrueTime API ↔ `Q39`, Jaccard `0.40` on `GOLDEN_RAW` entities) and `#24` (Paxos internals ↔ `Q49`, Jaccard `0.125`)** with inverted expectations (golden expects mode `8` explore/answer vs protected `Q39`/`Q49` expect abstention). Both cases remain quarantined from clean denominators (`DAY6_CONTAMINATION_EXCLUSIONS.md`).
   - `S4 Preliminary 6Q vs Held-Out 50Q`: `S4-SPANNER` ↔ `Q39` (`TF-IDF 1.000`), `S4-RAG` ↔ `Q05` (`TF-IDF 0.699`), `8` held-out concept mentions — `RESTRICTED — DO NOT TUNE`.
   - `Dev-15 (queries_dev_15.json, 43893328...d5b) vs Held-Out 50Q`: `10` pairs with content-token Jaccard ≥ `0.25` in `/tmp/batch2_ro_audit.json` (including `Dev15:10` ↔ `H50:Q34` Jaccard `0.429` on GraphRAG community detection; `Dev15:3` ↔ `H50:Q06` Jaccard `0.40` on LoRA rank; `Dev15:6` ↔ `H50:Q02` Jaccard `0.40` on attention) — coarse smoke-check only.
2. **Construct & Statistical Limits of Protected 50Q:**
   - **Small abstention denominator (`n = 12`):** Four-arm comparisons (`A` ordinary abstention, `B` unrestricted graph, `C` CourseMapper retry [unimplemented], `D` evidence-qualified post-abstention navigation) differ only post-abstention (`n = 12`), where 95% Wilson CI width is `±28 pp` (`±15.9 pp` at `n = 38`) and McNemar's exact test (`α = 0.05`, power `0.80`) requires `11–12` discordant pairs.
   - **Pseudoreplication (`21` concepts across `38` supported items):** `30/38` supported queries share concepts across `15` groups; `Q22` and `Q29` share the verbatim triple `self_attention REQUIRES matrix_multiplication`; `Q08` and `Q25` share identical `gold_relevant_concepts`.
   - **Boolean condition limitation:** `is_supported` is strictly boolean (`38`/`12`), providing **0** partial-evidence and **0** conflicting-evidence test conditions.

---

## 3. Corrected 14-Step D14–D18 Execution Sequence (Mandatory Before Execution)

This amended sequence replaces all earlier ordering where D15 (50Q) preceded Graph Qualification and where D10 36Q / Day-6 36Q / nonexistent "24 unseen" artifacts were conflated:

| Seq | Stage | Mandatory Gate & Deliverable Condition |
|---:|---|---|
| **1** | **Engineering & Release-Integrity Gates** | Batch 1 (`2933733`) + candidate HF verification (`sigir2027-verified-v5-1`, `116/116 PASS`) + Owner approval of Batch 2 Decisions A–F + P0 security remediations (`12 HIGH`). |
| **2** | **D14.11-B6 Model & Extraction Qualification** | Evaluate adapter configuration, pin Qwen extraction config, pass `12`-passage manifest reproducibility & integrity checks before scaling extraction (fixing prior `lib-qwen` F1 `0.125 < 0.35`). |
| **3** | **D14.12-A Corpus Alignment & Rights/Provenance Qualification** | Execute Owner Decision A (Path A vs Path B), Decision B (1 authoritative 12-domain taxonomy), Decision C (`document_id` & `65/75` attribution backfill without guessing), Decision D (`19` rights holds vs campaign policy, strict **Pearson Option C**). Maintain separate counts for candidate, dev-staged, evidence-qualified, and serving-eligible. |
| **4** | **D14.12-B Runtime & Inference Integration** | Connect qualified V5 corpus, dense embeddings (generating missing `arctic_v5_safe_passages.meta.json`), live intent/evidence signals (modes `1–12` incl. missing `5` & `10`), closed-world response scrubber (`SCRUB-01`), citation validator (`CITE-01`), and security hardening. |
| **5** | **D14.13 D10 36Q Deterministic Regression** | Run `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` strictly as a deterministic regression/smoke suite (route, grounding, locator checks); preserve original query text and historical outputs. Separate cleanly from Day-6 36Q. |
| **6** | **D14.14 Manual Review** | Execute manual review of D10 outputs ONLY after valid answerability and verified evidence fixtures exist from Step 3–4 (not before). |
| **7** | **D14.15 24-Item Diagnostic Gap-Filling Suite** | **Replace the nonexistent "24 unseen queries"** (`cikm_qa_pilot_candidates.jsonl` is `MISSING`) with a new frozen 24-item diagnostic gap-filling suite covering the `3` absent domains and `4` zero-rights domains post-Decision A/D remediation. Diagnostic only — never use as inferential research evidence. |
| **8** | **D14-N Literature & Novelty Audit** | Complete 10-day literature matrix (`LectureBank`, prerequisite extraction, `EduChatQA`, `CourseMapper`, `KnowLP`, `XGraphRAG`, `GraphRAGProv`) locking Archipelago's evidence-qualified post-abstention navigation novelty claim before D15 sign-off. |
| **9** | **Graph Qualification & Human-Gold Validation (BEFORE D15)** | Execute `GRAPH_VALIDATION_PROTOCOL.md` starting on `STANDARD_PILOT_PENDING_QUALIFICATION` (`864` slots / `72` pairs), double-blind + 3rd adjudicator (Krippendorff's `α >= 0.70`), separate `HUMAN_VERIFIED` vs calibrated acceptance, keep `OKF v1/v2` isolated (`0/64` & `0/130` V5 ingested), keep unqualified edges quarantined. **Strictly precedes D15.** |
| **10** | **D15 Experimental Design & Paired Evaluation** | Pre-register protocol (`D15_EXPERIMENTAL_DESIGN_DRAFT.md`), implement Arm C alongside A/B/D under equivalent corpus/graph controls; preserve immutable `50Q` historical set separately; author and execute the **planned `>= 160`-question stratified paired inferential cohort** (`>= 40` each: Supported, Partial evidence, Conflicting evidence, Unsupported — planning target subject to pilot & power analysis, not guaranteed sufficient), double-annotated (`α >= 0.70`), plus optional separate **40–60-question instructor-authored generalization cohort**. |
| **11** | **BIG TEST V2** | Full integrated systems benchmark across qualified corpus, validated graph, 4 retrieval/hybrid/graph arms, all 12 response modes, citation faithfulness, abstention, and end-to-end failure/security acceptance. |
| **12** | **D16 Manuscript** | Write SIGIR `sigconf` paper tracing every claim, table, confidence interval, McNemar/Wilcoxon test, and ablation directly to frozen artifacts from Steps 8–11. |
| **13** | **D17 Demo Preparation** | Build and verify aligned SIGIR live demo (`archipelago-sigir.vercel.app`) showcasing provenance visibility, exact-page links, Pearson Option C handoff, conflicting/partial evidence, and honest abstention. |
| **14** | **D18 Submission & Reproducibility Review** | Independent technical, scientific, double-blind anonymization, CFP page-limit, artifact-reproduction, and rights/quarantine exposure audit before submission. |
