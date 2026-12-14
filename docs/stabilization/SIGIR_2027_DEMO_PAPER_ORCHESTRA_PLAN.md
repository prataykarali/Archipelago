# SIGIR 2027 Demonstrations Track — Paper Orchestra Timeline & Readiness Plan

**Date:** 2026-12-14 | **Branch:** `sigir/vercel-layout-v1` | **Code Commit:** `9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`

---

## 1. Official SIGIR 2027 Demonstrations Track Constraints (`sigir2027.org`)

| Milestone / Rule | Official Requirement (AoE) | Remaining Time from 2026-12-14 |
| --- | --- | --- |
| **Demo Abstract Submission** | **February 4, 2027 (AoE)** | **52 days** |
| **Demo Paper Submission** | **February 11, 2027 (AoE)** | **59 days** |
| **Notification of Acceptance** | April 5, 2027 | 112 days |
| **Camera-Ready & Registration** | April 30, 2027 | 137 days |
| **Page Limit & Format** | **Max 4 pages** ACM two-column `sigconf` (+ unlimited references) | — |
| **Anonymity** | **Single-anonymous** (include author names and affiliations) | — |
| **Live System Requirement** | PDF must link a live web interface (plus credentials if auth-gated) or demo video | — |

---

## 2. How Near Are We? — Verified Readiness Scorecard

> Engineering/UI plumbing is far ahead of V5 scientific/rights qualification. These tracks are kept strictly separated below.

| Readiness Dimension | Status | Verified State as of `9e76f16` | Distance to SIGIR Demo Gate |
| --- | --- | --- | --- |
| **Core Web App & Architecture** | **READY (with env parity gate)** | `/` `/chat` `/library` `/research` `/academic/graph` & `/api/research/{version,health,eval-suites}` implemented; `6/6` contract+UI tests pass | Close remaining Cloudflare `HIGH` findings (`static.py`, `reader.py`, `/api/library/data`) |
| **Continuous Testing & Eval Harness** | **READY** | `run_36q.py` (`Day-6` `21/34 = 61.76%`, `D10` `36/36 HTTP 200`), `run_24q.py` (`24/24 HTTP 200`), `qualify_50q.py`, CI gates active on `sigir/vercel-layout-v1` | Fix pre-existing 5 unit-test drifts before claiming clean unit CI |
| **Vercel Live Parity (`archipelago-sigir.vercel.app`)** | **READY (`deployment_parity_verified: true`)** | Live `dpl_Hm6XUboVqbEaY9emk4p4KRScBJYE` serves `release_sha=9e76f16` (`open_access_only: true`, `HTTP 200` on `/api/research/*` & `/`, `401` fail-closed on `/chat`, zero 5xx/console errors) | Configure dedicated SIGIR reviewer test credentials for `/login` walkthrough |
| **V5 Corpus & Rights** | **NOT READY (`0` serving-eligible)** | `105` declared, `80` ingested, `23,352` passages (`13,504` dev-staged, `9,848` quarantined), `17,900` missing `document_id`, `65/80` missing title/URL, `75/80` missing author, `0` serving-eligible | Requires Batch 2 Decision A (**Path B**), B (` CANONICAL_DOMAINS`), C1 (`document_id` recovery), D1 (rights hold resolution) |
| **Kùzu V5 Graph Qualification** | **NOT READY (`0` accepted edges)** | `22,987` CandidateConcepts, `78,828` CandidatePairs, `1,728` FIX07 slots, `0` accepted semantic edges (`v5_readonly_adapter.py` disabled) | Requires Batch 2 Decision E (**Option E2** Stage A `300`-slot pilot with double annotation & `alpha >= 0.70`) |
| **Scientific Benchmark (`50Q` / `160Q`)** | **NOT_QUALIFIED** | `protected_50q` fails gate (`0/38` V5-answerable, `0/50` human gold, `445` algorithmic qrels, Arm D unavailable) | Honest demo framing OR complete Stage A + clean qualified subset evaluation |
| **Demo Video & 4-Page `sigconf` PDF** | **NOT STARTED (W6–W8)** | No draft manuscript or walkthrough screencast yet | Execute 6-stage Paper Orchestra workflow below (Jan 18 – Feb 11) |

---

## 3. Honest Demo Framing (Validated by Goldfish Scope Strategist & Design Critic)

Because V5 currently has `0` serving-eligible passages and `0` accepted semantic edges while the live app runs on the isolated `631`-concept OKF v2 D14 fixture + `364` V4.3 candidate passages:

