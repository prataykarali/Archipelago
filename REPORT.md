# Archipelago Mini Vertical Slice (v1.1.2-aligned) — Empirical Report

**Snapshot ID:** `archipelago-mini-v1.1.2-slice-001`  
**Date:** 2026-12-15  
**Model Contract:**
- **Model A (Extraction):** `qwen/qwen4-35b-a3b` (NVIDIA NIM) + GLiNER `urchade/gliner_small-v2.1` (`4e091416cf7c3481db542c2a3d26156916f3a47f`)
- **Model B (Verification):** `facebook/bart-large-mnli` (`d7645e127eaf1aefc7862fd59a17a5aa8558b8ce`) + bibliographic metadata rules (`cites`, `author_of`)
- **Model C (Query Understanding & Drafting/Revision):** `cohere/command-a` (XKIRO)
- **Embeddings & Reranker:** `Snowflake/snowflake-arctic-embed-m-v1.5` (`e58a8f756156a1293d763f17e3aae643474e9b8a`) + `BAAI/bge-reranker-v2-m3` (`953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`) + `faiss-cpu` `IndexFlatIP`

> [!CAUTION]
> **MANDATORY HUMAN AUDIT GATE:** Section 5 contains 20 randomly sampled extracted relations with **BLANK human judgments**. **DO NOT draw conclusions, publish metrics, or proceed to mass ingestion until a human reviewer fills out the `Your Judgment` column (`SUPPORTED` / `NOT SUPPORTED` / `DIRECTION WRONG`).** Automated Model B verification is NOT a substitute for human edge precision auditing — especially given the extraction/ER artifacts documented in Section 6 below.

---

## 1. Ingestion Summary & Per-Stage Counts

| Document ID | Type | File | Parser Path | Pages | Words | Passages |
|---|---|---|---|---:|---:|---:|
| `kwon2023_vllm` | Born-digital research paper | `data/raw/Kwon2023_vLLM.pdf` | `pymupdf_primary` (no OCR) | 16 | 12,927 | 408 |
| `ostep_08_paging` | Born-digital book chapter | `data/raw/08_Paging.pdf` | `pymupdf_primary` (no OCR) | 15 | 5,047 | 158 |
| **Total** | **2 sources** | — | **100% primary** | **31** | **17,974** | **566** |

| Stage | Artifact | Count / Metric | Gate Status |
|---|---|---|---|
| 1. Intake | `data/artifacts/intake.json` | 2 documents, SHA-256 + `sources.yaml` license notes | PASS |
| 2. Parse | `data/artifacts/parse.json` | 12,927 and 5,047 words (`>= 500`/doc); `pymupdf_primary` | PASS |
| 3. Segment | `data/artifacts/segment.json` | 566 passages (408 + 158, `>= 10`/doc), ID `{sha8}::p{page}::off{offset}` | PASS |
| 4. Extract | `data/artifacts/extract.json` | 40 GLiNER entities (across 80 LLM-batched passages), **31 raw relations** (`>= 5`) | PASS |
| 5. Entity Resolution | `data/artifacts/entity_resolution.json` | **28 canonical entities**, **1 merge** (`merge_log.json`), **25 candidate edges** | PASS (1 false merge flagged) |
| 6. Adjudicate (Model B) | `data/artifacts/adjudicate.json` | **20 committable edges** (5 rejected with 0 resolvable evidence), **13 verified (65.0%)**, 0 refuted, **7 unverified (35.0%)** | PASS |
| 7. Graph + Index | `data/artifacts/slice_kuzu.db`, `slice_passages.faiss` | 28 Kùzu nodes, **20 committed edges**, 566 FAISS `IndexFlatIP` (768-dim) vectors | PASS |

**Evidence-kind breakdown across 20 committed edges (22 total evidence refs):**
- `passage_ref`: **13** (`prerequisite_of`, `method_of`)
- `structured_ref`: **9** (`author_of`, `cites`)
- 100% of committed edges have `>= 1` resolvable evidence ref; 100% of passages have SHA-256 + physical page provenance.

---

## 2. Query Outcomes & Per-Claim Verification Traces (`E4-mini`)

