# PHASE 4 BIBLIOGRAPHIC ATTRIBUTION & RIGHTS DECISION REPORT (Part 2)

**Companion Data:** [PHASE4_ATTRIBUTION_RECOVERY.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_ATTRIBUTION_RECOVERY.csv) (`191` recovered fields), [PHASE4_RIGHTS_REVIEW.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_RIGHTS_REVIEW.csv) (`123` sources).

## 1. Evidence-Backed Attribution Recovery (`80` Ingested Sources)

Baseline gaps in `SOURCE_MASTER_REGISTRY.csv`: `65/80` missing `title` and `source_url`, `75/80` missing `author_or_org`, only `5/80` complete. Using **only** verified ingestion manifests (`fix01d_source_manifest_437ae6318b1776ac.json`, `day04_qualified_sources.json`, `day04_source_rights_audit.json`, `day05_qualified_sources.json`), **`191` verifiable field proposals** were extracted (`PENDING_OWNER_REVIEW`):
- Titles from `fix01d` / `day04`: recovers `65/65` missing titles (`80/80` covered in `fix01d.titles`, pending owner sign-off).
- Authors from `fix01d.authors` / `day04`: recovers **`58+`** missing author lists (`63/80` covered in `fix01d`; `17` remain `NULL` — not inferred from filenames).
- DOIs / Official Landing URLs from `fix01d.dois` (`65/80`) + `day04`/`day05`: recovers persistent `doi.org` / Dagstuhl / textbook landing URLs; sources lacking verified URLs remain `null`.
- Editions from `day04` (`HEFFERON-LINALG-4E`, etc.): recovered only where explicitly documented.

## 2. Rights & Governance Separation (`123` Sources)

All `10` governance dimensions (licence evidence, edition identity, acquisition provenance, local storage, research processing, redistribution, answer serving, attribution obligations, explicit restrictions, reviewer approval state) remain strictly separated in `PHASE4_RIGHTS_REVIEW.csv`:
- **Existing holds preserved verbatim (`0` lifted):** `53` `PUBLISHER_TEXT_CONDITIONAL`, `14` `UNRESOLVED_SOURCE_SCOPE`, `5` `MATERIAL_OR_EDITION_REVIEW`, `7` `AUTHOR_VERSION_CONDITIONAL`, `1` `HAILPERIN_DERIVATIVE_CONDITIONAL` (`19` sources fully/partially held including `WATT-ENG-DBDESIGN-2014`, `HILDEBRAND-OPTIMIZATION-BOOK1`, `LEVIN-DMOI3-2021` `3` excluded pages).
- **`43` declared-only PDFs (`0` passages):** All held (`DECLARED_ONLY_UNINGESTED`, `UNKNOWN` licence). Inline non-LFS PDFs `00_Dialogue.pdf` (`eb985b86…`) and `06_Address_Spaces.pdf` (`c57de842…`) are recorded as `NON_LFS_INLINE_METADATA_DISCREPANCY` and remain blocked from ingestion.
- **Serving & Redistribution:** **`0 / 123` sources** are authorized for public answer serving or PDF redistribution. A CC licence tag alone never clears edition drift or missing attribution.

**Stop Gate 2:** All `19` rights holds and `43` declared-only holds remain intact pending explicit Owner Decisions A & D.
