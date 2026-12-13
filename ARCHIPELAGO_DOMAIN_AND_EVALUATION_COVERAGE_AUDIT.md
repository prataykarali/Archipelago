# Archipelago — Domain & Evaluation Coverage Audit

**Scope:** SIGIR research branch, private Hugging Face releases, graph records, evaluation datasets, sprint documentation.
**Mode:** Read-only audit of research artifacts. No corpus, graph, evaluation dataset or protected question was modified.
**Audit date:** 2026-12-13 (UTC).
**Author:** Kombai audit agent, at the request of the project author.

Every number below is traceable to a file, manifest or reproducible command. Where something could not be
determined it is marked **UNKNOWN**; nothing is inferred from prose plans.

---

## 1. Executive findings

1. **The released corpus and the released graph are real but semantically unqualified.** The
   `sigir2027_verified_v5` release contains 23,352 passages over 80 sources, a 272 MB Kùzu graph with
   22,987 candidate concepts and 78,828 candidate pairs — and **0 accepted semantic edges**
   (`approved_slots=0`, 1,728/1,728 FIX07 slots `accepted=false`). The release itself stamps
   `production_approved=false`, `human_gold_qualified=false`, `accepted_semantic_edges=0`.
2. **The corpus is legally usable only in a conditional development scope.** 23,352/23,352 passages are
   `production_authorized=false`, `redistribution_authorized=false`, `reuse_predictions_authorized=false`,
   `semantic_promotion_authorized=false`. 13,504 are dev-conditional (text-scope review pending), 9,848 are
   quarantined. Usable evidence today = 13,504 passages, not 23,352. All content is CC-licensed and the
   production hold is **campaign policy, not a licence term** (§4) — so it is a decision the authors control,
   whereas 19 sources need real rights resolution (§3.1).
3. **Domain coverage is 20 raw labels, not 12 canonical domains.** Labels are inconsistent in case and
   granularity (`algorithms`, `data_structures`, `discrete_mathematics`, `DSA_Discrete_Mathematics` are four
   overlapping labels; `Operating Systems` is capitalised). Three of the twelve curriculum domains have **no
   representation at all**: Compiler Design, Automata Theory, Information Security.
4. **Domain labels overstate coverage.** 38,968 of 51,842 concepts (75%) have no linked passage. Every concept
   outside the four day-01 base labels has `mention_count = 0` and `passage_count = 0`. No concept is
   `canonicalization_verified`. A domain being present as a label is therefore *not* evidence of coverage.
5. **Machine Learning, AI, DSA and `algorithms` have zero rights-qualified passages.** ML 2,085/2,085
   quarantined; `algorithms` 1,116/1,116; `data_structures` 538/538; Artificial Intelligence 265/265. The
   rights-qualified corpus is concentrated in Computer Networks (2,427), discrete mathematics (3,795),
   Distributed Systems (1,607), Software Engineering (1,379) and Operating Systems (1,707).
6. **The 36 diagnostic cases are the D10 set: genuinely 12 domains × 3 question types.** Confirmed from data,
   not documentation. But the set has **no gold answer, no gold citation, no expected response mode, no
   hop label, and 0/36 human judgements**. All eight "unmatched" cases are abstentions the harness produced,
   not expectations the set encodes.
7. **None of the 36 diagnostic cases is answerable from the released corpus.** 0/36 expected reference works
   (OSTEP, Stallings, Silberschatz, CLRS, Tanenbaum, Aho, Hopcroft, Deisenroth, Ross, Sommerville, Mano) appear
   among the 80 ingested sources.
8. **None of the 50 protected questions is answerable from the released corpus either.** 0/38 supported
   questions targets a document with any V5 passage, and 0/38 expected concepts has a source-backed concept.
   The protected set targets the older 610-concept `okf_graph.json` lineage (27/38 expected docs appear there).
   Two different corpora are being reported as one system.
9. **The 50-question set is IT/IR-flavoured, not 12-domain.** Categories: 20 core concept, 18 relational,
   12 unsupported. Only 21 distinct concepts; 30 of 38 supported questions reuse a concept already used by
   another question, across 15 concept groups. One relation triple is duplicated verbatim.
10. **The four experimental arms cannot be fairly compared on this set.** Arms differ only after abstention,
    and only 12 questions are abstention-eligible. Arm C (CourseMapper-style retry) is **not implemented**;
    Arm B is an opt-in flag; Arm D is gated behind a flag that is false in every recorded run. With 0
    qualified edges the graph arm is provably vacuous: graph-on vs graph-off parity was 36/36.
11. **There is no "24 additional diagnostic challenges" set and no 150–200 question cohort plan.** Closest
    artifacts are a 24-item annotation-QC sample and 12-query retrieval pools; the largest planned cohort is
    48 (S5-V3) / 72 (S5-V3.1), both unlabelled.
12. **The two HF repositories were not actually usable before this audit.** Both were pinned correctly, but
    (a) the resolver served a stale 51-file inventory while the repo holds 524 files, (b) every canonical book
    alias pointed at pre-layout `textbooks/` and `papers/` paths that no longer exist, (c) the shipped
    `SHA256SUMS.json` referenced paths that were moved during the layout migration (109/110 entries in
    `graphier` unresolvable), and (d) the embedding shape check had nothing to check against because the
    sidecar `meta.json` does not exist. These are now verified and repaired (§11, Appendix C).

---

## 2. Provenance

### 2.1 Source control

