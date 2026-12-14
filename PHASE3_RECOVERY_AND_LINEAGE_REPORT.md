# PHASE 3 ARTIFACT VERIFICATION, COLAB RECOVERY & SOURCE LINEAGE REPORT

**Branch:** `sigir/vercel-layout-v1` (rollback tag `phase3-pre-start` at `a7de8d3`)  
**Scope:** Strictly read-only verification (`2026-12-14T05:54Z`). Zero mutations to corpus, Kùzu graph, FIX07 ledger, domain labels, rights holds, UI code, pinned HF branches, Vercel, or production.

## 1. Direct Answers to the Six Mission Questions

1. **Which original Colab ingestion sessions & outputs survive?**  
   `9` Archipelago V5 notebooks (`02_Archipelago_V5_Ingestion`, `Archipelago_V5_Day02`, `ARCHIPELAGO_DAY03`, `Archipelago_FIX01_Rights`, `Untitled`, `Untitled14`, `Untitled16`, `Untitled17`, `Untitled18`) plus `1` unrelated `Untitled15.ipynb` (`EFLA_EVIDENCE_RECOVERY_TOOL`) survive in Drive and were downloaded read-only (`PHASE3_COLAB_SESSION_LINEAGE.csv`). All `9` V5 notebooks preserve outputs (`cells_with_outputs`: `6/7` to `107/111`); `6/9` match filenames in the pinned/recovered outputs. None were executed.

2. **Which outputs correspond to the authoritative V5 release (`460654496f423d88`)?**  
   Across `642` hashed Drive downloads (`~377 MB`), **`106` files returned `HASH_MATCHED_TO_PINNED_RELEASE`** against pinned `Library_books@0bd19a9b` / `graphier@3aa89d88` / `SHA256SUMS.json`, including the complete **`23,352`-passage `cumulative_passages.jsonl`** (`11f7p0Lg…`, SHA-256 `902626255e964721…`), **`fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json`**, and Day-04/Day-05/FIX01..07 freeze & rights reports. An additional **`2`** matched local frozen copies in `~/archipelago_v5_runtime_stage` (`recovery_02d03d_report…`, `recovery_05_historical_semantic_score_quarantine…`).

3. **Which artefacts are duplicates, stale, incomplete or corrupted?**  
   In `PHASE3_ARTIFACT_VERIFICATION_REGISTER.csv` (`825` tracked rows = `642` downloaded + `183` large undownloaded binary metadata rows):
   - **`STALE = 4`:** Earlier `cumulative_passages.jsonl` snapshots (`20,272`, `20,932`, `21,490`, `22,279` rows) superseded by `11f7p0Lg…` (`23,352` rows).
   - **`CORRUPT = 1`:** `1BQpWgSL…/okf_graph.json` — failed JSON parse because the Drive file stores an unresolved HF cache relative symlink string (`../../../blobs/dd07f937…`).
   - **`PROBABLE_DUPLICATE_UNVERIFIED = 49`:** Undownloaded large `KUZU` / `CANDIDATE_SLOT` / `EMBEDDINGS` binaries whose byte sizes match pinned HF Git-LFS pointer sizes (hashes `NOT_COMPUTED` to protect disk space).
   - **`CONTENT_VERIFIED_NO_REFERENCE_HASH = 487`:** Cleanly parseable JSON/JSONL/notebook files not listed in pinned `SHA256SUMS.json` (notably `fix05cd_pilot_evidence_1696cf57216a38ff.json`).
   - **`UNRESOLVED = 176` / `INCOMPLETE = 0`:** Non-JSON binaries or undownloaded large shards without pinned size/hash match.

4. **Can the original 80-source ingestion be recovered without re-ingestion?**  
   **YES.** `cumulative_passages.jsonl` matches the pinned release and contains all `23,352` passages across all `80` ingested sources (`0` mismatches vs `SOURCE_MASTER_REGISTRY.csv`). All `43` declared-only PDFs remain gated outside ingestion (`0` pp, `UNKNOWN` licence). Notably, `00_Dialogue.pdf` and `06_Address_Spaces.pdf` (flagged `sha256=MISSING` in `SOURCE_MASTER_REGISTRY.csv`) **do exist** as non-LFS PDFs in pinned `Library_books` (`eb985b86…` and `c57de842…`).

5. **Can we reconstruct missing source/document identities & attribution?**  
   **PARTIALLY, without guessing.** Every one of the `17,900` passages missing `document_id` carries `document_sha256`, `source_id`, and `page`. Of those, **`10,044` passages (`53` sources)** cryptographically match pinned `Library_books` PDFs (`531` `day01_papers` + `9,513` `_v5_origin=None`). The remaining `7,856` passages (`4` declared books with PDF SHA drift + `18` unmanifested sources) lack an exact pinned PDF SHA match. Attribution gaps remain severe (`65/80` missing title/URL, `75/80` missing author) and require bibliographic recovery (Decision C).

