# Inference Pipeline Stabilization Report

**Status:** `STABILIZED_WITH_KNOWN_DIAGNOSTIC_LIMITATIONS`

## 1. Fixes Implemented (`9e76f16`)
1. **Machine-Readable `response_status` (`host_inference/engine/answer.py:693-708`):**
   - Policy decisions in `answer.py` now populate `payload["response_status"]` and `payload["trace"]["response_status"]` deterministically from `decision.mode`:
     - Modes `8` (`QUALIFIED_EXPLORATION`) and `11` (`ABSTENTION`) -> `INSUFFICIENT`
     - Mode `9` (`PARTIAL_SUPPORT`) -> `PARTIAL`
     - Mode `10` (`CONFLICT`) -> `CONFLICTING`
     - Mode `12` (`CLARIFICATION`) -> `AMBIGUOUS`
     - Remaining verified modes -> `SUPPORTED`
2. **Closed-World Scrubber Tag Stripping (`host_inference/engine/response_scrubber.py:103-118`, `answer.py:684-691`):**
   - `scrub()` now removes inline `[S#:...]` / `[P#]` tags belonging to dropped citations (`SCRUB-01`), and `answer.py` filters dropped `doc_id`s from `payload["citations"]` so response prose and citation rails stay synchronized.
3. **Citation Escaping & Regex Alignment (`archipelago/inference/citations/part03_render.py:113-116`, `host_inference/engine/citations.py:34`):**
   - Bracket characters in document titles are escaped (`[` -> `(`, `]` -> `)`) before citation formatting (`CITE-01`), and `_CITATION_TAG_RE` matches extended `[S#: Title, p.N]` tags safely.
4. **Stream Split-Chunk Buffering & Explicit Error Marker (`host_inference/hostapp/routes/chat.py:753-910`):**
   - `cite_tail` buffers unclosed trailing `[...` segments (up to 64 chars) across stream chunks so `[S12]` tags split at packet boundaries are validated whole before emission, then flushed prior to `[STREAM_META:` and at EOF.
   - Stream exceptions yield `[STREAM_INCOMPLETE:internal_error]` before `\n[STREAM_DONE]\n` so clients never receive a misleading clean completion.

## 2. Verified Live Policy Coverage & Residual Gaps
- **Live Day-6 `36Q` (`docs/stabilization/runs/run_36q_local_20261214T002514Z.json`):** `36/36` HTTP 200; **`10/12` distinct modes observed live** (`[1, 2, 3, 4, 6, 7, 8, 9, 11, 12]`). Modes **5** (`CROSS_DOCUMENT`) and **10** (`CONFLICT`) were NOT observed live.
- **Residual Gap Flagged by Goldfish Codebase Auditor:** In `host_inference/engine/answer.py` (`stream_chat` lines ~767-773), the `bounded_without_passages` override rewrites `grounded_text` to an abstention message when runtime passages are absent without overriding `payload["response_status"]`/`response_mode` computed earlier by `prepare()`. Marked for follow-up in `REMAINING_BLOCKERS.md`.
- **Stream Marker Note:** `[STREAM_META:` detection in `chat.py:809` still assumes `[STREAM_META:` is yielded in a single chunk rather than split across `cite_tail`.
