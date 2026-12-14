# PHASE 3 RE-INGESTION DECISION REPORT

**Companion matrix:** [PHASE3_REINGESTION_DECISION.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_REINGESTION_DECISION.csv) (`123` rows).  
**Authorization:** Read-only decision analysis only. Zero re-ingestion is authorized or started in Phase 3.

## 1. Summary Verdict Across All 123 Sources

| Cohort | Sources | Existing Extraction | Pinned PDF Availability & Hash | Recommendation |
|---|---:|---|---|---|
| `INGESTED_AND_DECLARED` (exact PDF SHA match) | 58 | YES (15,496 pp) | YES & hash verified | `NO_REINGESTION_REQUIRED` — backfill identity/attribution only (Decision C) |
| `INGESTED_AND_DECLARED` (PDF SHA drift vs `Library_books`) | 4 | YES (2,864 pp: AMAKOBE, ASPNES, HIRVONEN, WATT) | YES in `Library_books`, **but** passage `document_sha256` differs | `NO_REINGESTION_REQUIRED` yet; audit edition drift before Decision A/C |
| `INGESTED_UNMANIFESTED` | 18 | YES (4,992 pp) | Not in declared 105 V5 PDF manifest | `NO_REINGESTION_REQUIRED` for text; manifest & source PDF reconciliation needed (Decision C) |
| `DECLARED_ONLY_ZERO_PASSAGES` (`sha256` in registry) | 41 | NO (`0` pp) | 41/41 LFS pointers in `Library_books`, **licence UNKNOWN** | `HOLD_DO_NOT_INGEST` — blocked on Owner Decision A & rights review |
| `DECLARED_ONLY_ZERO_PASSAGES` (`sha256=MISSING` in registry) | 2 | NO (`0` pp) | **`00_Dialogue.pdf` (`eb985b86…`) & `06_Address_Spaces.pdf` (`c57de842…`) ARE physically present** as non-LFS files in pinned `Library_books`, **licence UNKNOWN** | `HOLD_DO_NOT_INGEST` — fix missing registry SHA metadata after Decision A/C; still blocked on rights |

**Conclusion:** **0 of the 80 ingested sources require re-ingestion** to recover their text (`23,352` passages survive intact and verified). All `43` declared-only sources remain gated outside the ingestion queue pending Owner Decisions A & D.
