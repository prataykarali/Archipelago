# PHASE 4 FRONTEND DATA LINEAGE REPORT (Part 6.3)

## 1. UI Fixes Applied in Batch 3

1. **Protected 50Q `Q45` UI Leak Removed (`22-welcome-suggestions.js:14` + `ui/chat/` mirror):** Replaced `FALLBACK_SUGGESTED_QUESTIONS[5]` verbatim overlap with a non-overlapping SQLite/WAL starter prompt (`validate-handover` confirmed `0` leaks).
2. **Stream Marker Injection & DOM XSS Hardened:** `stream-markers.js` (+ mirror) replaced `Object.assign(window._lastChatMetadata, terminalMeta)` with an explicit telemetry allowlist; `15-inspector.js:107` (+ mirror) wrapped `${page}` in `_escHTML(page)`.
3. **`Deisenroth` Misclassification Fixed (`04-start-new-chat.js:209` + mirror):** Removed `'deisenroth'` from `libraryKeywords` so the open-access textbook is no longer typed as Pearson.
4. **`library.html` DOM Escaping & Fabricated TOC Removal:** Wrapped dynamic `innerHTML` templates (`renderHoldingsTable`, `renderJournals`, `renderSubjCounts`, `renderSubjTitles`, `loadJobs`, `tocItems`) with `_esc()`, and replaced the fabricated 4-chapter placeholder TOC (`p. 1, 45, 92, 148`) when `b.toc` is missing with `"Table of contents metadata is not indexed for this resource."`.

## 2. Items Explicitly Deferred / Gated (Not Changed Yet)

- **Hard-coded 6 Inspector Domain Chips (`chat-operations.html:138–145`) & `DOM_SECTIONS` (`04-start-new-chat.js`):** Converting these dynamically to include empty `cmp`/`aut`/`sec` + isolated `distributed_systems` remains **gated on Owner Decision B**.
- **Remaining Open UI Notices:** `academic_graph.html` and `research.html` (blocked from static access via `static.py:44`, yet containing `"Channel A · Campus"` / UEM copy and missing `"0 accepted semantic edges"` banners) + `13-render-horizontal-graph-card.js` / `11-populate-topology.js` unreviewed-candidate badges are logged for the authorized frontend deployment batch after human-testing handover review.
