# PHASE 4 IDENTITY RECONCILIATION REPORT (Part 1)

**Authoritative Input (Untouched):** `PASSAGES__11f7p0Lg__cumulative_passages.jsonl` (`23,352` passages, `80` sources, SHA-256 prefix `902626255e964721`, release `460654496f423d88`).  
**Companion Data:** [PHASE4_IDENTITY_RECONCILIATION.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_IDENTITY_RECONCILIATION.csv), [PHASE4_IDENTITY_VERIFICATION.json](file:///home/pratay-karali/Desktop/archipelago/PHASE4_IDENTITY_VERIFICATION.json), [phase4_build_data_packages.py](file:///home/pratay-karali/Desktop/archipelago/scripts/phase4_build_data_packages.py).

## 1. Deterministic Reconciliation Breakdown

Only **exact `document_sha256` matches** against pinned `Prataykarali/Library_books@0bd19a9b` (`sigir2027_verified_v5/documents/`) receive a `PROPOSED_EXACT_SHA_BACKFILL` candidate (`v5doc::<rel_path>::<sha256[:16]>`). Zero identities were inferred from title, filename, domain, author, or text similarity. To keep CSV artifacts git-manageable without duplicating raw passage text, each row preserves `passage_id`, `source_id`, `document_sha256`, `page`, `raw_domain`, `text_sha256`, `text_char_len`, `original_document_id`, `release_reference`, and full provenance metadata.

| Resolution Status | Passages | Sources | Method | Reversible Applied? |
|---|---:|---:|---|---|
| `ALREADY_HAS_DOCUMENT_ID` | 5,452 | 5 | Preserved existing `document_id` (`day01_base`) | N/A |
| `PROPOSED_EXACT_SHA_BACKFILL` | 10,044 | 53 | Exact match to pinned `Library_books@0bd19a9b` PDF SHA-256 | Candidate only (**NOT applied**, pending Decision C) |
| `UNRESOLVED_EDITION_DRIFT` | 2,864 | 4 | Failed closed (`passage.document_sha256 != pinned Library_books SHA`) | Retained unresolved |
| `UNRESOLVED_UNMANIFESTED_SOURCE` | 4,992 | 18 | Failed closed (`source_id` absent from 105 declared V5 PDFs) | Retained unresolved |
| **Total** | **23,352** | **80** | Deterministic composite key `(source_id, document_sha256)` | **Authoritative SHA unchanged (`90262625…`)** |

**Critical Risk Exposure (`53.8%` of dev-staged corpus):** Out of `13,504` passages in `safe_passage_row_index.jsonl`, **`7,259` (`53.8%`)** come from the `22` unresolved sources (`2,680` edition-drifted + `4,579` unmanifested). Naive joins on `source_id` instead of `(source_id, document_sha256)` will silently shift page numbers and attach incompatible license claims.

## 2. Edition-Drift Forensic Summary (4 Declared Books)

Evidence from Drive `bt01b2a_source_rights_dossiers_5b25a2c4b7916f99.json` (`local_pdf_checks`):
1. **`AMAKOBE-SE-LIFECYCLE-2026` (`1,160` pp):** Ingested from Day-03 `original.pdf` (`4,066,236` B, SHA `4b1311b9069598aa…`); pinned `Library_books` LFS holds a different byte stream (`3,627,722` B, SHA `a4b5729eecb24743…`).
2. **`ASPNES-DISTRIBUTED-SYSTEMS-2020` (`1,138` pp):** Ingested from Day-03 `original.pdf` (`2,214,953` B, SHA `cf28fba98b1a1a5e…`); pinned `Library_books` holds `2,028,949` B (`dcff0c1b18677ea3…`). Supplies `39 / 231` Track A pilot witness passages.
3. **`HIRVONEN-SUOMELA-DA2020-2025` (`382` pp):** Ingested from Day-03 `original.pdf` (`1,439,308` B, SHA `8ce6b0498c5586d5…`); pinned `Library_books` holds `1,173,583` B (`69a5174523b23e04…`).
4. **`WATT-ENG-DBDESIGN-2014` (`184` pp, QUARANTINED):** Ingested from Day-03 `original.pdf` (`1,071,293` B, SHA `d6311d2fcc2344c7…`); pinned `Library_books` holds `424,502` B (`154b3557e6568747…`). Simultaneously subject to conflicting license evidence (`CC-BY-4.0` vs `CC-BY-NC-SA-3.0`); remains rights-quarantined.

**Stop Gate 1:** Identity backfills remain candidate proposals in `PHASE4_IDENTITY_RECONCILIATION.csv` until Owner Decision C approves applying them into a new versioned artifact.
