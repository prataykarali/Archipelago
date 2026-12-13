# Corpus Reconciliation Report

**Date:** 2026-12-13  
**Release Stamp:** `460654496f423d88` (`FIX01H_V1`)  
**Evidence Sources:** `docs/releases/v5/source_passage_reconciliation.json`, `SOURCE_MASTER_REGISTRY.csv`, `REMEDIATION_BASELINE.md`, and `SOURCE_RIGHTS_AND_RELEASE_MATRIX.md`.

---

## 1. Document-Level Set Reconciliation (`105` Declared vs `80` Ingested)

| Set / Partition | Source Count | Passage Count | Disposition Summary |
|---|---:|---:|---|
| Declared in `corpus_manifest.json` | 105 | 18,360 | `62` ingested + `43` zero-passage PDFs |
| Ingested in `cumulative_passages.jsonl` | 80 | 23,352 | `13,504` staged + `9,848` quarantined |
| Intersection (`INGESTED_AND_DECLARED`) | 62 | 18,360 | `8,925` staged + `9,435` quarantined |
| Ingested-but-unmanifested (`INGESTED_UNMANIFESTED`) | 18 | 4,992 | `4,579` staged + `413` quarantined |
| Declared-only PDFs (`DECLARED_ONLY_ZERO_PASSAGES`) | 43 | 0 | Present in manifest only (`0` passages) |
| Pearson eBook Library (`catalogue-only`) | 40 | 0 | Institutional reader metadata only; excluded from corpus |

Set arithmetic:
- `62 + 18 = 80` ingested sources (`18,360 + 4,992 = 23,352` passages).
- `62 + 43 = 105` declared documents in `corpus_manifest.json`.
- No ingested source or passage is serving-eligible (`production_authorized=false` on `23,352/23,352` passages).

---

## 2. All 18 Ingested-but-Unmanifested Sources (`ABSENT_FROM_CORPUS_MANIFEST`)

These `18` sources exist in `cumulative_passages.jsonl` (`4,992` passages total) with `file_path=ABSENT_FROM_CORPUS_MANIFEST` and `source_type=UNKNOWN`, and have no declaration in `corpus_manifest.json`:

| # | `source_id` | Domain | Passages | Licence | Quarantine / Staging Status |
|---:|---|---|---:|---|---|
| 1 | `ANGELOPOULOU-CORG-2022` | Computer Architecture | 309 | CC-BY-4.0 | `FULLY_QUARANTINED`: `FIX01F_SOURCE_RIGHTS_HOLD:309` |
| 2 | `HAILPERIN-OSM-REV131` | Operating Systems | 1,529 | CC-BY-SA-3.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 3 | `LIPICS-DISC-2025-38` | Computer Networks | 79 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 4 | `LIPICS-ECRTS-2024-16` | Computer Networks | 97 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 5 | `LIPICS-ECRTS-2025-10` | Computer Networks | 114 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 6 | `LIPICS-ECRTS-2025-11` | Computer Architecture | 103 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 7 | `LIPICS-ECRTS-2025-12` | Operating Systems | 73 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 8 | `LIPICS-ECRTS-2025-15` | Operating Systems | 104 | CC-BY-4.0 | `FULLY_QUARANTINED`: `FIX01F_SOURCE_RIGHTS_HOLD:104`; `PASSAGE_MATERIAL_RESTRICTION_SIGNAL:1` |
| 9 | `LIPICS-ECRTS-2025-2` | Computer Architecture | 81 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 10 | `LIPICS-ECRTS-2025-3` | Operating Systems | 105 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 11 | `LIPICS-ECRTS-2025-8` | Computer Architecture | 88 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 12 | `LIPICS-ECRTS-2026-14` | Computer Architecture | 76 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 13 | `LIPICS-ECRTS-2026-18` | Computer Architecture | 97 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 14 | `LIPICS-OPODIS-2024-38` | Computer Networks | 90 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 15 | `LIPICS-OPODIS-2025-20` | Computer Networks | 92 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 16 | `LIPICS-OPODIS-2025-28` | Computer Networks | 72 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 17 | `LIPICS-OPODIS-2025-31` | Computer Networks | 69 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |
| 18 | `PETERSON-DAVIE-NETWORKS-V61` | Computer Networks | 1,814 | CC-BY-4.0 | `DEV_STAGED_ONLY`: `CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active) |

All `18/18` unmanifested sources carry `MISSING(title,author,source_url)` and `document_id=MISSING`.

---

## 3. Declared-Only PDFs (`43` Entries, `0` Passages)

`43` entries in `corpus_manifest.json` (`domain=UNASSIGNED`, `license=UNKNOWN`, `author=MISSING`, `source_url=MISSING`, `ingestion_status=DECLARED_ONLY_ZERO_PASSAGES`) have `0` passages in `cumulative_passages.jsonl`:
- **OSTEP (`books`, `17` chapters):** `00_Dialogue` through `16_Log_Structured_FS` (`sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/*.pdf`). `00_Dialogue` and `06_Address_Spaces` record `sha256=MISSING`; the other `15` carry SHA-256 digests.
- **Declared Book (`books`, `1` entry):** `Deisenroth_Math_For_ML`.
- **Foundational AI / IR Papers (`papers`, `25` entries):** `Bahdanau2014_Attention`, `Bai2022_ConstitutionalAI`, `Brown2020_GPT3`, `Dettmers2023_QLoRA`, `Devlin2018_BERT`, `Edge2024_GraphRAG`, `Goodfellow2014_GAN`, `Ho2020_DDPM`, `Hochreiter1997_LSTM`, `Hu2021_LoRA`, `Karpukhin2020_DPR`, `Kingma2013_VAE`, `Kipf2016_GCN`, `Krizhevsky2012_AlexNet`, `Kwon2023_vLLM`, `LeCun1998_ConvNets`, `Lewis2020_RAG`, `Ouyang2022_InstructGPT`, `Rafailov2023_DPO`, `Rumelhart1986_Backpropagation`, `Vaswani2017_Attention_Is_All_You_Need`, `Velickovic2017_GAT`, `Wei2022_ChainOfThought`, `Willard2023_Outlines`, `Yao2022_ReAct`.

---

## 4. Root-Cause Audit: `17,900` Passages Missing `document_id`

Across the `23,352` passages in `cumulative_passages.jsonl`, `document_id` is populated on only `5,452` passages and missing on `17,900` passages (`76.65%`).

### 4.1 Contrast Between `present_document_id` (`5,452`) and `missing_document_id` (`17,900`)
- **`present_document_id = 5,452` (`5` sources, `100%` of `day01_base`):**  
  All `5,452` passages originate from `_v5_origin = {'directory': '/content/drive/MyDrive/archipelago/aake_v1/ingestion/v5_day01a_20261201T050651_386469Z', 'segment': 'day01_base'}` across exactly `5` sources:
  - `MIT-MCS-2018`: `2,165` (`2,165` staged, `0` quarantined)
  - `ERICKSON-ALGORITHMS`: `1,116` (`0` staged, `1,116` quarantined)
  - `KELLER-TROTTER-COMB-2017`: `861` (`861` staged, `0` quarantined)
  - `LEVIN-DMOI3-2021`: `772` (`769` staged, `3` quarantined)
  - `ODS-PSEUDOCODE`: `538` (`0` staged, `538` quarantined)  
  These `5` sources are also the only `5` ingested sources with complete bibliographic attribution (`title`, `author`, `source_url`) and `quality_review=PENDING` (`17,900` have `quality_review=null`).

- **`missing_document_id = 17,900` (`75` sources):**  
  Breakdown by `_v5_origin`:
  - `{'directory': '/content/drive/MyDrive/archipelago/aake_v1/ingestion/v5_day01papers_ingestion_20261201T064849_561692Z', 'segment': 'day01_papers'}`: `531` passages (matches the exact passage sum of the `10` `LIPICS-*` papers carrying `title` and `source_url` without `author`, inferred from source passage totals).
  - `UNKNOWN`: `17,369` passages (all remaining `65` sources lacking `title`, `author`, and `source_url`).

### 4.2 Exact Field-Level Provenance on the `17,900` Passages Missing `document_id`
Per `docs/releases/v5/source_passage_reconciliation.json`:

| Field / Join Key | Present on Missing-`document_id` Subset | Absent on Missing-`document_id` Subset | Notes |
|---|---:|---:|---|
| `document_id` | `0 / 17,900` | `17,900 / 17,900` | Omitted by `day01_papers` and `UNKNOWN` ingestion paths |
| `document_sha256` | `17,900 / 17,900` | `0 / 17,900` | Content-addressed PDF hash present on every passage |
| `page` | `17,900 / 17,900` | `0 / 17,900` | Page locator present on every passage |
| `text_sha256` | `17,900 / 17,900` | `0 / 17,900` | Passage text hash present on every passage |
| `fix01h` rights row (`pilot_passage_key`) | `17,900 / 17,900` | `0 / 17,900` | `9,709` staged (`CONDITIONAL_TEXT_SCOPE_REVIEW`), `8,191` quarantined (`HOLD`) |
| `section` | `0 / 17,900` | `17,900 / 17,900` | Section structural metadata absent |
| `passage_sha256` | `0 / 17,900` | `17,900 / 17,900` | Legacy passage hash absent (`text_sha256` used instead) |

### 4.3 Root Cause and Serving Eligibility Rule
The `day01_base` pipeline (`v5_day01a_20261201T050651_386469Z`, `5` books, `5,452` passages) wrote `document_id`, `section`, `passage_sha256`, and bibliographic attribution fields (`title`, `author`, `source_url`). Subsequent ingestion runs (`day01_papers`, `531` passages; `UNKNOWN` origin, `17,369` passages) omitted `document_id`, `section`, `passage_sha256`, and full bibliographic attribution, recording `document_sha256`, `page`, `text_sha256`, and `pilot_passage_key` instead. Additionally, `18` sources (`4,992` passages) were ingested without entries in `corpus_manifest.json`, while `43` manifest entries were never ingested (`0` passages).

**Explicit Eligibility Constraint:** Passages lacking a verified `document_id` and complete attribution metadata remain **quarantined (`HOLD`) or development-staged-only (`DEV_STAGED_ONLY`) and are never serving-eligible**. No passage in the V5 corpus (`0 / 23,352`) is authorized for production serving.