| Item | Value |
|---|---|
| Repository | `/home/pratay-karali/Desktop/archipelago` |
| Branch | `sigir/vercel-layout-v1` (research) |
| HEAD | `cd5f5abbdf64689fe4b4af2016fd49f38ce92174` — *fix(day6): partial support read the wrong keys; precedence set by measurement* |
| HEAD date | 2026-12-13 08:51:37 +0530 |
| Divergence | ahead 29 of `origin/sigir/vercel-layout-v1` (`d767384`) |
| Production branch | `origin/HEAD → session3-stable` (`4c8f6e9`) |
| Working tree at audit start | clean |
| Rollback tag | `d11-a4-frozen` → commit `3c724431edd11e8b987e9150b7a526675cc6501f` (code baseline, **not** a dataset freeze) |

The research/production separation holds: no SIGIR work is on `session3-stable`.

### 2.2 Hugging Face releases (live-verified 2026-12-13)

| Repository | Visibility | `main` | `sigir2027-layout-v1` | Files | Size |
|---|---|---|---:|---:|---:|
| `Prataykarali/Library_books` | private | `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` | same | 524 | 0.81 GB |
| `Prataykarali/graphier` | private | `3aa89d8875c9ad673ee86c39b76fb15b57399efe` | same | 543 | 7.77 GB |

Both SHAs match the pins in `host_inference/hf_revision.py:7-10`. `main`, `sigir2027-layout-v1` and the
release branches all carry the same verified payload.

Additional branches present: `sigir2027-verified-v5-460654496f423d88`
(Library `46a782a279c7…`, graphier `7f5ea5d004322f34…`), `day05-freeze-460654496f423d88`
(`9e9be865…`, `14b0f668…`), `legacy-main-backup-20261208` (`893d97d1…`, `08a4dd93…`, also a tag).

The release audit records the **pre-push** state (`day05-freeze`: graphier 657 files / 9,449.61 MB,
Library 347 files / 557.33 MB). The current `main` trees are smaller (543 / 524 files, 7.77 / 0.81 GB) because
earlier ingestion snapshots were pruned during the layout migration. Not an error, but the two cannot be
compared file-for-file.

Release identity `460654496f423d88`: source commit `6e2c63980abad2bc6d4011c86139e55c5a173757`,
generated `2026-12-08T14:02:45Z`. Conflicting older pin `b0561c76a4c5a7a8cb1fe3bd91b389280d504cbd`
(`archipelago/corpus/catalog_types.py:12`) **exists** (2026-11-24) and is used only by
`archipelago/corpus/acquire.py` as the corpus parent snapshot — it is not a runtime pin, but the constant name
`PARENT_HF_REVISION` invites confusion with `hf_revision.LIBRARY_REVISION`.

### 2.3 Artifact checksums (recomputed locally)

| Artifact | SHA-256 | Matches documented value |
|---|---|---|
| `sigir2027_verified_v5/passages/cumulative_passages.jsonl` | `9026255e9647…` → `902625255e9647212a0dd326d00b3da8a615d11bbf691a11cd0a66a93b0646e7` | yes (BIG TEST V2 V5 report) |
| `docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` | `c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99` | yes (D14 baseline manifest) |
| `research/d5_sigir_evaluation/queries_heldout_50.json` | `9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a` | yes (REPRODUCIBILITY.md) |
| `research/d5_sigir_evaluation/queries_dev_15.json` | `43893328d55fc5cb0b6f583ee7a20ab0eb36c95e686122db75703d6e6dadbd5b` | yes |
| `research/d5_sigir_evaluation/passage_qrels.json` | `b3e55ab147907940c6cd90ea5273284558037363066c4cfdd199efa0743bc8a2` | yes |
| `host_inference/fixtures/okf_graph.json` (v1) | `9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76` | yes (`GRAPH_V1_SHA256`) |
| `host_inference/fixtures/okf_graph_v2_d14.json` | `4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac` | yes (`D14_GRAPH_V2_MANIFEST`) |
| `research/d5_sigir_evaluation/qrels.tsv` | `ffb36798d9340f7d4cb122d65afd2dec55811e6650754a397d91a90751c968a1` | no documented value |
| `tests/evaluation/golden_queries.yaml` | `50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3` | no documented value |

The frozen corpus checksum matching its release stamp is the strongest provenance result in this audit.

---

## 3. Domain coverage (authoritative inventory)

Source: `shared corpus_manifest.json` (105 canonical documents) cross-joined to
`cumulative_passages.jsonl` (23,352 rows) and `fix01h_passage_processing_manifest.json` (rights decisions per
passage), plus `graph/cumulative_concepts.jsonl` (51,842 rows).

