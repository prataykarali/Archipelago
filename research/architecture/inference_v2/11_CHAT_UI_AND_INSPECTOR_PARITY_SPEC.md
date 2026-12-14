# 11. Chat UI and Inspector Parity Specification (Workstream C2)

- **Strict Sync Invariant:** All modified assets under `host_inference/ui/` remain byte-for-byte identical in `ui/chat/` (enforced by `test_ui_link_integrity.py` and `test_inference_v2_ui_parity.py`).
- **Day-4 Cleanliness Lock:** Preserve `window.showGraphCards = false;` in `11-populate-topology.js`, keep `inspector-tab-btn-graph` absent, keep `SEPARATE_SOURCES_PANEL_ENABLED = false`, and retain `## Source IDs` in `23-followups-export.js` (`test_day4_chat_ui_cleanliness.py`).
- **Fixes Required:**
  1. Deduplicate stacked/repeated `sqlite html 20261129` cards in `05-display-books.js` & `15-inspector.js`; render human-readable titles and collapsible **Relevant Resources** table (`Title | Page/Section | Evidence ID | Source | Corpus Tier | Eligibility`).
  2. Deterministic Shuffle in `22-welcome-suggestions.js` (handling pools of size `0`, `1`, `5`, `>5` with explicit Fisher-Yates seed support) paired with expanded 12-question verified `corpus_v4_3` pool in `candidate_corpus.py` (0 overlap with protected 50Q).
  3. Surface `18` `ingested_unmanifested_sources` in `library.py` as `UNMANIFESTED_DEV_CANDIDATE` with verified Dagstuhl DOI URLs for the 15 LIPIcs entries (`7 net`, `5 coa`, `3 os`), titles-only without invented URLs for the 3 textbooks, and `aut = 0 docs`.
  4. Label `11-populate-topology.js`, `13-render-horizontal-graph-card.js`, and `21-generate-roadmap.js` with `UNVERIFIED FIXTURE — UI NAVIGATION ONLY — 0 V5 ACCEPTED SEMANTIC EDGES`.
