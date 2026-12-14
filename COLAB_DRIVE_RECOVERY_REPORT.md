# COLAB / DRIVE RECOVERY REPORT (Phase 2)

Method: read-only `gdrive readonly` listing/search as pratay.karali2005@gmail.com. Nothing downloaded, moved, trashed or modified. Register: `COLAB_DRIVE_ARTIFACT_RECOVERY_REGISTER.csv` (1,150 artefact rows, 3,780 unique Drive objects seen).

## Access limits (stated honestly)
- The Drive root is a very large flat dump (the first 3,000 root items alone include 851 folders, 1,135 JSON, 358 octet-stream, 132 PDFs, 108 .py). A full recursive inventory was **not** possible: unlimited pagination hit the project-wide Drive API quota (HTTP 403 `RATE_LIMIT_EXCEEDED`, 12,000 req/min per project) twice. I used the 3,000-item root capture plus 12 keyword searches (several capped at 100 results). So the register is a **partial** inventory.
- The listing API gives no checksums. **All sha256 fields are NOT_COMPUTED**; therefore no row can honestly be called AUTHORITATIVE, and "DUPLICATE_IDENTICAL" below means same name and size only (127 rows).
- Parent folders were not resolved, so registry paths are name-only.
- A search for "annotation" failed (quota); human-annotation templates/completed annotations are therefore **UNKNOWN**, not absent.

## Findings
1. **Original ingestion outputs survive.** Families found (rows): CANDIDATE_SLOT parquet shards 46 (sizes 2 KB–276 MB), KUZU 48, PASSAGES (cumulative_passages) 30, EMBEDDINGS 71, FREEZE 31, MANIFEST 145, RIGHTS 95, RECOVERY 95, FIX01 9, FIX03 91, FIX04 13, FIX05 61, FIX06 24, FIX07 10, LEDGER 15, OKF 39, DAY02–05 103, AAKE 52, NOTEBOOK 8.
2. **Colab sessions with durable outputs:** Day-1 (v5_day01a…01k reports, freeze, Kùzu candidate, HF staging/reconciliation pointers) and later FIX/recovery families. 8 Colab notebooks seen (ARCHIPELAGO_DAY03, Day02 System Knowledge, FIX01_Rights, Untitled14–18); contents not opened, so which session produced which output is UNVERIFIED.
3. **Resumable checkpoints:** `checkpoint-50…645`, `checkpoint_receipts`, `checkpoints` folders exist (LoRA/model-style names); relevance to V5 ingestion not established.
4. **Duplicates:** 127 rows share name+size (probable duplicates, hash needed); two identically named `day01-rpeg-v5-51b71a81f510` folders flagged REQUIRES_OWNER_DECISION.
5. **Disagreement with V5 release:** not testable without hashes. HF branches `day01…day05-freeze-*` and `legacy-main-backup-20261208` exist in both HF repos (verified via `git ls-remote`), so V5 history is on HF as well as Drive.
6. **Absent:** nothing proven absent. Not searched: Day-5 extraction intermediates by exact name, human annotations.
7. **Re-ingestion necessary?** No for the 80 ingested sources: extraction (23,352 passages) exists in the release. See `REINGESTION_REQUIREMENTS.md`.