| Domain (as labelled) | Sources | Ingested passages | Dev-conditional | Quarantined | Candidate concepts | Source-backed concepts | Concepts w/ ≥2 passages |
|---|---:|---:|---:|---:|---:|---:|---:|
| `discrete_mathematics` | 3 | 3,798 | 3,795 | 3 | 6,325 | 6,325 | 2,222 |
| `Computer Networks` | 8 | 2,427 | 2,427 | 0 | 4,777 | 0 | 0 |
| `Machine Learning` | 3 | 2,085 | **0** | 2,085 | 6,152 | 0 | 0 |
| `Operating Systems` | 4 | 1,811 | 1,707 | 104 | 3,481 | 0 | 0 |
| `Linear Algebra` | 4 | 1,676 | 232 | 1,444 | 2,883 | 0 | 0 |
| `Distributed Systems` | 3 | 1,607 | 1,607 | 0 | 3,792 | 0 | 0 |
| `Statistics` | 4 | 1,595 | 192 | 1,403 | 2,208 | 0 | 0 |
| `Optimization` | 4 | 1,383 | 183 | 1,200 | 2,655 | 0 | 0 |
| `Software Engineering` | 4 | 1,379 | 1,379 | 0 | 2,573 | 0 | 0 |
| `algorithms` | 1 | 1,116 | **0** | 1,116 | 3,558 | 3,558 | 1,354 |
| `Information Retrieval` | 4 | 789 | 162 | 627 | 2,058 | 0 | 0 |
| `Computer Architecture` | 6 | 754 | 445 | 309 | 2,010 | 0 | 0 |
| `Computer Vision` | 5 | 558 | 124 | 434 | 1,969 | 0 | 0 |
| `Database Systems` | 7 | 538 | 354 | 184 | 1,652 | 0 | 0 |
| `data_structures` | 1 | 538 | **0** | 538 | 1,282 | 1,282 | 544 |
| `DSA_Discrete_Mathematics` | 10 | 531 | 490 | 41 | 1,709 | 1,709 | 599 |
| `Artificial Intelligence` | 2 | 265 | **0** | 265 | 975 | 0 | 0 |
| `Probability` | 3 | 226 | 226 | 0 | 730 | 0 | 0 |
| `Deep Learning` | 2 | 148 | 53 | 95 | 594 | 0 | 0 |
| `Natural Language Processing` | 2 | 128 | 128 | 0 | 459 | 0 | 0 |
| **Total** | **80** | **23,352** | **13,504** | **9,848** | **51,842** | **12,874** | — |

**Canonical identifiers.** There is no single identifier scheme. Four coexist:

| Scheme | Definition | Values |
|---|---|---|
| Corpus `CANONICAL_DOMAINS` | `archipelago/corpus/catalog_types.py:14-27` | 12 textbook domains |
| Graph `ACADEMIC_DOMAINS` | `okf/graph/d14_schema.py:57-70` | 12, three labels differ ("Compilers & Languages" vs "Compiler Design", etc.) |
| Release passage labels | `cumulative_passages.jsonl` | **20 free-text labels** (table above) |
| Runtime graph labels | `okf_graph_v2_d14.json` | 12 canonical + `General Computer Science` (282) + `Natural Sciences` (4) |

`archipelago/corpus/pipeline.py:89` silently defaults an unknown domain to `AI & Machine Learning`, and
`license_gate.py:89-93` rejects any label outside `CANONICAL_DOMAINS`. Any future ingest using the release
labels (`Operating Systems`, `DSA_Discrete_Mathematics`) will be rejected by the licence gate or misclassified.

**Absent curriculum domains.** No passage, concept or document carries: Compiler Design / Compilers,
Automata Theory / Theory of Computation, Information Security / Cryptography. The 36-case set has 3 cases in
each of those three domains.

**Weak evidence connectivity.** `mention_count` is non-zero for exactly 12,874 concepts, all in the four
day-01 base labels. For the other 16 labels — including all AI/ML, IR, DB, OS and networks — concepts exist
with **no mention and no passage**. Concepts are `PROVISIONAL` (45,581) or `PROVISIONAL_LEXICAL_GROUP`
(6,261); `canonicalization_verified=false` for all 51,842. 352 concept names appear under more than one
domain (e.g. `priority queue` under both `algorithms` and `data_structures`), with no disambiguation.

### 3.1 Root cause of the zero-rights domains: source-level quarantine

The domain-level zeros are not a domain policy — they are **19 individual sources that are 100% quarantined**
(`SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json`, `corpus_audit.sources`, `safe_conditional_passages == 0`):

| Blocked source | Passages | Domain it empties |
|---|---:|---|
| `ERICKSON-ALGORITHMS` | 1,116 | `algorithms` (0/1,116 dev-conditional) |
| `ODS-PSEUDOCODE` | 538 | `data_structures` (0/538) |
| `SPRINGER-METALEARNING`, `SPRINGER-AUTOML-2019`, `SPRINGER-AUTOML-SURVEY-2024` | 2,085 | `Machine Learning` (0/2,085) |
| `SPRINGER-DISTRIBUTED-DRL-SURVEY`, `SPRINGER-INVERSE-RL-SURVEY` | 265 | `Artificial Intelligence` (0/265) |
| `HEFFERON-LINALG-4E` | 1,444 | most of `Linear Algebra` (232/1,676 survive) |
| `OPENINTRO-STATISTICS-4E` | 1,403 | most of `Statistics` (192/1,595 survive) |
| `HILDEBRAND-OPTIMIZATION-BOOK1` | 1,200 | most of `Optimization` (183/1,383 survive) |
| `WATT-ENG-DBDESIGN-2014` | 184 | part of `Database Systems` (354/538 survive) |
| 10 further sources (`ANGELOPOULOU-CORG-2022`, 4× `SPRINGER-*-SURVEY`, 2× `LIPICS-ECRTS/SEA`, `SPRINGER-NTCIR`) | 613 | thinning of Architecture, CV, IR, OS |

Consequence: **remediating 4 sources (`ERICKSON-ALGORITHMS`, `ODS-PSEUDOCODE`, the 3 Springer ML/AI books,
`HEFFERON-LINALG`)** would restore two whole domains and most of a third. This is a bounded rights task, not a
corpus-rebuild task, and it is the cheapest path to making the paper's multi-domain claim true.

**Discrepancy to resolve.** The Kùzu release contains 22,987 `CandidateConcept`, while
`cumulative_concepts.jsonl` in the same release contains 51,842 rows. Which artifact is authoritative is
**UNKNOWN**; they are not reconciled by any manifest in either repository.

---

## 4. Corpus qualification funnel

