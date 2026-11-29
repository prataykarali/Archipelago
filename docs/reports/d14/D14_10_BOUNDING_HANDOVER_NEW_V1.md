# D14.10 bounded handover — 29 November 2026

**Engineering verdict: REVISE.** This is new same-coder evidence, not an independent verification or a replacement for historical reports. The graph topology, V1–V3 corpora, protected material, manuscript, deployment aliases, and held-out evaluation were left unchanged.

## Verified closed

| Item | Evidence |
| --- | --- |
| Original protected worksheet found | The original-workspace `outputs/d11-a-author-diagnostic/D11_A_AUTHOR_DIAGNOSTIC_WORKSHEET.xlsx` SHA-256 matches registered `30ddfbee8b57c263beede4524fa9738b822a4fdfe762c96dfc66bdac6389df08`. |
| Original 36-query retest prompts delivered | `D14_10_ORIGINAL_36Q_AUTHOR_RETEST_PACKET_NEW_V1.csv` has the 36 distinct original IDs and queries. All hosted-result and human-judgment fields are blank. This is an author packet, not a run. |
| PostgreSQL and SQLite source identity recovery | Eight retained official HTML component files matched their exact authoritative pages. Their former aggregate hashes were **not** reproduced or claimed. V4.1 re-ingested the components into new source records with per-page hashes and section locators. |
| Frozen graph metadata synchronized | Private `Prataykarali/graphier` revision `ef2c4140110e4341da02a99813ea4ac26646584b`, isolated path `d14_10/graph_metadata_candidate_v1_4f6861e6131c`. All six remote files were downloaded at that revision and matched local SHA-256 values in `D14_10_GRAPHIER_METADATA_SYNC_NEW_V1.json`. Embedded third-party passage text was removed. All 631 nodes and 1,943 pending edges remain. Existing paths and consumers were not changed. |
| Bounded local code checks | Four relevant unit tests passed; Ruff checked changed Python files; Node syntax checked the attribution UI script. These are same-coder technical checks only. |
| Existing alias authenticated diagnostic | The author recovered a `sigirguest` session on `archipelago-sigir.vercel.app`. One paging query completed with three cited passage IDs from `08_Paging.pdf`; its reader resolved page 3 of 15. Reload preserved the signed-in badge and returned Online. This demonstrates a read-only legacy flow, not isolated staging acceptance. |

## Corpus and concept evidence

The original 15-source V4 draft is intact: 5,609 passages, SHA-256 `9c2645794f485d6ab27acdc31db05953fbd37604cc599f2b0f9aa3e23d7f5b99`. A deterministic candidate association using graph names, aliases, and section metadata found 74 concepts with explicit ID candidates and 70 more with exact lexical candidates; 487 of 631 had no such candidate. Lexical or ID matches do **not** establish semantic support. This establishes that some missing associations can be recovered from V4 without new ingestion, while most concepts remain unsupported by this bounded test.

V4.1, a separate source-identity recovery draft, has 5,727 passages, SHA-256 `10aee7ea73e12f7d621eeefd5504c69d0a552f7faa8afbc94ddaf5df12bb5cb2`. V4.2, a separate sentence-bound PDF cleanup draft from the same 15 sources, has 4,649 passages, SHA-256 `39ab7903ce5e6127d66694df1e8c13d3ed337c88a26a9fa9ab11f74e9a74ecf7`. Its quarantine register records 2,931 supersession or exclusion decisions. V4.2 still includes clear front matter, table-of-contents, and figure artifacts in representative source samples. Its concept map has 66 explicit ID candidates, 76 additional lexical candidates, and 489 without lexical candidates. These are incomplete drafts and were not uploaded to `Library_books` or staged.

The sampled defects and outstanding third-party exception review prevent a rights and passage-quality clearance. The [PostgreSQL License](https://www.postgresql.org/about/licence/) requires its copyright notice and three license paragraphs in copies of documentation; the current draft's short notice and link do not yet satisfy that obligation. MIT and ShareAlike notice handling also needs source-specific final review. No new documents were ingested beyond the already selected 15-source scope, and no arbitrary graph coverage target was imposed.

## Remaining blockers

| Status | Blocker | Exact correction or owner action |
| --- | --- | --- |
| BLOCKED BY MISSING EVIDENCE | Exact hosted V2 rights inventory | Browser access can see private Supabase object `archipelago-sigir-private/d10-s4/93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52.jsonl`, but browser download has not yielded local bytes. The Supabase connector lists a different account's project and denies `edokbtmhztkhndmxetpy`. Connect the authorized research account to the Supabase integration or provide the exact object as a local file. Verify its SHA-256 before per-document audit. Until then, do not treat active V2 as rights-cleared. |
| BLOCKED BY MISSING EVIDENCE | Final V4 corpus | Finish reproducible quality cleanup, representative passage review, source-specific third-party and notice checks. Then version a final manifest with exact counts and hashes. No `Library_books` upload or Supabase activation should use V4, V4.1, or V4.2 drafts. |
| BLOCKED BY ACCESS | Isolated staging B6 | Vercel protection passed, but the isolated deployment app returned “Your session reached its maximum lifetime” for the diagnostic query. The recovered `sigirguest` session was on the existing alias, a different host. A fresh isolated deployment session and completed citation/reader trace remain to be observed. No isolated B6 pass is claimed. |
| BLOCKED BY MISSING EVIDENCE | Hosted parity | Readiness on the existing alias reports V2 (3,025 passages, 43 documents, SHA-256 `93f6db39cb10d03beeb41c48469d138be27b62ed90aa59d20dd4c5107fbb2e52`) and graph prefix `9818ac0e8fd3` with 610 concepts. This differs from the frozen 631-node candidate graph and does not establish isolated staging parity. A finalized rights-cleared corpus has not been activated. |
| REQUIRES AUTHOR DECISION | Scientific baseline and graph judgments | Snowflake v1.5 remains the provisional dense model; no final scientific baseline or graph edge verification is inferred. The original 36-query and blank graph review packets await author judgments. |

The authenticated alias paging answer cited `archipelago-books-cs/ostep_three_easy_pieces/08_Paging.pdf::paging_seed_001`, `_002`, and `_003`; the interface displayed excerpts and linked the PDF reader. The D14.9 rights audit has not cleared OSTEP passage redistribution. The alias was only observed, not modified or promoted. Its release SHA is `fe8887c878e27f1770690236513f0f6c79c37d7c`.

The isolated URL remains `https://archipelago-sigir-670tlv38p-sigir1.vercel.app/`. No finalized corpus manifest, `Library_books` revision, or isolated B6 pass exists to report. D14.10 is **not ready for author retest**; D15 stays locked.
