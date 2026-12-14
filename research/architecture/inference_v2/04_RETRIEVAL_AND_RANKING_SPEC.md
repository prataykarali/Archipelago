# 04. Retrieval and Ranking Specification (`I2-I3`)

## Diagnosed Baseline Faults
1. **Score Inflation (`max_sc` +20.0 heuristic):** Legacy scoring added `+20.0` bonuses on weak filename/domain substring matches, causing `"learned indexes"` queries to return `sqlite.html` docs above relevant concept matches.
2. **Missing Modifier-Head Preservation:** Multi-word technical noun phrases (e.g., `"learned indexes"`, `"worst-case optimal"`, `"page table"`) were decomposed into unigram bags where generic headwords (`indexes`) dominated domain modifiers (`learned`).
3. **Silent Retrieval Failure Masking:** Exceptions in `research_chat.py` / `library_index.py` returned `[]`, conflating backend/I-O failures with genuine `INSUFFICIENT` corpus coverage.

## Target Behavior (`host_inference/engine/stages/retrieve.py` + `evidence_selection.py`)
- Bounded lexical + RRF normalization onto `[0.0, 1.0]` without uncalibrated `+20.0` filename overrides.
- Explicit modifier-head bigram/phrase weighting and exact-phrase rescue checks inside `interpret_plan.py` & `retrieve.py`.
- Distinct `RetrievalOutcome(ok=False, error_code=..., passages=[])` propagation into `RETRIEVAL_ERROR`.
- Clean title/offset/URL extraction via `provenance.py`, `v4_citations.py`, `source_resolution.py`, `_graph_citations.py` avoiding raw `sqlite html 20261129` clobbering.