```
DISCOVERED      105 canonical PDFs (corpus_manifest.json: books 33, papers 72)
                    │  └─ plus 419 archive/ingestion + archive/legacy files (not in the release payload)
                    ▼
INGESTED         80 sources → 23,352 passages          (25 declared documents produced 0 passages)
                    │   ○ 42 named PDFs present but uningested, incl. every OSTEP chapter,
                    │     Vaswani2017, Devlin2018_BERT, Hu2021_LoRA, Karpukhin2020_DPR,
                    │     Lewis2020_RAG, Edge2024_GraphRAG, Rafailov2023_DPO, Ho2020_DDPM
                    ▼
RIGHTS-QUALIFIED 13,504 dev-conditional passages (rights_scope_disposition = CONDITIONAL_TEXT_SCOPE_REVIEW)
                    │   ✗ 9,848 quarantined (rights_scope_disposition = HOLD)
                    ▼
EVIDENCE-QUALIFIED  0 passages carry recorded claim-support/entailment verification
                    │   ○ quality_review = PENDING (5,452) or null (17,900); quality_flags empty everywhere
                    ▼
SERVING-ELIGIBLE    0 passages (production_authorized=false × 23,352; redistribution=false × 23,352)
                    ▼
EVALUATION-QUALIFIED 0 questions with gold answers or human qrels (see §5, §6)
```

Named exclusions and failures, all evidenced:

* `execution_authorized=false`, `production_authorized=false`, `reuse_predictions_authorized=false`,
  `semantic_promotion_authorized=false` on **every** one of the 23,352 passages.
* `locator_status`: PASS 23,272, HOLD 80.
* Hold reasons: `FIX01F_SOURCE_RIGHTS_HOLD` 9,736; `EXPLICIT_PAGE_GRANT_NOT_RECOVERED` 13,504 (this is the
  dev-conditional population); combinations 109; `EXACT_LOCATOR_EVIDENCE_NOT_RECOVERED` 3.
* FIX07 semantic quarantine: 1,728 pairs, `accepted=false` ×1,728, `production_eligible=false` ×1,728
  (lanes: DEFER_DIAGNOSTIC_FLAG 576, STANDARD_PILOT_PENDING_QUALIFICATION 864, DEFER_DRAFT_IDENTITY 288).
* FIX02B locator exclusions: 42/42 verified inside the FIX01H quarantine.

**Licences.** All 23,352 passages are CC-BY-4.0 (11,830), CC-BY-SA-4.0 (3,971), CC-BY-SA-3.0 (5,097),
CC-BY-SA-2.5 (1,444), CC-BY-2.5-CA (538), CC-BY-3.0 (472). **No Pearson or other commercial text is in the
corpus.** One source additionally carries a `CC-BY-NC-SA-3.0` component; it is quarantined.

**The blocker is campaign policy, not licensing.** In the release audit, all **80/80** sources are
`original_pdf_redistribution: PROHIBITED_BY_CAMPAIGN_POLICY` and `production_answer_exposure: HOLD`, including
the 62 pure-CC-BY-4.0 sources. Source categories: `PUBLISHER_TEXT_CONDITIONAL` 53, `UNRESOLVED_SOURCE_SCOPE` 14,
`GENERAL_TEXT_CONDITIONAL` 7, `MATERIAL_OR_EDITION_REVIEW` 5, `HAILPERIN_DERIVATIVE_CONDITIONAL` 1.

This distinction matters for the SIGIR plan: CC-BY-4.0 text may be redistributed and used for inference *by
licence*, so the zero-production state is an internal policy choice that the authors can change. Quarantined
sources held for `UNRESOLVED_SOURCE_SCOPE` or `MATERIAL_OR_EDITION_REVIEW` are the ones that need real
rights work.

### 4.1 Pearson eBook Library (commercial source)

* Catalogue record: `catalogs/pearson_bookshelf.json` — 40 titles, `ingestion_tier: "deep"`, 8 subject groups
  (Electronics & Embedded Systems 8; Signal Processing & Mathematics 5; Computer Networks & Security 5;
  Compilers & Algorithms 5; AI & ML 5; Databases & Web Engineering 4; Operating Systems & Architecture 4;
  General CS & Engineering 4). `pearson_public.json` mirrors the same 40 titles without subscription IDs.
* **Ingested passages: 0.** No Pearson source ID appears among the 80 ingested sources; all corpus licences are
  CC. The 17 textual occurrences of "Pearson" in `cumulative_passages.jsonl` are bibliography strings inside
  CC-licensed papers, not Pearson content.
* Live portal check (2026-12-13, institutional account supplied by the author): the SSO endpoint authenticated
  and issued a tenant token (user type `EU`, role `SINGLEUSER`), but the reader shell would not establish a
  session in an automated browser, and the public `/catalogue` route returned `AccessDenied`. The landing page
  advertises "4000+ Titles" and "Campus only access / Anywhere access".
* Consequence: Pearson is **catalogue-only**. It cannot become SERVING-ELIGIBLE without a redistribution
  licence; the audit records it as DISCOVERED, not INGESTED. Reader deep-links
  (`/wr/pdfviewer.html?subscriptionId=…#book/{id}/page/{n}`) are an access mechanism, not corpus evidence.

---

## 5. The 36 diagnostic cases (actual distribution)

Authoritative file: `docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`
(sha256 `c10a7da5…7f99`, 36 rows × 35 columns). Corroborating copies:
`D10_ANSWER_GROUNDING_DIAGNOSTICS.csv` (5 columns, test-asserted at 36 rows),
`D14_10_ORIGINAL_36Q_AUTHOR_RETEST_PACKET_NEW_V1.csv` (blank retest packet),
`docs/reports/D10_S4_AUTHOR_TEST_WORKSHEET.csv` (same 36 + 6 unrelated high-exposure rows).

**The 12 × 3 design is confirmed from data, not documentation.** One A/B/C case per domain:

