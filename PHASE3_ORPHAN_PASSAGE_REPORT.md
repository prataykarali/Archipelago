# PHASE 3 ORPHAN PASSAGE REPORT (missing `document_id`)

**Authoritative source:** `scratch/dl/PASSAGES__11f7p0Lg__cumulative_passages.jsonl` (46,363,670 bytes; SHA-256 `902626255e964721…` — `HASH_MATCHED_TO_PINNED_RELEASE` to `Library_books/archive/ingestion/…` and pinned `460654496f423d88`).  
**Measurement method & timestamp:** Deterministic scan by [reproduce_phase3_verification.py](file:///home/pratay-karali/Desktop/archipelago/scripts/reproduce_phase3_verification.py), 2026-12-14T05:54Z.

## 1. Exact Measured Breakdown

| Population | Passages | Sources | `document_id` present | `document_sha256` present | `source_id` present | `page` present | Pinned PDF SHA match |
|---|---:|---:|---:|---:|---:|---:|---:|
| Total `cumulative_passages.jsonl` | 23,352 | 80 | 5,452 (5 sources) | 23,352 | 23,352 | 23,352 | 15,496 (58 sources) |
| **Missing `document_id` (total)** | **17,900** | **75** | **0** | **17,900 (100%)** | **17,900 (100%)** | **17,900 (100%)** | **10,044 (53 sources)** |
| — Cohort A: `_v5_origin = day01_papers` | 531 | 10 | 0 | 531 | 531 | 531 | 531 (10/10 LIPIcs) |
| — Cohort B: `_v5_origin = None` | 17,369 | 65 | 0 | 17,369 | 17,369 | 17,369 | 9,513 (43 sources) |
| Present `document_id` (`day01_base`) | 5,452 | 5 | 5,452 | 5,452 | 5,452 | 5,452 | 5,452 (5/5 books) |

## 2. Why `7,856` Missing-`document_id` Passages Do Not Match Pinned `Library_books` PDF LFS SHAs

Zero rows lack `document_sha256`, `source_id`, or `page`. The `7,856` passages (`17,900 - 10,044`) across `22` ingested sources fail direct PDF SHA-256 matching in pinned `Library_books` for two distinct reasons:
1. **`18` `INGESTED_UNMANIFESTED` sources (`4,992` passages):** Their source PDFs are not part of the `105` declared V5 manifest PDFs (e.g., `HAILPERIN-OSM-REV131` 1,529 pp, `ANGELOPOULOU-CORG-2022` 309 pp, `LIPICS-ECRTS-*`, `LIPICS-OPODIS-*`, `LIPICS-DISC-2025-38`).
2. **`4` `INGESTED_AND_DECLARED` books (`2,864` passages):** Present in both `SOURCE_MASTER_REGISTRY.csv` and pinned `Library_books/sigir2027_verified_v5/documents/books/`, **but their ingested `document_sha256` differs from the pinned PDF LFS OID**:
   - `AMAKOBE-SE-LIFECYCLE-2026` (`1,160` pp): registry/HF SHA `a4b5729eecb24743…` vs passage `document_sha256` `4b1311b9069598aa…`
   - `ASPNES-DISTRIBUTED-SYSTEMS-2020` (`1,138` pp): registry/HF SHA `dcff0c1b18677ea3…` vs passage `document_sha256` `cf28fba98b1a1a5e…`
   - `HIRVONEN-SUOMELA-DA2020-2025` (`382` pp): registry/HF SHA `69a5174523b23e04…` vs passage `document_sha256` `8ce6b0498c5586d5…`
   - `WATT-ENG-DBDESIGN-2014` (`184` pp): registry/HF SHA `154b3557e6568747…` vs passage `document_sha256` `d6311d2fcc2344c7…`

## 3. Domain Distribution of the `17,900` Orphan Passages

No silent domain assignment was performed: `DSA_Discrete_Mathematics` 531, `Operating Systems` 1,811, `Computer Architecture` 754, `Computer Networks` 2,427, `Database Systems` 538, `Software Engineering` 1,379, `Distributed Systems` 1,607, `Linear Algebra` 1,676, `Probability` 226, `Statistics` 1,595, `Optimization` 1,383, `Artificial Intelligence` 265, `Machine Learning` 2,085, `Deep Learning` 148, `Natural Language Processing` 128, `Computer Vision` 558, `Information Retrieval` 789 (sum = `17,900`). (`unresolved_locator_exclusions_d8afeef93ae1e97e.json` records `42` exclusion items; `missing_page_passages = 0`.)

## 4. Recovery Policy (Read-Only Finding)

- No orphan passage was attached or mutated.
- For the `53` sources (`10,044` passages) with exact pinned PDF `document_sha256` match + `source_id` + `page`, deterministic `document_id` backfill is cryptographically grounded once Owner Decision C is approved.
- For the `4` edition-drifted books (`2,864` passages) and `18` unmanifested sources (`4,992` passages), identity recovery requires either recovering their exact ingested PDFs (`document_sha256`) or gating/quarantining until source files are verified.
