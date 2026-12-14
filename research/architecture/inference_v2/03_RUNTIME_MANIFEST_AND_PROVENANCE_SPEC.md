# 03. Runtime Manifest and Provenance Specification

- **Manifest File:** `host_inference/release_manifest.json` (plus runtime loader `host_inference/engine/runtime_manifest.py`)
- **Corpus Release ID:** `460654496f423d88`
- **Pinned `Library_books` Revision:** `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`
- **Pinned `graphier` Revision:** `3aa89d8875c9ad673ee86c39b76fb15b57399efe`

## Active vs Staged vs Quarantined Counts (Authoritative Separation)
| Population | Records | Serving Eligible | Notes |
|---|---:|---|---|
| Legacy Active (`corpus_v4_3_minimum_retest_candidate`) | 364 passages / 7 docs / 5 domains | Active dev/chat fixture | Bounded legacy retrieval index |
| V5 Cumulative Candidate Passages | 23,352 passages / 80 ingested sources | No (`0`) | 17,900 legacy missing `document_id` (Phase 4 mapped 10,044 deterministic SHA matches) |
| V5 Development Staged (`DEV_STAGED_ONLY`) | 13,504 passages | No (`0`) | Diagnostic-only; blocked from public V5 serving |
| V5 Quarantined | 9,848 passages | No (`0`) | Rights, edition, or identity quarantine |
| V5 Accepted Semantic Edges | 0 edges | No (`0`) | 945,936 structural slots / 78,828 pairs remain unaccepted |