| Dimension | Count |
|---|---:|
| Operating Systems / Database Systems / Data Structures & Algorithms / Computer Networks | 3 each |
| Compilers & Languages / Automata & Computation / Mathematics for Computing | 3 each |
| Probability & Statistics / Information Security / AI & Machine Learning | 3 each |
| Software Engineering / Computer Architecture | 3 each |
| **Total** | **36** |
| `A_definition` | 12 |
| `B_technical_evidence` | 12 |
| `C_prereq_relation` | 12 |
| Cases with multiple supporting sources | **MISSING** (no field) |
| Cases requiring graph evidence | 12 (the C type, by construction) — not labelled as such |
| Cases requiring abstention | **MISSING** as an expectation; 8 observed as `unmatched` |
| Cases with ambiguous or conflicting evidence | 0 labelled; **MISSING** as a field |
| Cases with gold answer / gold citation | **0 / 36** |
| Cases with human judgement | **0 / 36** (columns present, empty) |
| Single-hop vs multi-hop | **MISSING** |
| Expected response mode | **MISSING** (only observed `after_route`) |

Observed outcomes recorded in the file (these are system behaviour, not expectations):

| `after_route` | n | | `after_grounding_status` | n |
|---|---:|---|---|---:|
| GRAPH_SYNTHESIS | 20 | | verified | 14 |
| MULTI_CONCEPT | 9 | | source_linked | 12 |
| GENERAL_EXPLANATION | 6 | | partial | 2 |
| DISCONNECTED | 1 | | unmatched | 8 |

The 8 unmatched cases are AUT-B, SEC-A, SEC-C, SE-A, SE-B, SE-C, COA-A, COA-C.

**Answerability from the released corpus: 0/36.** No expected reference work is among the 80 ingested
sources: OSTEP, Stallings (OS/COA/crypto), Silberschatz, Elmasri, CLRS, Levitin, Tanenbaum, Aho, Hopcroft,
Deisenroth, Ross, Rafailov, Veličković, Ho, Sommerville and Mano are all absent. The observed `verified`
statuses therefore describe the older runtime graph, not the released corpus.

---

## 6. The 50 protected questions

File: `research/d5_sigir_evaluation/queries_heldout_50.json` (sha256 `9e394309…103a`, exactly 50 records,
array indices 0–49, IDs `Q01`–`Q50`). No version, date, author, licence or split field inside the file.

**Structure.** Seven keys per record (`query_id`, `category`, `query`, `expected_concept`,
`expected_canonical_doc`, `is_supported`, `gold_relevant_concepts`); `Q21`–`Q38` add
`expected_relation {from, rel, to}`.

| Dimension | Distribution |
|---|---|
| Category | core concept 20 (Q01–Q20) · relational 18 (Q21–Q38) · unsupported/abstention 12 (Q39–Q50) |
| `is_supported` | true 38 · false 12 |
| Domain | **no domain field** → UNKNOWN (nearest proxy is source-document family) |
| Response mode | **no field**; category is the only proxy |
| Evidence condition | **no field**; binary supported/unsupported only — no "partial" or "conflicting" condition exists |
| Relation types | USES 11 · REQUIRES 4 · CONTRASTS_WITH 2 · APPLIES_TO 1 |
| Single/multi-hop | **no field** → UNKNOWN |
| Distinct expected documents | 15 (Vaswani 7, DPR 6, BERT 3, FlashAttention 3, RAG 2, LoRA 2, QLoRA 2, vLLM 2, …) |
| Distinct expected concepts | 21 |
| Questions sharing an expected concept | 30 of 38, across 15 groups (`retrieval` ×4, `flashattention` ×3, `self_attention` ×3, …) |
| Duplicated relation triples | 1 (`self_attention REQUIRES matrix_multiplication`, Q22 and Q29) |
| Frozen gold answers | **none** (no answer text) |
| Frozen passage qrels | 445 rows, all grade 1, over 37 queries — `label_generation_method: ALGORITHMIC_RULE_BASED_CANDIDATE`, `human_reviewed: false` |
| Unjudged | 13 queries: Q39–Q50 (abstention) + Q19 (`NO_RELEVANT_CORPUS_PASSAGES_FOUND`) |
| Human judgements | **0 of 50** (731-item worksheet, all `relevance_grade: null`, all reviewer ids null) |
| Inter-annotator agreement | not computed (`external_reviewer_agreement_score: null`, `independently_peer_reviewed: 0`) |

**Answerability from the released corpus: 0/38 supported questions.** Not one expected document has an
ingested V5 passage (`Vaswani2017`, `Devlin2018_BERT`, `Karpukhin2020_DPR`, `Hu2021_LoRA`, `Dettmers2023_QLoRA`,
`Lewis2020_RAG`, `Edge2024_GraphRAG`, `Dao2022_FlashAttention`, `Kwon2023_vLLM`, `Velickovic2017_GAT`,
`Ba2016_LayerNormalization`, `Robertson2009_BM25`, `Nogueira2019_Passage_Reranking`, `Strang`,
`Manning IR` — all are declared documents with zero passages). Zero expected concepts have a source-backed
concept in the graph. Against the older `okf_graph.json` v1 lineage, 27/38 expected documents and 31/50
expected concepts do appear — so the set is answerable only against a corpus that is **not** the released one.

### 6.1 The four arms

