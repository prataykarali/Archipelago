# Archipelago — Second Test Validation Report

## Acceptance Decision Summary

- **Structural Acceptance (Checks CHK-01 to CHK-12):** **PASS** (12/12 PASS, 0 FAIL)
- **Scientific / Complete-Enrichment Acceptance:** **HOLD** — 10/44 authors remain unresolved/conflation-rejected, 6/13 papers have cross-universe OpenCitations lag, and minor OpenAlex count gaps persist.
- **Licensed Metrics Verification:** **NOT_TESTABLE** — Clarivate JCR/InCites, Elsevier Scopus, Dimensions, Altmetric, and Mendeley require authorized licenses.

## Detailed Check Matrix

| ID | Check | Status | Detail | Affected Records |
|----|-------|--------|--------|------------------|
| `CHK-01` | Schema integrity & formula safety | **PASS** | Exact match to test1.xlsx (16/12/27) & test.xlsx (42/43/40); 0 formulas. | None |
| `CHK-02` | Primary-key uniqueness | **PASS** | All PKs unique (44 AUTHORS, 8 PUBLICATIONS, 13 PAPERS). | None |
| `CHK-03` | Foreign-key integrity | **PASS** | Every paper Author ID, Venue ID, and author cohort Paper ID resolves. | None |
| `CHK-04` | Duplicate-title adjudication | **PASS** | Both duplicate-title groups adjudicated (['artificial intelligence', 'fredericksburg high school aeroscience program - nozzle and fuel grain material study']); all 13 papers retained. | None |
| `CHK-05` | Identity & ORCID checksum consistency | **PASS** | All author counts match lists, all ORCIDs pass ISO 7064 checksum, all unresolved authors excluded. | None |
| `CHK-06` | Field-level provenance ledger | **PASS** | All 125 columns documented in SECOND_TEST_FIELD_PROVENANCE.csv. | None |
| `CHK-07` | Citation-date & same-universe consistency | **PASS** | All 13 papers have valid dates, consistent Citations/year, and zero ns+sc > total contradictions. | None |
| `CHK-08` | Venue classification & metric scoping | **PASS** | 6 Journals + 2 Conference series verified; 0 HTML entities; journal-only metrics scoped cleanly. | None |
| `CHK-09` | Explicit missingness semantics | **PASS** | Zero blank cells across both workbooks; all missingness tokens in approved vocabulary. | None |
| `CHK-10` | Source reproducibility (evidence cache) | **PASS** | evidence_cache.json holds 13/13 OA works, 8/8 OA sources, 18/18 ORCID v3.0 HTTP 200 records, snapshot 2026-12-25. | None |
| `CHK-11` | Ranking eligibility safety | **PASS** | Zero ranking scores/weights; no unresolved or global profile auto-qualified for topic ranking. | None |
| `CHK-12` | Base-vs-expanded workbook parity | **PASS** | 0 diffs across all 55 shared columns and all rows (was 513 diffs in original inputs). | None |
| `SCI-01` | Author identity resolution completeness | **HOLD** | 10/44 authors remain unresolved or had homonym-conflated profiles rejected; excluded from ranking until independent archival proof. | author-unverified:2116407564, author-unverified:2069154759, author-unverified:2600378581, author-unverified:49154246, author-unverified:2114064972, author-unverified:97a2aea90ec95420, author-unverified:3163a727116f6cd6, author-unverified:5f5b487069ebdf07, author-unverified:a5dd656676c790bd, author-unverified:101462608 |
| `SCI-02` | Global author profile completeness (inventory parity) | **HOLD** | 24/44 verified authors have minor OpenAlex works_count vs live-paginated gap or S2-only profile; held from topic ranking. | 24 authors (see SECOND_TEST_AUDIT_REPORT.md) |
| `SCI-03` | Same-universe self-citation coverage (OpenCitations) | **HOLD** | 6/13 papers have OpenCitations incoming count < OpenAlex total citation count; kept INSUFFICIENT_SOURCE_DATA. | 10.1007/s00146-025-02466-9, 10.1186/s40364-024-00557-1, 10.2514/1.j059183, 10.2514/6.2007-603, 10.1016/0004-3702(86)90034-2, 10.1016/0004-3702(85)90088-8 |
| `LIC-01` | Proprietary licensed metrics (JCR/Scopus/Dimensions/InCites/Altmetric/Mendeley) | **NOT_TESTABLE** | External institutional licenses required; marked LICENSE_RESTRICTED (never bypassed or approximated). | 6 journals + 13 papers (see SECOND_TEST_DEFECT_REGISTER.csv DEF-015) |
