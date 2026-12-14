# WEBSITE DOMAIN INVENTORY DIAGNOSIS (Phase 1)

Companion CSVs: `SOURCE_TO_WEBSITE_LINEAGE.csv` (123 registry rows), `DOMAIN_COUNT_RECONCILIATION.csv`.

## Root causes (each with receipt)

**RC1 — Homepage "Available knowledge areas" = legacy bounded corpus, not V5.**
`GET /api/chat/suggestions` → `candidate_corpus.suggestions_payload()` when `ARCHIPELAGO_CORPUS_VERSION=corpus_v4_3_minimum_retest_candidate`. Counts (24/294/7/33/6 = 364) are *passages* across 7 web/HTML docs. 0 of those 7 documents exist in `SOURCE_MASTER_REGISTRY.csv`. Receipt: live `/api/health` (`count 364`, `document_count 7`). That is why only 5 areas and tiny counts show.

**RC2 — Chat retrieval itself still runs on that same 364-passage corpus.** V5 has 0 serving-eligible passages by policy, so there is nothing eligible to switch to. This is intended fail-closed behaviour, not a bug.

**RC3 — The Inspector "Stack of Books" shows only six domain chips (AI/ML, OS, DBMS, DSA, Networks, Math).** They are hard-coded buttons in `host_inference/ui/fragments/chat-operations.html` (~lines 139–144, mirrored in `ui/chat`). Not data-driven, and they omit Compilers, Automata, Probability, Security, Software Eng., Architecture. A "Browse All 12 Domains" drawer exists in the same fragment but is hidden by default. (Mapping: chips are not a data limit; the six-domain look is a UI limit.)

**RC4 — The "(1 docs)" under AI & ML with Open Access filter** comes from the authenticated `/api/catalog/all` listing filtered by type; not reproduced here because the endpoint returns 401 without a session. UNVERIFIED — needs an authenticated test session.

**RC5 — V5 domains are unmapped.** Registry has 21 raw labels (20 ingested + `UNASSIGNED` for the 43 declared-only), e.g. `DSA_Discrete_Mathematics` 10, `Computer Networks` 8, `Database Systems` 7. No owner-approved 20→12 mapping exists (Decision B), so V5 counts cannot honestly be rolled into 12 canonical domains yet.

## Population reconciliation (do not add across rows)
| Population | Entity | Count | Receipt |
|---|---|---:|---|
| Legacy corpus_v4_3 | passages / docs | 364 / 7 | `/api/health` |
| V5 declared | PDFs | 105 | registry (62 ingested+declared, 43 declared-only) |
| V5 ingested | sources | 80 (62 declared + 18 unmanifested) | registry |
| V5 candidate passages | passages | 23,352 | sum of registry `passage_count` (checked) |
| Dev-staged / quarantined | passages | 13,504 / 9,848 | `/api/research/health` |
| Evidence-qualified / serving-eligible | passages | 0 / 0 | `/api/research/health` |
| Distributed Systems (raw label) | sources / passages | 3 / 1,607 | registry (checked) |
| Kùzu concepts / JSONL rows / pairs / edges | — | 22,987 / 51,842 / 78,828 / 0 accepted | Batch 1 audit; not re-measured this turn |
| Live graph | concepts | 631 (isolated fixture) | `/api/research/version` |

## Not root causes (checked)
- No pagination or caching truncation of the library payload (`open_access_catalog` returns 113 rows).
- Vercel is running the intended pinned HF revisions (version endpoint).
- Source rows are not lost; the 43 declared-only have 0 passages (never ingested), the 17,900 `document_id`-missing passages are an identity gap, not missing text.

## Fix status
Already live: homepage transparency block, library catalogue. Not yet done (gated): data-driven domain chips (needs Decision B), authenticated catalogue test, V5 counts on homepage as "candidate only".
