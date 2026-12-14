# Graph & OKF Stabilization Report

**Status:** `FAIL_CLOSED_CANDIDATE_ONLY — 0 ACCEPTED V5 SEMANTIC EDGES`

## 1. Verified V5 Kùzu & FIX07 State (Unchanged)
Per `STABILIZATION_BASELINE.md` & `GRAPH_VALIDATION_PROTOCOL.md`:
- **CandidateConcept nodes:** `22,987`
- **CandidatePair nodes:** `78,828`
- **Structural `CANDIDATE_SLOT` relationships:** `945,936` (schema slots, NOT semantic assertions)
- **`PAIR_CONTEXT` / `MENTIONED_IN` relationships:** `85,125` / `36,560`
- **FIX07 ledger candidate slots:** `1,728` (`864` `STANDARD_PILOT_PENDING_QUALIFICATION`, `576` `DEFER_DIAGNOSTIC_FLAG`, `288` `DEFER_DRAFT_IDENTITY`)
- **Uncalibrated diagnostic counts:** `425/1,728` high-NLI-score slots; `59/288` CPL-thresholded `REQUIRES` slots
- **Accepted semantic edges:** **`0`** (V5 Kùzu runtime adapter remains disabled/fail-closed)

## 2. OKF v1/v2 Isolation Preserved
- Live runtime UI/health serves exclusively from isolated legacy fixture `host_inference/fixtures/okf_graph_v2_d14.json` (`631` concepts; SHA-256 `4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac`) alongside `okf_graph.json` (`9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76`).
- Zero legacy OKF edges were merged into V5 (`0/64` and `0/130` V1/V2 document references ground into V5's 80 ingested sources).

## 3. Graph Health & Qualification Controls
- `/api/research/health` returns `"graph_available": true` (for legacy runtime exploration) strictly separated from `"graph_qualified": false` (`v5_status.accepted_semantic_edges = 0`).
- `tests/evaluation/qualify_50q.py` verifies `accepted_edges > 0` before enabling Experimental Arm D (`UNAVAILABLE`).
- Next action remains Batch 2 **Decision E** (**Option E2** Stage A `300`-slot human-gold adjudication pilot per `GRAPH_VALIDATION_PROTOCOL.md`).
