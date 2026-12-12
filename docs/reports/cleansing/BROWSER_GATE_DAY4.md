# Browser verification leg — Days 1–5 closure

**Gate:** `scripts/cleansing/browser_gate.py`
**Verdict:** PASSED — 16/16 checks
**Run:** 2026-12-12, Chromium 160.0.8195.19 via Playwright 1.66.0, viewport 1440×900
**Report:** `docs/reports/cleansing/browser_gate/browser_gate_results.json`
**Shots:** `docs/reports/cleansing/browser_gate/*.png`

```bash
ARCHIPELAGO_AUTH_REQUIRED=0 .venv/bin/python scripts/cleansing/browser_gate.py
```

The host is booted as a user would (`host_inference/server.py`), the **served** page is
driven (`/chat`), and assertions are read from the rendered DOM. `/` is the marketing
landing page and is not under test.

## Why this leg existed

Every earlier gate called the Flask routes with a test client. That proves the contract,
not the screen. Three Appendix-A points cannot be settled that way:

| Point | Why HTTP cannot settle it |
|---|---|
| A4 / A5 | An element can be in the response and still be invisible, or removed and re-added by JS. Visibility is a computed, post-JS property. |
| A1 | The word can be injected by Python (evidence labels) and rendered in a panel that is `display:none` until opened. A scan of `ui/` cannot see it. |
| A34 | `paused`, `readyState` and autoplay policy only exist in a browser with a media stack. |

## Results

| Point | Check | Evidence |
|---|---|---|
| A4 | No graph visualization visible | `graph ids visible=[]`, `labelled controls=[]` |
| A4-post | Still none after 3 real turns | idem |
| A5 | No separate sources panel | `panel ids visible=[]`, `headings=[]` |
| A5-post | Still none after 3 real turns | idem |
| A1 | No "passage" in UI chrome, pipeline **open** | `chrome hits=[]`; 1 catalogue title allowlisted |
| A20 | Responses appear | 3/3 turns ≥40 chars (4861 / 3630 / 3263) |
| A21 | Chat never stuck | idle returns 16.4 s / 21.0 s / 27.3 s |
| A21-error | Composer releases after aborted request | 0.5 s |
| A34 ×7 | Visible clip playing at idle, after send, repeat, third, error, blur/refocus | exactly **1** visible playing clip each sample, `readyState=4` |
| network | No 4xx/5xx on page-critical resources | none (identity-gated `/api/chat/quota` 401 exempt) |
| console | No unexpected console errors | 0 unexpected of 4 |

Video samples are taken at seven points and each asserts the clip is `paused === false`,
`readyState >= 2`, and that exactly one visible clip is playing — the corrected gate from
plan §4.3 (a "currentTime strictly increasing" test would be invalid, the think clip loops).

## Defects this leg found (all fixed in the same increment)

1. **§1 leak, user-visible.** `provenance.py` rendered "Available Full-Text Passages" into
   `#retrieval-mode-indicator` (387×19 px at 841,110) and the inspector trace. The Day 4
   source scan had classified these as internal identifiers; the browser proved otherwise.
   Nine label/badge/mode strings reworded; internal contract keys untouched.
2. **Broken fetch.** `ui/js/02--kw-highlights.js:161` requests
   `/data/catalogs/pearson_bookshelf.json`, which no route served — a 404 on every page
   load, leaving `state.PEARSON_BOOK_CATALOG` empty and breaking id/ISBN/slug → reader
   navigation. Now served through the *same* OD-2 Option C filter as the catalogue
   endpoints (`library_registry.eligible_pearson_entries`), so the resolver map cannot
   expose entries the pages exclude. 40 of 40 rows eligible, inventory source
   `huggingface` (136 dataset PDFs) — genuinely dataset-backed, not self-approved.
3. **Gate's own false positive.** "Dense Passage Retrieval for Open-Domain Question
   Answering (Karpukhin et al., 2020)" is a real title. Titles are now allowlisted by
   fetching the live catalogue, matched on words so DOM whitespace cannot defeat it.

## Observations carried forward (not defects of this increment)

- **Answer prose still says "passage"** (2 occurrences, e.g. "retrieve relevant documents
  or passages"). This is generated text, not UI copy: plan §4 Day 6 gives the
  post-generation scrubber the job of rejecting it. Measured and reported, not gated here.
- **Signed-out identity noise.** `/api/chat/quota` 401 and a `storage-key.js` throw
  ("Sign in before accessing saved data") appear when the harness runs anonymous. Both
  are identity-gated by design and are explicitly named as exempt, so nothing else can
  hide behind them. The authenticated leg (role accounts) is still unrun.
- **`test_source_links.py`: 7 pre-existing failures**, reproduced with these edits stashed
  (7 failed / 18 passed on baseline). Not a regression of this work; they need network or
  a stubbed catalogue and are open.
