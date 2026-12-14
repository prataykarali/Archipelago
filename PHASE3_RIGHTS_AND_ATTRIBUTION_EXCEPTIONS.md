# PHASE 3 RIGHTS AND ATTRIBUTION EXCEPTIONS

**Sources audited:** `SOURCE_MASTER_REGISTRY.csv` (123 rows), `PHASE3_SOURCE_RECONCILIATION.csv`, `fix01h_source_processing_review_manifest_1d28c5b2882abb95.json` (`graphier@3aa89d88`), and `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json`.

## 1. Separate Governance States Across V5 (Never Conflate)

| Governance State | Sources (of 123 / 80 ingested) | Passages (of 23,352 ingested) | Receipt / Basis |
|---|---:|---:|---|
| 1. Declared PDFs in V5 manifest | 105 | — | `SOURCE_MASTER_REGISTRY.csv` (`62` ingested + `43` uningested) |
| 2. Ingested in `cumulative_passages.jsonl` | 80 (`62` declared + `18` unmanifested) | 23,352 | `PASSAGES__11f7p0Lg__cumulative_passages.jsonl` |
| 3. `fix01h` dev-staged (`DEVELOPMENT_ONLY_CONDITIONAL`) | 60 full + 1 partial (`LEVIN`) | 13,504 | `safe_passage_row_index.jsonl` + `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json` |
| 4. `fix01h` quarantined passages | 19 full + 1 partial (`LEVIN`: 3 pp) | 9,848 | `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json` (`fix01h_dev_quarantined_blocked`) |
| 5. Attribution COMPLETE (`title`, `author`, `source_url` present) | **5 / 80** ingested (`5 / 123` total) | — | `PHASE3_SOURCE_RECONCILIATION.csv` |
| 6. `document_id` complete | **5 / 80** ingested | 5,452 / 23,352 | `cumulative_passages.jsonl` |
| 7. Evidence-qualified passages | **0** | **0 / 23,352** | `/api/research/health`, `RELEASE_MANIFEST.json` |
| 8. Serving-eligible / `production_authorized` | **0** | **0 / 23,352** | `fix01h` (`fix01h_production_allowed = 0`) |

## 2. Attribution Exceptions Across the 80 Ingested & 43 Declared-Only Sources

- **Ingested (80):** `65 / 80` missing `title`, `75 / 80` missing `author_or_org`, `65 / 80` missing `acquisition_provenance` (`source_url`). Specifically: `65` sources are `MISSING(title,author,source_url)`, `10` are `MISSING(author)` (the `day01_papers` LIPIcs group), and only `5` (`day01_base` books) are `COMPLETE`.
- **Declared-only (43):** `43 / 43` are `MISSING(author,source_url)` and have `license = UNKNOWN` in `SOURCE_MASTER_REGISTRY.csv`.

## 3. Rights Exceptions & Priority Cases (`fix01h` Categories)

Across the `80` ingested sources in `SIGIR_FULL_CORPUS_GRAPH_OKF_AUDIT.json` / `fix01h`:
- `PUBLISHER_TEXT_CONDITIONAL`: `53` sources (`local_inference_authorized = False` until scope/attribution checks pass).
- `UNRESOLVED_SOURCE_SCOPE`: `14` sources (held / quarantined).
- `MATERIAL_OR_EDITION_REVIEW`: `5` sources (held / quarantined).
- `AUTHOR_VERSION_CONDITIONAL`: `7` sources.
- `HAILPERIN_DERIVATIVE_CONDITIONAL`: `1` source (`HAILPERIN-OSM-REV131`, `1,529` pp, `INGESTED_UNMANIFESTED`).

Priority cases verified in `SOURCE_MASTER_REGISTRY.csv` & `cumulative_passages.jsonl`:
- **`WATT-ENG-DBDESIGN-2014` (`184` pp):** `FULLY_QUARANTINED: FIX01F_SOURCE_RIGHTS_HOLD:184` — conflicting licence evidence (CC-BY-4.0 declared vs CC-BY-NC-SA-3.0 historical evidence) **and** PDF SHA drift between `Library_books` (`154b3557…`) and ingested passages (`d6311d2f…`).
- **`HILDEBRAND-OPTIMIZATION-BOOK1` (`1,200` pp):** `FULLY_QUARANTINED: FIX01F_SOURCE_RIGHTS_HOLD:1200` — three conflicting CC licence versions under campaign rights hold.
- **`LEVIN-DMOI3-2021` (`772` pp):** `PARTIAL_STAGED_AND_QUARANTINED` (`769` dev-staged / `3` quarantined due to `EXPLICIT_PAGE_GRANT` restriction).
- **Declared-only 43 PDFs (`0` pp):** Held (`UNKNOWN` licence). **No source rights holds were lifted or altered.**