| Query | Status | Revision Rounds | Kept Claims (`score >= 0.4`) | Dropped Claims & Reason |
|---|---|---:|---|---|
| **Q1:** *Why do existing LLM serving systems waste KV cache memory, and what throughput improvement does vLLM achieve with PagedAttention?* | `PARTIAL` | 2 / 2 | `c1` (`0.987`, `[55b3b324::p2::off3599]`), `c3` (`0.988`, `[55b3b324::p1::off4106]`), `c4` (`0.965`, `[55b3b324::p1::off4517]`) | Round 0 `c3` (`0.151`, `contradicted_by_evidence con=0.627`); Round 1 `c2` (`0.244`, `contradicted_by_evidence con=0.697`) |
| **Q2:** *How does operating system paging and page tables using fixed-sized page frames motivate PagedAttention's non-contiguous KV cache management in vLLM?* | `PARTIAL` | 1 / 2 | `c1` (`0.506`, `[55b3b324::p5::off7033, 55b3b324::p2::off1398]`), `c4` (`0.980`, `[55b3b324::p5::off4905, 55b3b324::p2::off1945]`), `c5` (`0.993`, `[55b3b324::p6::off8993]`) | Round 0 `c2` (`0.107`, `below_support_threshold`), `c3` (`0.230`, `below_support_threshold`) |
| **Q3:** *What is the depreciation schedule of a Boeing 747?* | `ABSTAIN` | 0 / 2 | None (0 claims) | Model C returned `claims: []`; honest abstention returned. |

**Per-Round Model B Claim Scores (`E4-mini`):**
- **Q1:**
  - *Round 0 (`initial_verify`, before prose):* `c1=0.535 (PASS)`, `c2=0.575 (PASS)`, `c3=0.151 / con=0.627 (FAIL -> revised)`, `c4=0.965 (PASS)`.
  - *Round 1 (`reverify_after_revision_1`):* `c1=0.987 (PASS)`, `c2=0.244 / con=0.697 (FAIL -> revised)`, `c4=0.965 (PASS)`.
  - *Round 2 (`reverify_after_revision_2`):* `c1=0.987 (PASS)`, `c3=0.988 (PASS)`, `c4=0.965 (PASS)` -> `PARTIAL` (2 earlier claims dropped/rewritten).
- **Q2:**
  - *Round 0 (`initial_verify`, before prose):* `c1=0.506 (PASS)`, `c2=0.107 (FAIL)`, `c3=0.230 (FAIL)`, `c4` not yet drafted.
  - *Round 1 (`reverify_after_revision_1`):* `c1=0.506 (PASS)`, `c4=0.980 (PASS)`, `c5=0.993 (PASS)` -> `PARTIAL` (2 unsupported claims dropped).
- **Q3:** Draft produced 0 claims (`ABSTAIN`).

---

## 3. Experiment Arm Comparison (Retrieval vs. Faithfulness Separated)

> [!NOTE]
> `E1-mini` ran with **BGE reranker active** (`rerank_keep_top=5`) and graph traversal disabled, so `E1-mini` is **NOT** equivalent to `F1-mini` (dense-only, reranker off). All F-arms (`F1-mini`–`F4-mini`) ran under the `E4-mini` configuration (qualification on, `sigma`-filtering on).

### Retrieval Signal: Gold-Passage Rank (lower is better; `N/A` for unanswerable Q3)

| Query | BM25 | E1-mini (no graph, rerank ON) | E2-mini (qual ON, filter OFF) | E4-mini (qual ON, filter ON) | F1-mini (dense only) | F2-mini (dense + rerank) | F3-mini (dense + graph) | F4-mini (dense + rerank + graph) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Q1** | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| **Q2** | 2 | 2 | 2 | 2 | 2 | 2 | **4** | 2 |
| **Q3** | — | — | — | — | — | — | — | — |

**Retrieval observations:**
- Dense/hybrid arms improved Q1 gold rank over BM25 (`2 -> 1`).
- On Q2, adding unweighted graph passages without reranking (`F3-mini`) degraded gold rank (`2 -> 4`), whereas BGE reranking over the union (`F4-mini` / `E4-mini`) restored gold rank to `2`.
- `F4-mini` ordering differed from `F1-mini` on **both Q1 and Q2** (top-3 differed on Q1: `F1=[p2::off3368, p5::off7033, p2::off3599]` vs `F4=[p2::off3599, p5::off7033, p1::off4517]`; Q2 top-3 shifted at rank 3 to `p2::off1398`).