| Arm | Implemented | Where | Verdict |
|---|---|---|---|
| A ordinary abstention | partial | `okf/evidence_bounds/policy.py` ABSTAIN branch; `archipelago/inference/five_arm_retrieval.py` gates | reachable, no arm runner |
| B unrestricted graph recommendations | partial | `allow_candidate_offers → include_unvalidated` flag | opt-in flag only |
| C CourseMapper-style related-concept retry | **not implemented** | no implementation found | cannot be evaluated |
| D evidence-qualified post-abstention navigation | partial | `policy.py::_navigation_offers`; `okf/graph/v5_readonly_adapter.py` `NAVIGATION_ALLOWED_RELATIONS` | returns empty unless `graph_enabled AND human_gold_qualified`, both false |

No harness runs all four arms on the 50 questions. The only multi-arm harnesses are five *retrieval* arms
(bm25/dense/hybrid_rrf/graph_assisted/graph_disabled_ablation) run on the 36-case dev packet: 180 runs,
**0 leakage**, `approved_slots=0`, and graph-on vs graph-off **exact parity 36/36**. That parity is the
mechanical proof that Arm B and Arm D have no qualified edges to traverse, so they cannot differ from Arm A
on this corpus.

---

## 7. Overlap and leakage

| Pair | Overlap | Evidence |
|---|---|---|
| D10 36-case ↔ held-out 50 | no lexical duplicates; contract reports max Jaccard 0.200 / TF-IDF 0.414, 0 concept mentions | `docs/reports/d14/D14_BENCHMARK_ISOLATION_CONTRACT.md` |
| **Day-6 golden set ↔ held-out 50** | **real overlap with contradictory expectations** | `tests/evaluation/golden_queries.yaml` "Explain the Spanner TrueTime API in detail." ≈ Q39, "What are the internals of the Paxos protocol?" ≈ Q49. The golden file expects mode 8 (evidence-qualified exploration); the protected set requires **abstention** |
| S4 preliminary 6Q ↔ held-out 50 | `S4-SPANNER` ≈ Q39 at TF-IDF 1.000; `S4-RAG` ≈ Q05 at 0.699 | `docs/reports/D10_S4_AUTHOR_TEST_WORKSHEET.csv`, isolation audit (rows marked RESTRICTED) |
| Dev-15 ↔ held-out 50 | 0 exact; DEV10 ≈ Q34 (Jaccard 0.50), DEV03 ≈ Q06 (0.40) | `D5_3_SCIENTIFIC_EVALUATION_REPORT.md §3.2` |
| Held-out internal | Q08/Q25 share an identical gold concept set; Q22/Q29 share a verbatim triple | §6 |

The Day-6 golden set is the acute leakage risk: it is the suite the live gate runs (`21/36` matched on
2026-12-13), and it contains near-paraphrases of two protected abstention questions with the **opposite**
expected behaviour. Whatever the golden set trains or tunes, it is not disjoint from the protected set.

Additional exposure: `docs/reports/d14/D14_BENCHMARK_EXPOSURE_AUDIT.json` designates the D10 36Q CSV as the
approved exposed dev set and lists 6 `S4-*` rows as restricted. Nothing records the Day-6 set in that audit.

---

## 8. Response-mode coverage gaps

| Mode / condition the paper needs | Instrument that covers it | Gap |
|---|---|---|
| Definitional answer with citation | D10 A-type (12), held-out core (20) | no gold answer; 0 human-checked |
| Technical evidence with page-precise citation | D10 B-type (12) | 360/360 structural citation check exists, 0 claim-support checks |
| Prerequisite / graph navigation | D10 C-type (12), held-out relational (18) | 0 accepted edges → navigation unprovable |
| Comparison | Day-6 golden (3) only | not in either frozen instrument |
| Conflicting evidence | Day-6 golden (3) only | no instrument with conflicting gold |
| Partial evidence | none | **absence** — `is_supported` is boolean |
| Unanswerable / abstention | held-out Q39–Q50 (12), 6 adversarial OOC | 12 is the entire post-abstention sample |
| Ambiguity / clarification | Day-6 golden (3) | not in either frozen instrument |
| Multi-hop synthesis | Day-6 golden mode 5 (3) | no frozen instrument |

---

## 9. Statistical and methodological limits

* **Denominators.** Research-grade answerable items: 38. Abstention-eligible items: 12. The four-arm design
  only differentiates *after* abstention, so a fair paired comparison gets **n = 12**, not 50.
* **Precision.** At n = 38 a 50% proportion has a 95% Wilson half-width of ≈ ±15.9 pp; at n = 12, ≈ ±28 pp.
  A 5-point difference between arms is not estimable at either size.
* **Power for paired comparisons.** A two-sided exact sign/McNemar test at α = .05, power .80 needs roughly
  11–12 discordant pairs. With 12 abstention-eligible questions, every question must be discordant *and*
  unanimous to reach significance — i.e. the design is at the boundary of feasibility before any attrition.
* **Dependence.** 30 of 38 supported questions reuse another question's concept; 15 concept groups; one
  duplicated triple. Effective independent items are materially below 38, and treating them as independent
  inflates any interval.
* **Annotation load.** 731 pooled items × 2 independent reviewers + adjudication = ~1,500 judgements for 37
  queries. 0 have been performed. Extrapolating to 150 questions at the same pool depth is ~6,000 judgements.
* **Leakage.** The Day-6 golden set contradicts the protected set on two questions (§7); tuning against it
  contaminates the abstention measurement.
* **Evidence base mismatch.** The protected set targets documents that are absent from the released corpus.
  Until corpus and questions share an identity, no SIGIR claim about the released artifact can cite these
  numbers.

### 9.1 Fitness for purpose

| Purpose | 36 D10 | +24 diagnostic | 50 protected |
|---|---|---|---|
| Regression testing | **adequate** (deterministic, checksummed) | adequate | adequate |
| Diagnostic / debugging | **adequate** | adequate | adequate |
| Research evaluation | **not adequate** — no gold, no runnable claim support | not adequate | **not adequate** — n=12 post-abstention, 0 human gold, corpus mismatch |
| External generalisation | **not adequate** — single institution, 80 sources, 3 domains absent | not adequate | not adequate |

