# COLAB AND INGESTION RECOVERY REPORT (Stage 2, read-only)

Branch `sigir/vercel-layout-v1`. Nothing was re-run, uploaded or overwritten. Figures come from the scout audit (subagent `b1c2825f`) and manifest inspection; none are re-measured unless stated.

Classes: A complete+recoverable, B complete but not synchronized, C partial+resumable, D failed with recoverable checkpoints, E failed without outputs, F duplicate, G unknown.

| Artifact / run | Location | Content | Class | Incorporated in V5? | Action |
|---|---|---|---|---|---|
| `v5_day01a` (day01_base) | Drive `.../aake_v1/ingestion/v5_day01a_20261201T050651_386469Z` | 5 books, 5,452 pp, 12,874 JSONL concepts | A | Yes (partly via release) | None; keep |
| `v5_day01papers` | Drive `.../v5_day01papers_ingestion_20261201T064849_561692Z` | 10 LIPIcs, 531 pp, missing `document_id` | C | Partly | Backfill document identity (owner Decision C) |
| V5 UNKNOWN-origin ingest | HF/Drive | 65 sources / 17,369 pp; 38,968 unlinked `r5_*` concepts; 18 unmanifested (4,992 pp); 43 declared with 0 pp | C | Yes | Reconcile identity; selective re-ingest only after rights gate |
| V5 frozen release `460654496f423d88` | HF `Library_books@0bd19a9b`, `graphier@3aa89d88`, Kùzu `05b00dab` | 13,504×768 embeddings | B | Pinned release | Do not touch |
| HF candidate `sigir2027-verified-v5-1` | `1a6fb1f4` / `57b2e793` | 116/116 verified | B | Candidate | Upload/promote needs owner approval |
| HF freeze/backup branches (`...-460654496f423d88`, `day05-freeze-...`, `legacy-main-backup-20261208`) | HF | snapshots | F / G | n/a | Investigate; never delete |
| FIX06 semantic pilot | graphier `fix06_01_*` | 144 pairs / 1,728 slots; 425 NLI≥0.8; 59 CPL≥0.5; `E#####` id mismatch | D | Diagnostic only | Keep quarantined |
| FIX07 + RECOVERY-05 ledgers | graphier; local `~/archipelago_v5_runtime_stage/recovery_05_..._77c17356a9f8f8bc.json` | 864 pilot / 576 diagnostic / 288 draft; 0 accepted | B | Preserved | Human adjudication only |
| `corpus_v2_d10_3025` | D10 manifest (sha 93f6db39) | 43 PDFs / 3,025 pp | B | No | Candidate for Decision A |
| `corpus_v3_d14` | D14 manifest | 68 OA docs / 11,768 pp; 2 ACQUISITION_FAILED | C | No | Resume failures only after approval |
| `corpus_v4_3` | bounded corpus (sha 9fef26a6) | 7 docs / 364 pp; 0/7 overlap with V5 registry | B | No (legacy) | Label as legacy on site (done) |
| OKF v1 / v2 | repo | 610n/1,988e; 631n/1,943e; 0 refs grounded in V5 | B | No | Keep isolated |
| Local stage dir `~/archipelago_v5_runtime_stage/` (14 MB) | local | `fix04d_development_passage_catalog_50e1ef0f5f750e7d.json`, `recovery_02d03d_unlocked/`, `recovery_05_...json` | B | Referenced | Read-only inspected; keep |
| Colab notebooks (`*.ipynb`) and other Drive items | Drive | not enumerated | G | UNKNOWN | Drive CLI is outside the workflow sandbox PATH; no bypass attempted. Needs an authorized Drive listing |

## Conclusions
- Nothing is proven lost. Durable outputs exist for the main V5 run; the gaps are identity metadata (`document_id`, titles, authors), not missing passages.
- A missing Colab runtime was not treated as missing data.
- Genuine re-ingestion candidates: the 43 declared-only PDFs (rights-gated, owner Decision A) and the 2 failed D14 acquisitions.
- Unverified: Drive contents (G). No claim made.


## Drive verification (read-only, `gdrive readonly search`, account pratay.karali2005@gmail.com, 2026-12-14)

The Drive CLI works from the agent shell (earlier "unknown" status was a missing workspace directory, now fixed). Only `search` calls were made; nothing was downloaded, moved or modified.

| Item (Drive ID prefix) | Type | Class | Note |
|---|---|---|---|
| `ARCHIPELAGO_DAY03.ipynb` (1sbc-sd_) | Colab notebook | PRESENT_BUT_UNVERIFIED | Not opened |
| `Archipelago_V5_Day02_System_Knowledge...` (1SdhC5QS) | Colab notebook | PRESENT_BUT_UNVERIFIED | |
| `Archipelago_FIX01_Rights.ipynb` (1lWE9YEu) | Colab notebook | PRESENT_BUT_UNVERIFIED | Rights lane |
| `Untitled14`–`Untitled18.ipynb`, `Untitled` | Colab notebooks | PRESENT_BUT_UNVERIFIED | Purpose UNKNOWN |
| `v5_day01a`…`v5_day01k` reports (c1 rights/provenance, c2 extraction reconciliation, b1 extraction, b1r page recovery, d consolidated export, e remote freeze, f1/f2 diagnostics, g1/g2h relation/policy, i runtime, j retrieval validation, k final engineering freeze) | JSON reports | PRESENT_BUT_UNVERIFIED | Day-1 receipts survive; several duplicated names (b4a preflight x3, c1 x2, b2 x2, e freeze x2) = candidate DUPLICATE |
| `V5_DAY01_FREEZE / HF_STAGING / KUZU / GRAPH_VALIDATION / HF_RECONCILIATION / FINAL` pointers + matching dated folders | pointer JSON + folders | PRESENT_BUT_UNVERIFIED | Freeze `20261201T072404`, Kùzu candidate `20261201T0705…` |
| `day01-rpeg-v5-51b71a81f510` (two folders) | folders | DUPLICATE? | Two folders with the same name |
| `aake_concept_first_v5_r1`, `aake_encoder_01_r1`, `aake_encoder_02_nli_r1`, `aake_07a`…`07e` eval/screen/selection folders + pointers + `.py` | folders/JSON/py | PRESENT_BUT_UNVERIFIED | Model selection / AAKE lineage (feeds D14.11-B6) |

Conclusions: Colab work was persisted to Drive (notebooks, Day-1 receipts, freeze, Kùzu candidate, HF staging). The Day-1 outputs are therefore recoverable without re-ingestion. Not yet done: per-file SHA-256 and counts for each Drive artefact (needs downloads; to be done read-only into a scratch dir on request, since the user wants resources kept off local disk). Day 2–5 folders were not enumerated in this pass.