### Faithfulness & Answer-Quality Signal (Measured Separately from Rank)

| Query | Arm | Final Status | Kept Verified Claims | Revision Rounds | Dropped Claims |
|---|---|---|---:|---:|---:|
| **Q1** | `E1-mini` (no graph) | `PARTIAL` | 2 (`c1=0.987`, `c4=0.966`) | 1 | 2 (`c2`, `c3` contradicted) |
| **Q1** | `E4-mini` (qualified + `sigma`-filtered graph) | `PARTIAL` | **3** (`c1=0.987`, `c3=0.988`, `c4=0.965`) | 2 | 2 (`c3`, `c2` contradicted) |
| **Q2** | `E1-mini` (no graph) | `PARTIAL` | **4** (`0.980`–`0.992`) | 1 | 4 (`0.006`–`0.104` dropped) |
| **Q2** | `E4-mini` (qualified + `sigma`-filtered graph) | `PARTIAL` | 3 (`0.506`, `0.980`, `0.993`) | 1 | 2 (`0.107`, `0.230` dropped) |
| **Q3** | `E1-mini` / `E4-mini` | `ABSTAIN` | 0 | 0 | 0 |

**Key empirical separation:** On Q1, `E1-mini` and `E4-mini` had identical gold rank (`1`), yet `E4-mini`'s graph-augmented context enabled 3 verified claims vs 2. Conversely, on Q2, `E1-mini` achieved 4 revised verified claims (`0.980`–`0.992`) vs `E4-mini`'s 3 claims (`0.506`–`0.993`), demonstrating that graph expansion does **not** automatically improve claim-level yield on every query.

---

## 4. Runtime, Token Cost, & Filtering Recall Impact

- **Prompt Cache Totals (`logs/prompts/`, 50 cached calls):** `32,766` prompt tokens + `14,502` completion tokens = **`47,268` total tokens** (`149.6s` cumulative uncached LLM time across ingestion + 2 runs of experiments).
- **Per-Query Cost & Latency (cached replay vs uncached):**

| Query | E4-mini Total Tokens | E4-mini Cached Latency (ms) | E1-mini Total Tokens | Filtering Recall Impact (`graph_before -> graph_after`, dropped) |
|---|---:|---:|---:|---|
| **Q1** | 7,145 | 12,051.9 | 3,841 | `4 -> 4` (**0 dropped**; `sigma` range `0.570`–`0.710 >= 0.3`) |
| **Q2** | 4,927 | 12,009.3 | 4,436 | `4 -> 4` (**0 dropped**; `sigma` range `0.505`–`0.652 >= 0.3`) |
| **Q3** | 816 | 754.7 | 816 | `0 -> 0` (0 traversed edges; dense candidates untouched) |

---

## 5. Mandatory Blank 20-Relation Human Audit Table

> [!WARNING]
> **DO NOT SKIP THIS TABLE.** The slice exported 20 random committed edges below. A human domain reviewer MUST fill the `Your Judgment` column (`SUPPORTED` / `NOT SUPPORTED` / `DIRECTION WRONG`) before drawing any scientific conclusions or scaling to mass ingestion.

