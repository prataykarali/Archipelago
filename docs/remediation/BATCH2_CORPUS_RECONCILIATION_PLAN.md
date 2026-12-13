# Batch 2 Corpus, Attribution, Passage Identity & Rights Reconciliation Plan

- **Date:** 2026-12-13 (UTC+05:30)
- **Release Anchor:** `460654496f423d88` (`FIX01H_V1`)
- **Status:** `READ-ONLY RECONCILIATION PLAN — NO CORPUS, MANIFEST, OR RIGHTS FLAGS MODIFIED`
- **Primary Evidence Sources:**
  - [SOURCE_MASTER_REGISTRY.csv](file:///home/pratay-karali/Desktop/archipelago/SOURCE_MASTER_REGISTRY.csv) (`123` rows: `62` `INGESTED_AND_DECLARED` + `18` `INGESTED_UNMANIFESTED` + `43` `DECLARED_ONLY_ZERO_PASSAGES`)
  - [SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md)
  - [CORPUS_RECONCILIATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/CORPUS_RECONCILIATION_REPORT.md)
  - [docs/releases/v5/source_passage_reconciliation.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/source_passage_reconciliation.json)
  - [docs/reports/d14/D14_SOURCE_INVENTORY.csv](file:///home/pratay-karali/Desktop/archipelago/docs/reports/d14/D14_SOURCE_INVENTORY.csv)
  - Read-only V5 audit extract `/tmp/batch2_ro_audit.json`

---

## 1. Set Reconciliation Across Corpus Tiers

| Set / Partition | Sources | Passages | Attribution Status | Rights / Serving Status | Required Action Upon Approval |
|---|---:|---:|---|---|---|
| **Declared in `corpus_manifest.json`** | **105** (`33` books, `72` papers) | 18,360 | `43` in `OPEN_CORPUS_TITLES`; `62` untitled in catalog | `62` ingested (`8,925` staged, `9,435` quar.) + `43` zero-passage PDFs | Reconcile to match Decision A (Path A vs Path B) |
| **Ingested in `cumulative_passages.jsonl`** | **80** | **23,352** | `5` complete; `15` title+URL; `65` missing title+URL; `75` missing author | `13,504` dev-staged (`61` src), `9,848` quar. (`20` src w/ hold, `19` full), `0` evidence-qual., `0` serving-elig. | Mandatory `document_id` + attribution backfill before any serving |
| **Intersection (`INGESTED_AND_DECLARED`)** | **62** | 18,360 | Includes all `5` complete `day01_base` + `10` LIPIcs w/ title+URL + `47` w/o title/URL/author | `8,925` staged + `9,435` quarantined | Normalize manifests & provenance fields |
| **Ingested-Only (`INGESTED_UNMANIFESTED`)** | **18** | 4,992 | **`18/18` missing `title`, `author`, `source_url`, and `document_id`** | `4,579` staged (`16` src) + `413` quar. (`ANGELOPOULOU-CORG-2022` 309, `LIPICS-ECRTS-2025-15` 104) | **Decision A:** Declare PDFs in manifest w/ verified hashes OR exclude cleanly |
| **Declared-Only (`DECLARED_ONLY_ZERO_PASSAGES`)** | **43** (`17` OSTEP, `1` Deisenroth, `25` papers) | **0** | `43/43` have `OPEN_CORPUS_TITLES` label; `43/43` missing `author` & `source_url` in V5 registry | `2` OSTEP (`00_Dialogue`, `06_Address_Spaces`) record `sha256=MISSING` in registry (SHA exists in `D14_SOURCE_INVENTORY.csv`); `2` papers (`LeCun1998`, `Rumelhart1986`) = `ACQUISITION_FAILED` in D14 | **Decision A:** Ingest OA-cleared subset (Path A) OR freeze to `80` (Path B) |
| **Pearson eBook Library (`catalogue-only`)** | **40** (`8` subject groups) | **0** | Vendor ISBN/title metadata | Commercial institutional subscription (`SINGLEUSER` SSO; `/catalogue` `AccessDenied`) | **Decision D:** Remain strictly Option C metadata/reader-link only |

---

## 2. Passage Identity Plan (`17,900` Missing `document_id`)

Per `docs/releases/v5/source_passage_reconciliation.json`:
- **Populated `document_id` (`5,452` passages, `5` `day01_base` sources):** `MIT-MCS-2018` (`2,165`), `ERICKSON-ALGORITHMS` (`1,116`), `KELLER-TROTTER-COMB-2017` (`861`), `LEVIN-DMOI3-2021` (`772`), `ODS-PSEUDOCODE` (`538`). Also carry `section`, `passage_sha256`, and `quality_review=PENDING`.
- **Missing `document_id` (`17,900` passages, `75` sources):**
  - `day01_papers` origin (`531` passages across `10` LIPIcs sources, inferred from exact total).
  - `UNKNOWN` origin (`17,369` passages across remaining `65` sources).
  - Join coverage on all `17,900`: **`17,900/17,900` have `document_sha256`**, **`17,900/17,900` have `page`**, **`17,900/17,900` have `text_sha256`**, **`17,900/17,900` match `fix01h_passage_processing_manifest` via `pilot_passage_key`** (`9,709` staged + `8,191` quarantined). **`0/17,900` have `section` or `passage_sha256`.**

### Verified Identity Rule (Zero Guessing)
1. **Verified match condition:** Assign deterministic `document_id` ONLY when `passage.source_id` AND `passage.document_sha256` match an immutable file object in `Prataykarali/Library_books` (via `corpus_manifest.json` or verified PDF SHA-256 index). Record `extraction_version` from `_v5_origin` (explicitly preserving `UNKNOWN` where origin metadata is absent — never fabricate timestamps or section names).
2. **Fail-closed quarantine:** Any passage whose `document_sha256` cannot be tied to an audited PDF in `Library_books` remains permanently **QUARANTINED** (`untraceable_provenance`).

---

## 3. Bibliographic Attribution Recovery Plan (`65/80` Missing Title/URL, `75/80` Missing Author, `62` Untitled Manifest Docs)

Verified attribution gap across the `80` ingested sources (`SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md`):
- **`5 / 80` COMPLETE:** `ERICKSON-ALGORITHMS`, `KELLER-TROTTER-COMB-2017`, `LEVIN-DMOI3-2021`, `MIT-MCS-2018`, `ODS-PSEUDOCODE`.
- **`10 / 80` Partial (`title` + `source_url` present, `author = MISSING`):** `LIPICS-CP-2022-26`, `LIPICS-ESA-2018-43`, `LIPICS-ESA-2024-84`, `LIPICS-ESA-2025-81`, `LIPICS-ISAAC-2022-4`, `LIPICS-SEA-2020-25`, `LIPICS-SEA-2021-3`, `LIPICS-SEA-2025-23`, `LIPICS-SEA-2026-18`, `LIPICS-STACS-2023-36`.
- **`65 / 80` Missing all three (`title`, `author`, `source_url`):** Remaining `65` ingested sources (`65` missing `title`, `65` missing `source_url`, `75` missing `author` total). Note: `18` unmanifested sources all fall in this `65`-source deficit, whereas **`62` of the `105` declared files in `hf_dataset_manifest.json`** (`105 - 43 = 62`) lack entries in `host_inference/engine/corpus_titles.py::OPEN_CORPUS_TITLES`.

**Strict Recovery Protocol (Distinguish Verified vs Unverified — Never Guess):**

| Cohort | Sources | Primary Authoritative Verification Source (No Guessing) |
|---|---:|---|
| `LIPICS-*` papers (declared + unmanifested) | 40 | Dagstuhl Drops API (`https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.*`) + PDF title page + XMP/DOI verification against pinned PDF SHA-256 |
| `ACL-*` papers | 8 | ACL Anthology / arXiv canonical record matched against PDF title page text & SHA-256 |
| `SPRINGER-*` OA books/papers | 10 | SpringerLink / DOI metadata + PDF copyright/colophon page (simultaneously verifying licence & edition scope) |
| OA Textbooks (`ASPNES-*`, `HIRVONEN-*`, `HAILPERIN-*`, `PETERSON-DAVIE-*`, `ANGELOPOULOU-*`, `HEFFERON-*`, `HILDEBRAND-*`, `OPENINTRO-*`, `WATT-ENG-*`, `AMAKOBE-*`) | 10 | Official author/publisher book landing page + PDF title/colophon/licence page matched to exact PDF SHA-256 & edition (`UNVERIFIED` year if ambiguous) |
| `day01_base` (verify year/edition completeness) | 5 | Already `COMPLETE` on title/author/URL; confirm `publication_year` from PDF colophon |

---

## 4. Exact 5-Layer Rights & Policy Matrix (`80` Ingested Sources)

Verified distribution across `audit_sources` in `/tmp/batch2_ro_audit.json`:

| Layer / Category | Source Count | Passage Count | Verified Interpretation & Constraint |
|---|---:|---:|---|
| **1. Campaign-Policy Hold (`PROHIBITED_BY_CAMPAIGN_POLICY`)** | **80 / 80** | **23,352 / 23,352** | `production_authorized=false`, `redistribution_authorized=false`, `production_answer_exposure=HOLD` across all 80 sources regardless of CC licence. |
| **2. Development-Staged Conditional Cohort** (`61` sources w/ ≥1 staged passage; `60` 100%-staged + `LEVIN-DMOI3-2021` `769/772`) | **61** | **13,504** | Composed of **`53` `PUBLISHER_TEXT_CONDITIONAL`**, **`7` `GENERAL_TEXT_CONDITIONAL`**, and **`1` `HAILPERIN_DERIVATIVE_CONDITIONAL`**. Requires `EXPLICIT_PAGE_GRANT_NOT_RECOVERED` resolution + attribution before any serving uplift. |
| **3a. Unresolved Rights — `UNRESOLVED_SOURCE_SCOPE`** | **14** | **5,035** (`5,035` quar. / `0` staged) | `HILDEBRAND-OPTIMIZATION-BOOK1` (1,200; conflicting CC-BY-3.0/4.0/SA-4.0), `WATT-ENG-DBDESIGN-2014` (184; 5 conflicting licences incl. **`CC-BY-NC-SA-3.0`**), `LIPICS-ECRTS-2025-15` (104; material restriction signal), `LIPICS-SEA-2020-25` (41; CC-BY-3.0), + **10 Springer titles** (`SPRINGER-METALEARNING` 1,073, `SPRINGER-AUTOML-2019` 660, `SPRINGER-NTCIR-EVALUATION-2020` 627, `SPRINGER-AUTOML-SURVEY-2024` 352, `SPRINGER-OBJECT-DETECTION-SURVEY` 255, `SPRINGER-INVERSE-RL-SURVEY` 157, `SPRINGER-CNN-CV-REVIEW` 141, `SPRINGER-DISTRIBUTED-DRL-SURVEY` 108, `SPRINGER-DEEP-LEARNING-SURVEY` 95, `SPRINGER-SEMANTIC-SEGMENTATION-REVIEW` 38). |
| **3b. Unresolved Rights — `MATERIAL_OR_EDITION_REVIEW`** | **5** | **4,810** (`4,810` quar. / `0` staged) | `ANGELOPOULOU-CORG-2022` (309; unmanifested, CC-BY-4.0), `ERICKSON-ALGORITHMS` (1,116; CC-BY-4.0, 77 locator gaps), `HEFFERON-LINALG-4E` (1,444; CC-BY-SA-2.5), `ODS-PSEUDOCODE` (538; CC-BY-2.5-CA), `OPENINTRO-STATISTICS-4E` (1,403; CC-BY-SA-3.0). |
| *(Overlap note)* | *(`1` partial)* | **3** | `LEVIN-DMOI3-2021` has `769` staged + `3` `EXACT_LOCATOR_EVIDENCE_NOT_RECOVERED` quarantined (`9,845 + 3 = 9,848` total quarantined). |
| **4. Attribution Deficiency** | **75 / 80** | **17,900** (partial) / **17,369** (all 3 missing) | Legal condition of all 6 CC-BY / CC-BY-SA licences (`11,830` CC-BY-4.0, `5,097` CC-BY-SA-3.0, `3,971` CC-BY-SA-4.0, `1,444` CC-BY-SA-2.5, `538` CC-BY-2.5-CA, `472` CC-BY-3.0). CC licence ≠ release-ready attribution. |
| **5. Evidence Quality & Serving Eligibility** | **0 / 80** | **0 / 23,352** | `evidence_qualified_passages = 0` (`UNMEASURED`); `serving_eligible_passages = 0` (`MEASURED`). |

*Note: **Pearson Education** remains **Option C** (`40` metadata cards, `0` passages, zero full-text ingestion, no lifting of commercial textbook blocks).*
