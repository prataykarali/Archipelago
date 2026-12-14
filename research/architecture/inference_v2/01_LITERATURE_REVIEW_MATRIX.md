# 01. Literature Review Matrix (Verified Abstract/Summary Baseline)

> **Provenance Notice:** Bibliographic identifiers and high-level methodology claims below reflect abstract/summary inspection completed on 2026-12-14. Full-text experimental setups are marked `UNVERIFIED_FULL_TEXT` where only abstracts or repository cards were inspected.

| # | Citation & Verified Identifier | Core Problem | Mechanism Adopted in Inference v2 | Inspection Scope |
|---|---|---|---|---|
| 1 | Wallat et al. (ICTIR 2025), DOI `10.1145/3731120.3744592` | Faithfulness vs plausibility/correctness in RAG attributions | Separate passage-grounded entailment from post-hoc plausible citations in Gate I9 | Abstract/summary inspected |
| 2 | Qian et al. (SIGIR-AP 2025), *VeriCite*, DOI `10.1145/3767695.3769505` | Unreliable inline citations in generated answers | Post-generation sentence/claim verification against supporting spans (`lexical_entailment_proxy_v1`) | Abstract/summary inspected |
| 3 | Xia et al. (2024), *ReClaim*, `arXiv:2407.01796` | Coarse document citations hide unsupported claims | Claim-level provenance binding & monotonic status downgrade on unsupported claims | Abstract/summary inspected |
| 4 | Zhu, Yan & Song (JASIST 2016) `10.1002/asi.23677`; Zhu (2017) `10.17918/etd-7224` | Typed scientific relations vs co-occurrence noise | Strict distinction between co-occurrence candidates and verified directed edges (`v5_accepted_semantic_edges=0`) | Abstract/summary inspected |
| 5 | Kamath, Jia & Liang (ACL 2020), DOI `10.18653/v1/2020.acl-main.503` | Selective QA under domain shift | Calibrated abstention (`INSUFFICIENT`, `AMBIGUOUS`, `CONFLICTED`) & Risk-Coverage / AURC reporting | Abstract/summary inspected |
| 6 | He et al. (NeurIPS 2024), *G-Retriever*, `arXiv:2402.07630` | Graph-assisted textual QA without structural hallucination | Subgraph grounding requires verified edges; `verified_hops=0` when unreviewed fixtures are active | Abstract/summary inspected |
| 7 | Edge et al. (2024), *GraphRAG*, `arXiv:2404.16130` | Global vs local graph-assisted synthesis | Explicit separation of global fixture topology from per-query retrieved passage evidence | Abstract/summary inspected |
| 8 | Asai et al. (2024/2025), *OpenScholar* | Scholarly synthesis over scientific literature | Structured scholarly response templates with traceable source attributions | Abstract/summary inspected |
| 9 | Skarlinski et al. (2024), *PaperQA2* | High-precision scientific QA with contradiction awareness | Scoped conflict detection across retrieved passages rather than global corpus polling | Abstract/summary inspected |
| 10 | Gao et al. (EMNLP 2023), *ALCE*, `arXiv:2305.14627` | Benchmarking citation precision & recall in LLMs | Offline grounding & citation recall metrics (`eval_grounding_abstention.py`) | Abstract/summary inspected |
| 11 | Medlar, Kotkov & Glowacka (SIGIR Forum June 2024) | Exploratory academic search empirical limits | Honest corpus scope badges & domain coverage transparency on UI entrypoints | Abstract/summary inspected |
| 12 | Hoeber & Shukla (JASIST Aug 2022), *KLink Search* | Visually linked keyword exploration | Explicit fixture-caveat labeling (`UNVERIFIED FIXTURE`) on non-V5 visual graph affordances | Abstract/summary inspected |