A larger question count does not fix this. 150–200 questions over the same 12-domain IT curriculum, judged by
the same two in-house annotators, would produce a narrower confidence interval around the *same* population
and the same construct-validity problem. Sample size bounds precision, not validity.

---

## 10. Recommended evaluation design

Four instruments, kept separate and reported separately:

1. **Regression suite (keep D10 36Q, do not report as science).** 36 cases, checksummed, deterministic
   assertions on route/grounding/citation-locator. Already adequate; freeze it and stop re-scoring it.
2. **Diagnostic suite (~24, not 24 "additional challenges" — a gap-filling set).** Target the three absent
   domains (Compilers, Automata, Information Security) plus the four zero-rights domains (ML, AI, DSA,
   `algorithms`) once their rights state is fixed. Purpose: prevent silent regressions in domains the paper
   names. No inferential claims.
3. **Research evaluation (the only instrument cited in the paper), rebuilt as a stratified paired design.**
   * Stratify by 4 evidence conditions — fully supported, partially supported, conflicting, unsupported —
     with ≥ 40 items per condition (160 total). The abstention arm needs ≥ 40 eligible items, not 12.
   * Hold domain constant within strata so the domain comparison is not confounded with rights status.
   * Gold: answer, page-precise citations, and claim-support label per item, double-annotated, adjudicated,
     with Krippendorff α reported. No algorithmic qrels in the headline numbers.
   * Same items across arms, paired analysis (McNemar / sign test), pre-registered primary outcome.
   * Power: ≥ 40 abstention-eligible items gives ~90% power to detect a 25-point paired difference.
4. **External generalisation (separate cohort, separate report).** Questions written by instructors outside
   the project, against a corpus neither annotated by the project. 40–60 items is enough; the value is
   independence, not size.

A 150–200 item cohort is therefore **not** the right first move. The defensible sequence is: close the
evidence base (rights + accepted edges), then build ~160 stratified research items and ~24 diagnostic items.
If only one number can be afforded, spend it on abstention-eligible items.

---

## 11. Evidence-backed recommendations

**Blockers, in priority order**

1. **Reconcile the two corpora.** The protected 50 and the D10 36 both assume documents that the released
   corpus does not contain. Either ingest the 42 named foundational PDFs into V5 (rights permitting) or
   re-target the question sets to the 80 ingested sources. Until then, no evaluation number describes the
   released artifact.
2. **Close the rights gate on the four sources that empty four domains** (§3.1), then separate the two
   decisions that are currently conflated: (a) CC-BY redistribution is permitted by licence and the
   `PROHIBITED_BY_CAMPAIGN_POLICY` hold is an internal choice; (b) `UNRESOLVED_SOURCE_SCOPE` (14 sources) and
   `MATERIAL_OR_EDITION_REVIEW` (5) need genuine rights resolution. Do not defer (a) behind (b).
3. **Decide the semantic promotion policy.** 0 accepted edges means the graph contribution is currently
   untestable. 78,828 candidate pairs and 1,728 quarantine slots are waiting; a documented, sampled human
   adjudication of, say, 300 pairs with a stated acceptance rule is sufficient to make Arms B/D evaluable.
4. **Normalise domain identity.** One identifier scheme, mapped from the 20 release labels to the 12 canonical
   domains, enforced by `license_gate`. Remove the silent `AI & Machine Learning` default in
   `pipeline.py:89`.
5. **Freeze a disjoint golden set.** Move the Spanner/Paxos paraphrases out of `golden_queries.yaml`, or
   designate the Day-6 suite as non-reportable.
6. **Add the missing expectation fields to D10** (expected mode, gold citation, hop count, evidence condition)
   without changing any query text or existing observed columns.

**Non-blocking**

* Publish per-release `SHA256SUMS` that resolve at the pinned revision (Appendix C).
* Store one authoritative concept file per release (22,987 vs 51,842 is unreconciled).
* Record the 24-item S4-D sample's role explicitly so it is not mistaken for a diagnostic challenge set.

---

## 12. Unresolved uncertainties and missing artifacts

| Item | Status |
|---|---|
| Authoritative concept count | **UNKNOWN** — Kùzu 22,987 vs JSONL 51,842 |
| Whether `D15 (50 protected)` == `queries_heldout_50.json` | **UNKNOWN** — workspace docs never name the file |
| Creation date / authorship / guidelines for the 50 questions | **UNKNOWN** — no metadata in file, no git provenance |
| Per-query qrels depth | **UNKNOWN** — only totals (445 labels, 37 queries) |
| Inter-annotator agreement | **UNKNOWN** — never computed, 0 human judgements |
| `D15_EXPERIMENTAL_DESIGN_DRAFT.md` | **MISSING** (cited in workspace readiness map, absent from repo) |
| 36Q retest XLSX (`D11_A_AUTHOR_DIAGNOSTIC_WORKSHEET.xlsx`) | **MISSING** on this machine (registered sha `30ddfbee…`) |
| `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.{md,json}` | **PRESENT** — mirrored into the audit workspace and present in HF at `sigir2027_verified_v5/audit/`; generated 2026-12-08 from `sigir/gate4-remediation` @ `6e2c6398`. Its corpus numbers agree with §3–§4; its source-level table is the evidence for §3.1 |
| CIKM 24-query pilot candidates | **MISSING** (`artifacts/validation/cikm_qa_pilot_candidates.jsonl`) |
| `training_data/okf_test_pairs_v4_4.jsonl` (ingestion F1 claim) | **MISSING** — claim unreproducible |
| Pearson reader session | **BLOCKED** in automation; SSO token issued, shell would not load |
| "24 additional diagnostic challenges" | **DOES NOT EXIST** as a dataset |
| 150–200 question cohort plan | **DOES NOT EXIST** in any repo artifact |
| Per-domain passage counts in the hosted (non-V5) corpus | **UNKNOWN** — hosted corpus is `corpus_v2_d10_3025` (3,025 passages / 43 docs), V3/V5 local candidate only |

