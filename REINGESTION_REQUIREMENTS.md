# RE-INGESTION REQUIREMENTS (proposal only; nothing executed)

Basis: `SOURCE_RECOVERY_DECISION_MATRIX.csv` (123 registry rows).

| Class | Sources | Meaning | Action |
|---|---:|---|---|
| A | 62 | Declared, ingested, extraction present, PDF in pinned release | No re-extraction. Backfill identity/attribution (Decision C) |
| A* | 18 | Ingested but not in declared manifest | No re-extraction. Manifest/identity reconciliation |
| E | 41 | Declared-only, PDF in pinned release (sha present), 0 passages, licence UNKNOWN | **Blocked** by rights/identity. Not queued |
| D? | 2 | Declared-only, sha256 MISSING (e.g. `00_Dialogue`), PDF existence unverified | Verify existence first |

**Sources genuinely needing re-ingestion today: 0.** The 43 declared-only PDFs are the only candidates; they are 25 papers + 18 books, all licence UNKNOWN, so they cannot enter a queue until rights are resolved (Decision A path A; Decision D). Whether Drive holds extractions for them is unchecked (a Drive search by source id is the next read-only step).

Estimated work if the owner later approves Path A for a rights-cleared subset: per source, rights+edition check, extract (existing pipeline), identity assignment, quarantine routing. Effort is dominated by rights review, not compute; no estimate of passage yield is made because none can be justified without the PDFs' page counts.