| # | Relation | Model B Status (Conf) | Evidence | Your Judgment (`SUPPORTED` / `NOT SUPPORTED` / `DIRECTION WRONG`) |
|---:|---|---|---|---|
| 1 | `(researcher::ying_sheng) -[author_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.950) | `bib::kwon2023_vllm::author::ying_sheng` (Author roster match: Ying Sheng) | |
| 2 | `(researcher::woosuk_kwon) -[author_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.950) | `bib::kwon2023_vllm::author::woosuk_kwon` (Author roster match: Woosuk Kwon) | |
| 3 | `(method::pagedattention) -[method_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.801) | `55b3b324::p2::off898` (p.2) | |
| 4 | `(method::batching) -[method_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `unverified` (0.212) | `55b3b324::p1::off6908` (p.1) | |
| 5 | `(concept::page_table) -[prerequisite_of]-> (concept::offset_within_the_page)` | `unverified` (0.028) | `0307d990::p3::off2357` (p.3) | |
| 6 | `(researcher::siyuan_zhuang) -[author_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.950) | `bib::kwon2023_vllm::author::siyuan_zhuang` (Author roster match: Siyuan Zhuang) | |
| 7 | `(method::vllm) -[method_of]-> (paper::in_this_paper)` | `unverified` (0.265) | `55b3b324::p2::off3844` (p.2) | |
| 8 | `(researcher::zhuohan_li) -[author_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.950) | `bib::kwon2023_vllm::author::zhuohan_li` (Author roster match: Zhuohan Li) | |
| 9 | `(method::preemptive_request_scheduling) -[method_of]-> (paper::in_this_paper)` | `verified` (0.838) | `55b3b324::p2::off3599` (p.2) | |
| 10 | `(researcher::remzi_h_arpaci_dusseau) -[author_of]-> (paper::operating_systems_three_easy_pieces_chapter_18_paging_introduction)` | `verified` (0.950) | `bib::ostep_08_paging::author::remzi_h._arpaci-dusseau` (Author roster match: Remzi H. Arpaci-Dusseau) | |
| 11 | `(method::paging) -[method_of]-> (researchtask::virtualizing_memory)` | `verified` (0.966) | `0307d990::p1::off1261` (p.1) | |
| 12 | `(method::vllm) -[method_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `unverified` (0.067) | `55b3b324::p1::off4517` (p.1) | |
| 13 | `(researcher::andrea_c_arpaci_dusseau) -[author_of]-> (paper::operating_systems_three_easy_pieces_chapter_18_paging_introduction)` | `verified` (0.950) | `bib::ostep_08_paging::author::andrea_c._arpaci-dusseau` (Author roster match: Andrea C. Arpaci-Dusseau) | |
| 14 | `(concept::page_table) -[prerequisite_of]-> (concept::address_translation)` | `unverified` (0.343) | `0307d990::p3::off1403` (p.3) | |
| 15 | `(concept::virtual_page_number_vpn) -[prerequisite_of]-> (concept::address_translation)` | `unverified` (0.470) | `0307d990::p3::off1936` (p.3) | |
| 16 | `(method::pagedattention) -[method_of]-> (researchtask::llm_serving)` | `unverified` (0.328) | `55b3b324::p2::off1945` (p.2) | |
| 17 | `(researcher::lianmin_zheng) -[author_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.950) | `bib::kwon2023_vllm::author::lianmin_zheng` (Author roster match: Lianmin Zheng) | |
| 18 | `(concept::offset_within_the_page) -[prerequisite_of]-> (concept::address_translation)` | `verified` (0.616) | `0307d990::p3::off1936` (p.3) | |
| 19 | `(researcher::cody_hao_yu) -[author_of]-> (paper::efficient_memory_management_for_large_language_model_serving_with_pagedattention)` | `verified` (0.950) | `bib::kwon2023_vllm::author::cody_hao_yu` (Author roster match: Cody Hao Yu) | |
| 20 | `(paper::operating_systems_three_easy_pieces_chapter_18_paging_introduction) -[cites]-> (paper::reprinted_in_bell_and_newell_computer_structures_readings_and_examples)` | `verified` (0.950) | `bib::ostep_08_paging::cite::...` (`[KE+62] "One-level Storage System"`) | |

---

## 6. Shortcuts, Gate Failures, & Honest Empirical Findings

1. **`# SLICE-SHORTCUT:` Inventory:**
   - `archipelago/slice/verifier.py:208` — `confidence` uses raw `facebook/bart-large-mnli` `entailment_prob` without probability calibration (temperature scaling / Platt calibration deferred).
   - `archipelago/slice/ingest_stages.py` (`MAX_PASSAGES_FOR_LLM_PER_DOC = 40`): caps Model A LLM extraction to the first 40 non-reference passages per document (totaling 80 passages across the 2 docs) to keep CPU/API latency bounded in the vertical slice.
2. **Observed Extraction & Entity Resolution Failure Modes (Why Human Audit Matters):**
   - **False Cosine Merge (Weakest Stage):** `concept::page_size` merged into `concept::page_table` with Arctic-Embed cosine `0.9319 >= 0.92` (`data/artifacts/merge_log.json`). Those are distinct concepts; the `>= 0.92` cosine heuristic caused a semantic collapse, confirming why Contract 2 flags it as the weakest stage and why reversible `merge_log` entries are essential.
   - **Deictic Entity Artifact:** Model A emitted `"In this paper"` as a `Paper` entity (`paper::in_this_paper`), and `edge::0015::method_of` (`preemptive_request_scheduling -> paper::in_this_paper`) passed NLI entailment (`0.838`) against the passage containing `"In this paper, we observe... preemptive request scheduling"`.
   - **Spurious Seed Match on OOD Query:** In Q3 (`"Boeing 747"`), Arctic-Embed matched `"Boeing 747"` to `paper::palm` at cosine `0.761 >= 0.72` (short-string anisotropy). No edges traversed (`0`), and Model C + Model B still abstained cleanly (`ABSTAIN`).
   - **Provider Failures & Resolutions:** Initial Model A candidate `nvidia/nemotron-3.5-lightning-30b-a3b` exhausted `max_tokens` on internal `reasoning_content` and returned empty `content`; resolved by switching Model A to non-thinking `qwen/qwen4-35b-a3b` and enforcing `NVIDIA_MIN_MAX_TOKENS = 1024`.
3. **Acceptance Tests & Quality Baseline:**
   - All **12 Contract 6 acceptance tests** in `tests/test_slice.py` pass (`12 passed`), plus all **9 HF/stabilization contract tests** (`tests/unit/test_hf_repository_routing.py`, `tests/contract/test_stabilization_contracts.py` -> `21 passed`).
   - `ruff check` and `mypy --strict` pass with 0 errors across `archipelago/slice/`.
   - **Pre-existing repo debt (outside slice):** `python3 -m pytest tests/unit/ -m unit --maxfail=5` fails on 4 pre-existing tests (`test_chat_ui_contract.py`, `test_citation_integrity_policy.py`, `test_auth_boundary.py`), and `scripts/quality_gate.py` fails 4 gates (including 70 legacy files > 500 lines).

---

## 7. Honest Verdict: Is It Working and Worthy for SIGIR Level?

**Is the v1.1.2 vertical slice working?**  
**Yes — mechanically and architecturally.** Every contract (1–6) now runs end-to-end on real born-digital PDFs with genuine Kùzu endpoint typing, FAISS Flat + Arctic-Embed + BGE reranking, strict 3-model separation (`qwen4-35b-a3b` / `bart-large-mnli` / `command-a`), graph-side-only `sigma`-filtering, pre-prose claim verification + revision loops, Python quote/metadata checks, and `12/12` passing acceptance tests.

**Is the broader repo / current slice worthy of a SIGIR paper submission as-is?**  
**Not yet — it is a solid architectural prototype, NOT yet SIGIR-submittable empirical evidence.** Specifically:
1. **Scale & Statistical Power:** 2 documents (566 passages, 20 committed edges, 3 queries) is a smoke slice, not a SIGIR evaluation (`n >= 50–100+` queries with human-adjudicated qrels, statistical significance tests, and multi-domain corpora).
2. **Pre-existing Codebase Debt:** Outside `archipelago/slice/`, the legacy codebase (`host_inference/` + `archipelago/inference/`) has 4 failing baseline unit tests, 70 files exceeding 500 lines (`quality_gate.py` failing), and drifted relation vocabularies (`AUDIT.md`).
3. **Genuine Methodological Weaknesses Exposed by This Slice:**
   - Uncalibrated `>= 0.92` cosine entity resolution produced a real false merge (`page_size -> page_table`).
   - Raw `bart-large-mnli` entailment missed true relations (`vllm method_of Paper` scored `0.067`, `page_table prerequisite_of address_translation` scored `0.343`) while passing a deictic artifact (`preemptive_request_scheduling method_of in_this_paper` at `0.838`).
   - `F3-mini` (graph without reranker) actually *hurt* Q2 rank (`2 -> 4`), and `E4-mini` vs `E1-mini` showed mixed claim-yield (`+1` on Q1, `-1` on Q2).
4. **What makes it SIGIR-worthy next:** These honest failure modes *are* strong SIGIR diagnostic insights once you: (a) fill the 20-relation human audit, (b) fix deictic entity resolution & calibrated/LLM-assisted ER, (c) wire the v1.1.2 slice verifier into the serving/evaluation pipeline over the full 105-PDF `Library_books` corpus + held-out queries, and (d) resolve the failing legacy UI/auth/citation unit tests.
