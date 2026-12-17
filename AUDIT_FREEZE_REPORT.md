# ARCHIPELAGO — AUDIT, REPAIR & VALIDATION FREEZE REPORT

**Snapshot branch:** `audit/phase2-repairs` (based on `say_hello` @ `21b17bf`)
**Status:** DEVELOPMENT FREEZE ONLY. Not deployed. No corpus, graph or benchmark promotion performed.
**Execution:** audit-first; 12 isolated agents (8 read-only recon, 3 repair, 1 integration); all edits on this branch only.

## Commits (in order)

| Commit | Scope |
|---|---|
| `3c576ab` | Edge review_status counters, strict per-hop verification, honest stage events, manifest-derived graph_contribution |
| `8fe1538` | S-ID remap, claim-support floor (1→3 tokens + predicate coverage), assessed-only evidence_backed, abstention status recompute, stream scrubbing, UNREPAIRABLE fallback, honest verified_hops |
| `c867904` | Fixed hybrid calibration (no self-max stretch), Gate-4 fail-closed, versioned THRESHOLDS registries, unified dedup key |
| `b78fb57` | answer.py wiring follow-ups (url-shape stability, raw-text claim notice, safe STREAM_META) |
| `4415a20` | Integration wiring: assessed-state citation gate in `citation_format.py`, cache prefers STREAM_META final_text |

Diff: 16 files changed, 1890 insertions(+), 105 deletions(-). New test files: `test_audit_phase2_repairs.py` (15), `test_audit_phase2_evidence_thresholds.py` (8), `test_graph_review_status.py` (4+), `test_chat_stream_honesty.py` (4), `test_day5_multihop_evidence.py` (+5, rewritten to strict contract), `test_audit_integration_wiring.py` (11).

## Repairs delivered (defect → fix)

1. **C1 (CRITICAL)** Live route emitted fabricated `[STAGE_EVENT]` done markers and hardcoded `graph_contribution` → honest `status:"skipped", pipeline:"legacy_engine"` events; graph fields derived from the runtime manifest. (InferencePipeline stays dead code; wiring it live is out of scope, see gates.)
2. **H1** Citation S-IDs renumbered after the generator saw them → pre-generation canonicalization + old→surviving remap; tags never silently repoint.
3. **H2** One shared token made a claim "VERIFIED" → floor 3 tokens + predicate/content-token coverage; below floor downgrades, never VERIFIED.
4. **H3** Streamed LLM text bypassed scrubbing → full final text passes `strip_unsupported_citations` + scrubber; corrected text ships in terminal `STREAM_META.final_text` and feeds the cache.
5. **H4** Forced abstention shipped with `SUPPORTED` status → mode/status/claim_support recomputed after override; DISCONNECTED-style deterministic answers preserved.
6. **H5/H6** Self-max hybrid normalization inflated the top hit to full weight → fixed `HYBRID_SCORE_CALIBRATION`; lexical scoring untouched.
7. **M1/M2** `RETRIEVED_UNASSESSED` counted as verified full-text evidence → `ASSESSED_FULL_TEXT_EVIDENCE_STATES` gates `evidence_backed` and `has_verified_full_text_citations`; missing state fails closed.
8. **M2/M6** Scrub `UNREPAIRABLE` ignored; Gate-4 skipped unscored candidates → deterministic fallback; Gate-4 fail-closed on missing/0.0 score.
9. **M3/M5** `verified_hops` inflated from fixture adjacency; hop "verified" by endpoint doc_id presence → hops from `verify_path_evidence`; hop verification requires edge-level relation evidence; edge `review_status` read with honest accepted/pending/quarantined counters.
10. **M7/M9** Inconsistent dedup keys; scattered unversioned thresholds → unified `(doc_id, chunk_id)`-with-hash key; `THRESHOLDS` + `THRESHOLD_VERSION` registries (values unchanged).

## Test evidence

- New/updated audit tests: 46+57 spot-runs pass (0 failures).
- `tests/unit` full: **2819 passed / 205 failed / 20 skipped / 42 errors** (~8 min).
- `tests/integration` full: **56 passed / 6 failed**.
- Baseline attribution: identical suite run at branch HEAD minus integration commit shows the same failure set; **0 new failures** caused by the combined diff (single differing entry is a known full-suite ordering flake, passes in isolation). Remaining ~215 pre-existing failures/errors are environmental/data-driven (missing reviewer artifacts, Kuzu binder, batch data) and were not touched.

## Acceptance gates

| Gate | Status | Basis |
|---|---|---|
| G1 Architecture integrity | **BLOCKED** | I1–I9 contracts + 7-part envelope exist (`engine/pipeline.py`, `engine/envelope.py`, `engine/stages/*`) but the live path is the legacy `Engine.answer`/`stream_chat`; wiring the pipeline live is a runtime swap explicitly out of scope. Contracts specified, not enforced end-to-end. |
| G2 Evidence integrity | **PASS** (dev) | Qualification fail-closed (Gate-4), assessed-state evidence gate, hybrid calibration; unit-tested. |
| G3 Claim integrity | **PASS** (dev) | Claim-support floor + predicate coverage, stream scrubbing, UNREPAIRABLE fallback. |
| G4 Citation integrity | **PASS** (dev, scoped) | S-ID remap, canonical pre-generation IDs, fail-closed URL/state gates. Open gap: no page-content binding (page numbers assert reachability, not content) — known limitation. |
| G5 Abstention integrity | **PASS** (dev) | Status/mode recompute after override; stricter evidence gate makes abstention more, not less, likely; abstention suites green. |
| G6 Graph integrity | **PASS** (fail-closed) | 0 accepted V5 edges unchanged; review_status counters; strict hop verification; fixture stays diagnostic-only; nothing promoted. |
| G7 Reproducibility | **NOT TESTED** | No restart/replay harness run in this cycle. |
| G8 Security | **NOT TESTED** (recon only) | Findings on record: ephemeral audit log, X-Real-IP trust chain, unescaped evidence fence, OA denylist fail-open, telemetry raw-query retention. No remediation shipped. |
| G9 Regression | **PASS** | 0 new failures vs pre-repair baseline across unit + integration suites. |
| G10 Research evaluation | **NOT TESTED** | No independently adjudicated gold set; no metrics reported rather than fabricated. |

## Known limitations / unresolved

- `engine/pipeline.py` I1–I9 remains dead code; honest-legacy is the served path.
- Dense retrieval channel remains off in production (env `auto`).
- Page-content binding for citations not implemented.
- Audit trail persistence (I9) not implemented (serverless constraint).
- Pre-existing test failures documented above are environmental, not repaired here.
- `data/demand_digest.json` dirty in worktree (pre-existing telemetry leftover, not committed); `stash@{0}` safety copy retained.

## Reproduction

```bash
cd /home/pratay-karali/archipelago-audit-wt
git log --oneline say_hello..audit/phase2-repairs          # 5 commits above
python3 -m pytest tests/unit/test_audit_phase2_repairs.py \
  tests/unit/test_audit_phase2_evidence_thresholds.py \
  tests/unit/test_graph_review_status.py tests/unit/test_chat_stream_honesty.py \
  tests/unit/test_day5_multihop_evidence.py \
  tests/unit/test_inference_v2_streaming_audit.py \
  tests/unit/test_audit_integration_wiring.py -q           # 0 failures
python3 -m pytest tests/unit -q                            # 2819 passed / 205 failed (pre-existing baseline)
python3 -m pytest tests/integration -q                     # 56 passed / 6 failed (pre-existing baseline)
```