---

## Appendix A — Reproducing this audit

```bash
cd /home/pratay-karali/Desktop/archipelago

# 1. Provenance
git rev-parse HEAD && git status --porcelain && git branch -vv

# 2. HF releases (private; pinned revisions, payload checksums, corpus stamp, embedding shape)
HF_TOKEN=... python3 scripts/ops/hf_release_verify.py --json /tmp/hf_verify.json
# expected: PASS=10 UNKNOWN=0 FAIL=0

# 3. Corpus funnel per domain (release payload)
#    inputs: cumulative_passages.jsonl, fix01h_passage_processing_manifest.json,
#            corpus_manifest.json, graph/cumulative_concepts.jsonl
#    join key: domain; rights key: rights_scope_disposition

# 4. 36-case distribution
python3 - <<'PY'
import csv, collections
rows = list(csv.DictReader(open('docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv')))
print(len(rows), collections.Counter(r['domain'] for r in rows),
      collections.Counter(r['question_type'] for r in rows),
      collections.Counter(r['after_grounding_status'] for r in rows))
PY

# 5. 50-question structure
python3 -c "
import json,collections
q=json.load(open('research/d5_sigir_evaluation/queries_heldout_50.json'))
print(len(q), collections.Counter(x['category'] for x in q),
      collections.Counter(x['is_supported'] for x in q))"

# 6. Regression check for the HF repair
PYTHONPATH=host_inference python3 -m pytest -q \
  tests/unit/test_source_links.py tests/unit/test_resource_resolver.py \
  tests/unit/test_link_resolver.py tests/unit/test_hf_storage.py
# 18 passed, 7 pre-existing Pearson/page-view failures unchanged
```

## Appendix B — Limitations of this audit

* No full-corpus benchmark was run (explicitly forbidden by the audit brief).
* No human judgement was performed; all human-qrels statements are about *absence* of data.
* Pearson was inspected only at the portal and catalogue level; no content was downloaded or excerpted.
* The Day-6 golden-set overlap was assessed by reading and by concept overlap, not by re-running the D14
  TF-IDF audit.
* Numbers from the release are read from the pinned payload; nothing was uploaded, promoted or regenerated.

## Appendix C — HF release repair performed during this audit

Code/data changes (all reversible, no corpus or evaluation content touched):

| Change | File |
|---|---|
| Bundled inventory regenerated from the verified release manifest (51 → 105 canonical documents, pinned revision recorded) | `data/catalogs/hf_dataset_manifest.json` |
| Offline PDF inventory regenerated (86 → 105 canonical document basenames) | `host_inference/fixtures/hf_files.json` |
| Canonical book aliases repointed from `textbooks/`/`papers/` to `sigir2027_verified_v5/documents/{books,papers}/`; default revision pinned to the release commit | `archipelago/resolver/huggingface.py` |
| Hardcoded catalogue links repointed to the pinned revision and current layout (13 URLs) | `archipelago/resolver/resource_registry.py`, `archipelago/inference/library_catalog/part03_prominent.py`, `archipelago/inference/okf_extractor.py` |
| Tests updated to assert the pinned revision and current layout (no assertion weakened) | `tests/unit/test_resource_resolver.py`, `tests/unit/test_link_resolver.py`, `tests/unit/test_source_links.py` |
| New reproducible verifier | `scripts/ops/hf_release_verify.py` |

Defects found and *not* silently fixed (require a release decision):

* `sigir2027_verified_v5/manifests/SHA256SUMS.json` in **`graphier`**: 109 of 110 paths point at pre-migration
  locations (`sigir2027_verified_v5/audit/...` and `.../ledgers/...` were moved to `manifests/`, `graph/`,
  `embeddings/`, `okf/`, `tables/`, `indexes/`). Only 1 entry resolves exactly. Content hashes still verify
  after basename reconciliation (13/13 sampled).
* Same file in **`Library_books`**: 5 of 10 paths stale (`index/` → `indexes/`, `ledgers/` → `manifests/`,
  plus a root `RELEASE_MANIFEST.json` that now lives under `manifests/`). 6/6 sampled payload files verify.
* Both README checksums in that file are superseded (Library README recorded at 4,767 B, actual 1,434 B).
* `arctic_v5_safe_passages.meta.json` referenced by the release README does not exist; only the `.npy` is
  present (verified structurally: `13504 × 768`, `<f4`).

## Appendix D — Decisions requiring researcher approval

1. Ingest the 42 foundational PDFs into V5, or retarget the 36/50 question sets? (Blocking.)
2. Which domains must the paper claim, and is the rights cost of ML/AI/DSA acceptable?
3. Semantic promotion: sample size, acceptance rule, and who signs off on the first qualified edges.
4. Adopt one domain identifier scheme; approve the 20 → 12 label mapping.
5. Remove or quarantine the Day-6 golden set's Spanner/Paxos paraphrases.
6. Authorise a stratified ~160-item research cohort with ≥ 40 abstention-eligible items (replacing the
   "150–200" proposal), or choose a different sampling frame.
7. Authorise re-publishing `SHA256SUMS.json` on both HF branches so the release self-verifies.
