# Cohort Separation and Leakage Control Plan (`metadata_aware_72q_v1`)

**Status:** `PASS_ZERO_OVERLAP`

## 1. Automated Disjointness Receipts Against Existing Frozen Cohorts

| Existing Frozen Instrument | File SHA-256 Prefix | Exact Text Matches | Max Token Jaccard | Shared Passage IDs | Status |
|---|---|---:|---:|---:|---|
| Day-6 Golden (`golden_queries.yaml`, 36Q) | `50166f16...` | `0` | `0.1364` | `0` (different ID space) | DISJOINT |
| D10 (`D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`, 36Q) | `c10a7da5...` | `0` | `0.1905` | `0` | DISJOINT |
| DIAG24 (`diagnostic_24q.yaml`, 24Q) | `c796d8f4...` | `0` | `0.1875` | `0` | DISJOINT |
| Protected 50Q (`queries_heldout_50.json`, 50Q + `50` qrel IDs) | `9e394309...` | `0` | `0.1111` | `0` | **DISJOINT** |

## 2. Non-Exposure & Private Passage Controls

- Protected 50Q question texts were checked strictly in-memory for lexical overlap (`max_token_jaccard < 0.50`, `0` exact matches) and were **never printed or written** into any file in `metadata_aware_72q_v1/`.
- No verbatim private source passage substring (`>= 60` consecutive characters from `PASSAGES__11f7p0Lg__cumulative_passages.jsonl`) is stored in tracked suite artifacts; only deterministic `passage_id`, verified `page`, and `text_sha256` digests are recorded.
- Rubrics were written from direct passage inspection without invoking Archipelago's inference API.
