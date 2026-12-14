# Corpus Stabilization Report

**Status:** `STABILIZED_AS_READONLY_REPORT_ONLY — ZERO V5 PASSAGES SERVING-ELIGIBLE`

## 1. Verified V5 Corpus Inventory (Unchanged)
Per `BATCH2_OWNER_DECISION_PACKAGE.md` and `STABILIZATION_BASELINE.md`:
- **Declared documents:** `105` (`43` declared-only without ingested passages)
- **Ingested sources:** `80` (`18` ingested-only absent from declared manifest)
- **Total passages:** `23,352` (`13,504` development-staged, `9,848` quarantined)
- **Identity / provenance deficits:** `17,900` passages missing `document_id`; `65/80` sources missing title & URL; `75/80` sources missing author
- **Evidence-qualified passages:** `0`
- **Serving-eligible passages:** `0`
- **Dense embedding matrix:** `arctic_v5_safe_passages.npy` (`13,504 x 768 <f4`)

## 2. Code Fixes Implemented During Stabilization
1. **Removed silent AI domain fallback (`04-start-new-chat.js`):** Narrowed `'ai'` classification in `getCategory()` (`host_inference/ui/js/04-start-new-chat.js:240` and `ui/chat/js/04-start-new-chat.js:240`) to explicit ML/AI keywords and changed the fallback return from `'ai'` to `'unknown'`.
2. **Closed Pearson bookshelf manifest open-access & auth leaks (`host_inference/hostapp/routes/library.py:385-395`):** `/data/catalogs/pearson_bookshelf.json` returns `401` when `ctx.auth.required()` is active without a principal, `404` when `is_open_access_profile()` is true, and passes every entry through `public_book()` (`subscription_id` scrubbed).
3. **Pearson Option C preserved:** Zero full-text ingestion; ISBN-matched catalogue/reader metadata only.
4. **Honest V5 serving disclosure (`host_inference/hostapp/routes/pages.py`):** `/api/research/health` exposes `evidence_eligible: false` and explicit `v5_status` counts (`0` serving-eligible, `0` evidence-qualified, `13,504` dev-staged, `9,848` quarantined).

## 3. Remaining Owner-Gated Corpus Work
All corpus mutations remain blocked pending owner approval of Batch 2 **Decision A** (`Path B` freeze on 80 ingested sources), **Decision B** (`CANONICAL_DOMAINS` 12-domain taxonomy + `Distributed Systems` `1,607` staged passages), **Decision C** (`document_id` & bibliographic recovery), and **Decision D** (`19`-source unresolved rights backlog).