- **Do NOT claim:** validated V5 graph-assisted retrieval gains or full-V5 academic Q&A accuracy unless Stage A (`Option E2`) + `C1`/`D1` corpus qualification finish cleanly before Week 6.
- **Defensible SIGIR 2027 Demo Thesis:** **Fail-Closed Academic Evidence Navigation & Provenance-Audited Retrieval** — demonstrating:
  1. Closed-world citation scrubbing (`SCRUB-01`) and `[S#]` tag verification (`CITE-01`),
  2. Granular `response_status` + 12-mode policy accountability (`SUPPORTED`, `PARTIAL`, `CONFLICTING`, `AMBIGUOUS`, `INSUFFICIENT`),
  3. Separate process vs. scientific health reporting (`/api/research/health`, `evidence_eligible`, `graph_qualified`),
  4. Rights-aware institutional deep-linking (**Pearson Option C**: ISBN-matched metadata only, zero full-text ingestion) alongside open-access separation, and
  5. Live inspection of continuous `36Q`/`24Q`/qualified-gate receipts (`/api/research/eval-suites`).

---

## 4. `google-research/paper-orchestra` 8-Week Timeline (Dec 14, 2026 → Feb 11, 2027)

### YAGNI Cutlist (Explicitly Defer Past Feb 11 Demo Paper)
- Defer Batch 2 Path A (`43` declared-only PDFs) and full `160Q` + `40–60Q` inferential cohort (keep for full research track / D15).
- Defer full `1,137` mypy / `143` pre-existing unit-test backlog that does not touch live demo routes.
- Defer Stage B (`>=300`-pair calibration expansion) if Stage A (`Option E2`) yields clean pilot statistics on a qualified subset.

| Week | Dates | Paper Orchestra Stage | Concrete Actions & Exit Gates |
| --- | --- | --- | --- |
| **W1** | Dec 14–20 | **Stage 1: Outline Agent (Framing & Owner Decisions)** | Lock Batch 2 Decisions A (**Path B**), B (`12` canonical domains, drop `'ai'` fallback), D (**D1** + Pearson Option C), E (**Option E2** Stage A), and F (P0 security triage). Scope Vercel Staging env vars to `Preview` and verify preview URL boot. Freeze 4-page `sigconf` section budget (`Abstract`, `1. Motivation & Fail-Closed Design`, `2. System Architecture`, `3. Provenance & Evaluation Audit`, `4. Interactive Demo Scenario`). |
| **W2–W3** | Dec 21–Jan 3 | **Stage 2: Literature Agent & Data Freeze** | Literature Agent compiles crisp comparison table (LectureBank, CourseMapper, KnowLP, XGraphRAG, GraphRAGProv). Close remaining Cloudflare `HIGH` findings (`static.py`, `reader.py`, `/api/library/data` closed-world gate). Execute `C1` (`document_id` backfill) + `D1` rights quarantine cleanly. Run `D14.13` Day-6 `36Q` regression & freeze system snapshot. |
| **W4–W5** | Jan 4–17 | **Stage 3: Pilot Ground-Truth & Plotting Agent** | Execute Stage A (`Option E2`) double-annotation pilot (`alpha >= 0.70`) or lock strictly on audited qualified subset + manual `36Q` worksheet review (`MANUAL_36Q_REVIEW_WORKSHEET.csv`). Plotting Agent generates high-DPI PDF figures/tables directly from frozen JSON receipts (`run_36q`, `run_24q`, `qualify_50q`, Stage A agreement stats). Re-deploy live demo URL + verify cold load + reviewer test account. |
| **W6** | Jan 18–24 | **Stage 4: Section Writers (Draft & Video Capture)** | Draft all 4 pages of ACM `sigconf` section-by-section tracing every claim/table cell directly to frozen SHA-256 artifacts. Record concise 2–3 minute annotated walkthrough video covering live query, citation click-through, conflict/abstention UI, provenance card, Pearson Option C deep link, and `/api/research/health`. |
| **W7** | Jan 25–31 | **Stage 5: Refinement Agent (EGM Red-Team)** | Run EGM review loop + Paper Orchestra Refinement Agent enforcing claim-to-receipt parity, strict `4-page` limit, single-anonymous author metadata check, and live URL/reviewer credential check via fresh browser session. |
| **W8** | Feb 1–11 | **Stage 6: Final LaTeX Compilation & Submission** | **Feb 4 AoE:** Submit Demo Abstract. **Feb 5–10:** Freeze LaTeX build, check PDF pagination (`<=4 pages + refs`), verify live URL stability (`vercel inspect` READY). **Feb 11 AoE:** Submit final 4-page `sigconf` PDF + supplementary video/URL link. |