6. **What is missing before domain normalization, evidence qualification, and website integration?**  
   - **Owner Decision B:** Resolve `Distributed Systems` (`1,607` pp), `Information Retrieval` (`789` pp), `Statistics` (`1,595` pp), and `DSA_Discrete_Mathematics` (`531` pp / `10` papers).
   - **Owner Decisions A, C, D:** Declare path for `43` declared-only PDFs (`UNKNOWN` licence), approve `document_id`/attribution backfill rules, and resolve the `19` rights-held sources.
   - **Human adjudication (Phase 6+):** Run double-annotated adjudication starting on the `864` `STANDARD_PILOT_PENDING_QUALIFICATION` slots (now `100%` resolvable to concrete `passage_id`s via recovered `fix05cd_pilot_evidence_1696cf57216a38ff.json`), keeping `576 + 288` deferred slots quarantined.
   - **Authenticated Vercel preview test session:** Needed to verify `/api/catalog/all` and `/api/chat` live (`401` when unauthenticated today).

## 2. Acceptance Criteria Verdict Table (1–12)

| # | Mandatory Criterion | Verdict | Deliverable / Evidence |
|---:|---|---|---|
| 1 | Checksum-backed artefact verification register | **PASS** (partial download scope: 642 hashed, 183 large binaries `NOT_COMPUTED`) | [PHASE3_ARTIFACT_VERIFICATION_REGISTER.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_ARTIFACT_VERIFICATION_REGISTER.csv) |
| 2 | Colab session-to-output lineage table | **PASS** | [PHASE3_COLAB_SESSION_LINEAGE.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_COLAB_SESSION_LINEAGE.csv) |
| 3 | Source-to-passage identity reconciliation | **PASS** | [PHASE3_SOURCE_RECONCILIATION.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_SOURCE_RECONCILIATION.csv) |
| 4 | Quantified orphan-passage report | **PASS** | [PHASE3_ORPHAN_PASSAGE_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_ORPHAN_PASSAGE_REPORT.md) |
| 5 | Kùzu / JSONL concept reconciliation | **PARTIAL** (LFS pointers + pinned audit reconciled; multi-GB raw `.kuzu`/JSONL binaries not opened locally) | [PHASE3_GRAPH_AND_CONCEPT_INTEGRITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_GRAPH_AND_CONCEPT_INTEGRITY_REPORT.md) |
| 6 | Candidate-pair / evidence-reference integrity report | **PASS** (`1,728/1,728` FIX07 best evidence IDs resolved via recovered `fix05cd`) | [PHASE3_GRAPH_AND_CONCEPT_INTEGRITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_GRAPH_AND_CONCEPT_INTEGRITY_REPORT.md) |
| 7 | Rights & attribution exception register | **PASS** | [PHASE3_RIGHTS_AND_ATTRIBUTION_EXCEPTIONS.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_RIGHTS_AND_ATTRIBUTION_EXCEPTIONS.md) |
| 8 | Source-level re-ingestion decision | **PASS** | [PHASE3_REINGESTION_DECISION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_REINGESTION_DECISION_REPORT.md), [PHASE3_REINGESTION_DECISION.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_REINGESTION_DECISION.csv) |
| 9 | Revised 20-to-12 domain mapping decision table | **PASS** | [PHASE3_DOMAIN_MAPPING_DECISION.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_DOMAIN_MAPPING_DECISION.md), [PHASE3_DOMAIN_MAPPING_DECISION.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_DOMAIN_MAPPING_DECISION.csv) |
| 10 | Website UI-to-data lineage report (+ correction spec) | **PARTIAL** (7/8 live or code-verified; authenticated `/api/catalog/all` live response `UNVERIFIED` without session) | [PHASE3_WEBSITE_LINEAGE_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/PHASE3_WEBSITE_LINEAGE_REPORT.md) |
| 11 | Machine-readable JSON verification receipt | **PASS** | [PHASE3_VERIFICATION_RECEIPTS.json](file:///home/pratay-karali/Desktop/archipelago/PHASE3_VERIFICATION_RECEIPTS.json) |
| 12 | Reproducible verification commands | **PASS** | See §3 below + [reproduce_phase3_verification.py](file:///home/pratay-karali/Desktop/archipelago/scripts/reproduce_phase3_verification.py) |

## 3. Reproducible Commands

```bash
# Re-verify outputs read-only (requires scratch dir ref/ & dl/ outside repo):
/usr/bin/python3 scripts/reproduce_phase3_verification.py --check-only
/usr/bin/python3 -m ruff check scripts/reproduce_phase3_verification.py
/usr/bin/python3 -m pytest -q --no-header -p no:cacheprovider tests/contract/test_stabilization_contracts.py
```
