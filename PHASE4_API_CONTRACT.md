# PHASE 4 API & RESPONSE CONTRACT SPECIFICATION (Part 6.1–6.2)

## 1. Unified `/api/chat` & Graph Contract Fields (Part 6.1)

| Field | Live Status After Batch 3 | Source / Contract Rule |
|---|---|---|
| `response_status` | Present (partial edge gaps noted) | `SUPPORTED` / `PARTIAL` / `CONFLICTING` / `INSUFFICIENT` / `AMBIGUOUS`; post-policy `bounded_without_passages` and `_research_run_reply()` still need normalization in follow-up batch. |
| `response_mode` | Present (`1`–`12`) | Deterministic selection via `response_policy.py`. |
| Answer prose | Streamed safely | Stream control marker injection (`[STREAM_META:*]`, `[STREAM_START]`, `[STREAM_DONE]`) now stripped from model token deltas in `answer.py:stream_chat()`. |
| Supporting passages | Present inside `citations[]` | Verified full-text excerpts under legacy `corpus_v4_3`; `evidence_export.py` field preservation remains queued for export hardening. |
| Source attribution & page provenance | Present on chat citations; `4` legacy docs mapped | `provenance.py` emits `page_number`/`pdf_page`/`printed_page`; `reader.py` now validates `/read?page=` as bounded integer. |
| `evidence_qualification_status` | **Added in Batch 3** (`answer.py`, `chat.py`) | Explicit tier (`legacy_bounded_candidate` / `fixture_bounded`), separating candidate passages from serving-eligible (`0` V5). |
| Claim-level support status | Synced in terminal `[STREAM_META]` + `stream-markers.js` | `claim_support_status`, `epistemic_state`, `math_validation_passed` now copied via explicit allowlist into `trace`. |
| `graph_contribution` | **Added in Batch 3** (`answer.py`, `chat.py`) | Reports `graph_used: False`, `accepted_semantic_edges: 0`, `hops`. |
| `graph_validation_state` | **Added in Batch 3** across `/api/chat`, `/api/graph/hubs`, `/api/research/graph/full`, `/api/graph/page`, `/api/graph/subgraph` | Every graph edge stamps `validation_state: "candidate_unreviewed"`, `human_verified: false`; responses carry `graph_qualified: false`, `accepted_semantic_edges: 0`. |
| `limitations` | **Added in Batch 3** (`answer.py`, `chat.py`) | Explicit list noting `0` serving-eligible V5 passages and `0` accepted semantic edges. |
| `abstention_rationale` | **Added in Batch 3** (`answer.py`, `chat.py`) | Mapped from `decision.rationale` when abstaining or ambiguous (`8, 11, 12`). |

## 2. Backend Gate Gaps Remaining Open (Disclosed Honestly)

Per our Goldfish codebase audit, the following deeper engine refactors remain **OPEN / BLOCKED FOR OWNER APPROVAL** (not mutated automatically in Batch 3 so we do not destabilize existing unit contracts without a dedicated integration cycle):
- `select_catalog_passages()` (`evidence_selection.py:973–992`) only instantiates `UnifiedSafetyFilterChain` when `ARCHIPELAGO_FIX01H_MANIFEST` is set and omits `SuppressionOverlay` / FIX02B IDs; `select_evidence_citations()` (`answer.py:276,485`) and `Catalog.reply()` (`library_index.py:635–761`) still bypass `UnifiedSafetyFilterChain`. In the current bounded runtime, isolation holds because chat serves `corpus_v4_3` (`7` bounded docs) and V5 has `0` serving-eligible passages, **but** V5 passage activation **must** wire `UnifiedSafetyFilterChain` unconditionally across all 3 paths first.
- `verify_path_evidence()` (`multi_hop.py:47–87`) sets `"edge_verified"` when endpoints have `doc_id` sources rather than gating on `accepted_semantic_edges > 0`; `graph_used` / `graph_qualified` remain `False` at the response contract level until Track A finishes.
- `/api/catalog/all` still stamps V5 PDFs with `AVAILABLE_FULL_TEXT_PASSAGE` (`library.py:835–840`) without per-row `serving_eligible: false`; chat cache keys (`chat.py:456–489`) do not hash `policy_version` or suppression digests.
