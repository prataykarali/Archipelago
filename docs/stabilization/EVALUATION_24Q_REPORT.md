# Evaluation Report — Fresh 24-Query Gap-Filling Diagnostic (`DIAG24`)

**Suite File:** `tests/evaluation/diagnostic_24q.yaml` (`version: 1.0.0-frozen`, SHA-256 `c796d8f450c62e0fadccb63e99a8e457abc58434ccaab0f215f722335e51b4ae`)  
**Run Receipt:** `docs/stabilization/runs/run_24q_local_20261214T003828Z.json`  
**Role:** Non-inferential engineering & edge-case coverage check (zero-staged domains, absent canonical domains, `Distributed Systems` candidate domain, `UNKNOWN` domain boundary, unsupported claims, ambiguity, conflict, partial evidence, relationship direction, empty evidence, lexical traps, citation integrity).

## Measured Local Results (`hostapp.create_app()`)
- **HTTP 200 Completion Rate:** **`24/24`** (`0` errors / timeouts)
- **Observed `response_status` Distribution:**
  - `SUPPORTED`: `9`
  - `INSUFFICIENT`: `12`
  - `PARTIAL`: `3`
  - `CONFLICTING`: `0` (aligns with mode `10` not observed live)
  - `AMBIGUOUS`: `0` (diagnostic `expected_status: AMBIGUOUS` queries resolved into `SUPPORTED`/`INSUFFICIENT`/`PARTIAL` instead of clarification triggers — flagged for signal tuning in `INFERENCE_STABILIZATION_REPORT.md`)
- Note that zero-staged / absent-domain queries answered via the isolated `631`-concept fixture in local mode return fixture-derived citations where fixture overlaps exist (`DIAG24-01` returned `SUPPORTED`), reinforcing why `research/health` keeps `evidence_eligible: false` until V5 passages are qualified.
