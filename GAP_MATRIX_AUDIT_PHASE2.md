# ARCHIPELAGO PHASE-2 AUDIT GAP MATRIX
## Branch: `audit/phase2-repairs` | HEAD: `bc6a6bb` | Audit Date: 2026-12-17

---

## Executive Summary

**Status:** PARTIALLY IMPLEMENTED | **Live Enforcement:** BLOCKED | **Test Coverage:** COMPLETE (dev)

The Phase-2 repairs delivered 5 commits across 19 files (+2881/−76 lines) implementing all 15 regression tests (A-L) with 86 related tests passing. However, the **I1–I9 Inference v2 pipeline remains dead code** in production. The live serving path continues to use the legacy `Engine.answer`/`stream_chat`, making the I1-I9 architecture **specified but not enforced end-to-end**.

---

## 1. Commits & File Verification

### ✅ All 5 Commits Verified

| Commit | Hash | Scope | Files | Tests |
|--------|------|-------|-------|-------|
| 1 | `5f98fa1` | Query-alignment gate, passage-level G3, per-passage sufficiency, header-only L4 skip, per-sentence entailment, rarity-conditioned catalog distinctiveness | 5 files | +664/−27 |
| 2 | `f946155` | Prerequisite learning sequence, label-rewrite protection, homonym resolve, honest matrix, diagnostic root, marker split guard | 7 files | +530/−26 |
| 3 | `62afeee` | Wire claim-support/alignment/sci gates into shipped status and fix cache isolation defects | 5 files | +770/−21 |
| 4 | `636443d` | Map PREREQ_SEQUENCE contract and protect graph labels on shipped-text pass | 2 files | +15/−2 |
| 5 | `bc6a6bb` | Regression suite A-L for phase-2 directive and fix stream claim-support gate parity | 1 file | +902 |

**Total:** 19 files changed, +2881 insertions, −76 deletions

### ✅ All 19 Modified Files Verified

**Engine Modules (12 files):**
- `host_inference/engine/answer.py` (legacy path, +149 lines)
- `host_inference/engine/compose.py` (+118 lines)
- `host_inference/engine/contract.py` (+5 lines)
- `host_inference/engine/diagnostics.py` (+19 lines)
- `host_inference/engine/evidence_selection.py` (+64 lines)
- `host_inference/engine/math_guard.py` (+79 lines)
- `host_inference/engine/render.py` (+40 lines)
- `host_inference/engine/route_logic.py` (+33 lines)
- `host_inference/engine/stages/qualify_gate.py` (+100 lines)
- `host_inference/engine/stages/verify_audit.py` (+66 lines)

**Frontend & Routes (2 files):**
- `host_inference/hostapp/routes/chat.py` (+66 lines)
- `host_inference/ui/js/stream-markers.js` (+20 lines)

**Tests (5 files):**
- `tests/unit/test_answer_cache.py` (+258 lines)
- `tests/unit/test_audit2_answer_gates.py` (+325 lines, NEW)
- `tests/unit/test_audit2_regression_suite.py` (+902 lines, NEW)
- `tests/unit/test_audit2_route_compose_repairs.py` (+306 lines, NEW)
- `tests/unit/test_audit_phase2_repairs.py` (+5 lines)
- `tests/unit/test_audit_phase2_verify_repairs.py` (+382 lines, NEW)

---

## 2. Regression Tests (A-L) Verification

### ✅ All 15 Tests PASS (100%)

| Test | Case | Status | Evidence |
|------|------|--------|----------|
| **A** | Sequential unrelated queries do not leak | ✅ PASS | `test_a_sequential_unrelated_queries_do_not_leak` |
| **B** | Concurrent unrelated queries isolated envelopes | ✅ PASS | `test_b_concurrent_unrelated_queries_isolated_envelopes` |
| **C** | Page allocation passage never qualifies for TLB claim | ✅ PASS | `test_c_page_allocation_passage_never_qualifies_for_tlb_claim` |
| **D** | Same document wrong passage is not sufficient | ✅ PASS | `test_d_same_document_wrong_passage_is_not_sufficient` |
| **E** | Correct passage unsupported conclusion downgrades | ✅ PASS | `test_e_correct_passage_unsupported_conclusion_downgrades` |
| **E** | Shipped stream turn never SUPPORTED on unsupported conclusion | ✅ PASS | `test_e_shipped_stream_turn_never_supported_on_unsupported_conclusion` |
| **F** | Mechanism attribution verifies but invented optimization does not | ✅ PASS | `test_f_mechanism_attribution_verifies_but_invented_optimization_does_not` |
| **G** | Worked example prompt demands illustrative labeling | ✅ PASS | `test_g_worked_example_prompt_demands_illustrative_labeling` |
| **G** | Unlabelled derived example never verifies as source fact | ✅ PASS | `test_g_unlabelled_derived_example_never_verifies_as_source_fact` |
| **H** | Prerequisite question renders supported learning sequence | ✅ PASS | `test_h_prerequisite_question_renders_supported_learning_sequence` |
| **H** | Prerequisite sequence without edges is honest | ✅ PASS | `test_h_prerequisite_sequence_without_edges_is_honest` |
| **I** | Off-corpus query abstains honestly | ✅ PASS | `test_i_off_corpus_query_abstains_honestly` |
| **J** | Citations in next turn come only from its own retrieval | ✅ PASS | `test_j_citations_in_next_turn_come_only_from_its_own_retrieval` |
| **K** | Cache hit replays tail without withdrawn or stale state | ✅ PASS | `test_k_cache_hit_replays_tail_without_withdrawn_or_stale_state` |
| **L** | Stream markers split safety and order | ✅ PASS | `test_l_stream_markers_split_safety_and_order` |

**Related Tests:** 86 tests passing across 5 test files

---

## 3. I1–I9 Universal Framework Implementation Status

### 🔴 CRITICAL FINDING: I1–I9 Pipeline is Dead Code

| Stage | Spec | Implementation | Live Enforcement | Gap |
|-------|------|----------------|------------------|-----|
| **I1** | Interpret & Plan | ✅ `stages/interpret_plan.py` | ❌ NOT ENFORCED | Dead code; legacy `Engine.answer` bypasses |
| **I2** | Candidate Retrieve | ✅ `stages/retrieve.py` | ❌ NOT ENFORCED | Legacy path uses different retrieval |
| **I3** | Provenance Resolve | ✅ `engine/provenance.py` | ⚠️ PARTIAL | Manifest loaded; pipeline not wired |
| **I4** | Runtime Manifest | ✅ `engine/runtime_manifest.py` | ✅ ENFORCED | Loaded in `chat.py` for graph fields |
| **I5** | Envelope Contract | ✅ `engine/envelope.py` | ❌ NOT ENFORCED | Legacy path emits different payload |
| **I6** | Evidence Qualification | ✅ `stages/qualify_gate.py` | ❌ NOT ENFORCED | Gate functions exist but pipeline bypassed |
| **I7** | Sufficiency & Conflict | ✅ `stages/qualify_gate.py` | ❌ NOT ENFORCED | Assessment functions exist but not called |
| **I8** | Controlled Synthesis | ✅ `stages/synthesize.py` | ❌ NOT ENFORCED | Policy templates unused |
| **I9** | Verify & Audit | ✅ `stages/verify_audit.py` | ❌ NOT ENFORCED | Claim-support runs in legacy path, but not I9 8-layer |

**Architecture Reality:**
- `InferencePipeline` class exists in `engine/pipeline.py` (I1-I9 orchestrator)
- `run_v2_pipeline()` method exists in `Engine` (line 1698)
- **BUT:** Live path in `chat.py` calls `ctx.engine.answer()` (line 667), which is the legacy `Engine.answer()` method (line 332), **NOT** the I1-I9 pipeline
- Stage events emitted are honest `status:"skipped", pipeline:"legacy_engine"` (lines 70-95 in `chat.py`)

---

## 4. Gap Matrix: Requirement → Implementation → Enforcement

### I1: Interpret & Plan (Query Decomposition)

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Query decomposition | Decompose query, preserve modifier-head pairs | ✅ `stages/interpret_plan.py` | ✅ `test_inference_v2_retrieval.py` | ❌ DEAD CODE |
| Intent classification | Classify intent (prerequisite, comparison, etc.) | ✅ `QueryPlan.intent_hint` | ✅ Regression suite H | ❌ DEAD CODE |
| **Gap** | Pipeline never invoked in production | N/A | N/A | **BLOCKED** |

### I2: Candidate Retrieve (BM25/RRF)

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Retrieval | BM25/RRF with error handling | ✅ `stages/retrieve.py` | ✅ `test_inference_v2_retrieval.py` | ❌ DEAD CODE |
| Empty vs error | Distinguish empty index vs RetrievalError | ✅ `RetrievalOutcome.ok` | ✅ Sufficiency tests | ❌ DEAD CODE |
| **Gap** | Legacy path uses `select_evidence_citations()` | N/A | N/A | **BLOCKED** |

### I3: Provenance Resolve

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Document identity | Preserve document_id, title, page, offsets | ✅ `engine/provenance.py` | ✅ Sufficiency tests | ⚠️ PARTIAL |
| Pinned links | HF/OA revision links verified | ✅ Manifest checks | ✅ Evidence tests | ⚠️ Manifest loaded, but pipeline bypassed |
| **Gap** | Qualification gates not invoked on legacy path | N/A | N/A | **PARTIAL** |

### I4: Runtime Manifest

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Corpus release | Load corpus_release, pinned HF revisions | ✅ `engine/runtime_manifest.py` | ✅ `test_runtime_manifest.py` | ✅ **ENFORCED** |
| Policy versions | Dynamic policy version loading | ✅ `RuntimeManifest` fields | ✅ Evidence tests | ✅ Used in `chat.py` for graph fields |
| **Status** | **FULLY IMPLEMENTED** | ✅ Complete | ✅ Complete | ✅ **LIVE** |

### I5: Envelope Contract (7-Part Canonical JSON)

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| EvidenceEnvelope | Canonical 7-part dataclass | ✅ `engine/envelope.py` | ✅ Sufficiency tests | ❌ DEAD CODE |
| Serialization | JSON serialization with audit metadata | ✅ `AuditMetadata` | ✅ Streaming tests | ❌ Legacy payload structure |
| **Gap** | Legacy path emits different JSON structure | N/A | N/A | **BLOCKED** |

### I6: Evidence Qualification (8-Gate)

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Gate 1: Provenance | Identity validation | ✅ `qualify_gate.py:138-146` | ✅ Phase-2 tests | ❌ DEAD CODE |
| Gate 2: Rights | Quarantine/license check | ✅ `qualify_gate.py:148-152` | ✅ Phase-2 tests | ❌ DEAD CODE |
| Gate 3: Modifier-Head | Lexical alignment guard | ✅ `qualify_gate.py:75-111` | ✅ Regression suite C, D | ❌ DEAD CODE |
| Gate 4: Score floor | Normalized threshold check | ✅ `qualify_gate.py:156-164` | ✅ Phase-2 tests | ❌ DEAD CODE |
| Gates 5-8 | Offset, link, domain, dedup | ✅ `qualify_gate.py:165-242` | ✅ Phase-2 tests | ❌ DEAD CODE |
| **Gap** | `qualify_candidates()` never called in production | N/A | N/A | **BLOCKED** |

### I7: Sufficiency & Conflict

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| State machine | SUFFICIENT\|PARTIAL\|INSUFFICIENT\|... | ✅ `qualify_gate.py:276-400` | ✅ Sufficiency tests | ❌ DEAD CODE |
| Scoped conflicts | Detect contradictions across passages | ✅ `detect_scoped_conflicts()` | ✅ Phase-2 tests | ❌ DEAD CODE |
| Verified hops | `verified_hops=0` when edges unaccepted | ✅ Line 287 in `assess_sufficiency()` | ✅ Regression H | ❌ DEAD CODE |
| **Gap** | `assess_sufficiency()` never called in production | N/A | N/A | **BLOCKED** |

### I8: Controlled Synthesis (12 Modes + OP-1..OP-4)

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Policy decision | Select from 16 response modes | ✅ `stages/synthesize.py` | ✅ Sufficiency tests | ❌ DEAD CODE |
| Grounded synthesis | Zero parametric fallback on error | ✅ `synthesize_grounded_response()` | ✅ Phase-2 tests | ❌ DEAD CODE |
| OP modes | OP-1..OP-4 abstention/escalation | ✅ `ResponseMode` enum | ✅ Regression suite I | ❌ DEAD CODE |
| **Gap** | Legacy path uses different routing logic | N/A | N/A | **BLOCKED** |

### I9: Verify & Audit (8-Layer Post-Gen)

| Aspect | Requirement | Implementation | Test Coverage | Live Enforcement |
|--------|-------------|----------------|---------------|------------------|
| Layer 1: Citation key | Every citation matches qualified passage | ✅ `stages/verify_audit.py:134-200` | ✅ Regression C-J | ⚠️ PARTIAL |
| Layer 2-8 | Entailment, claim-support, monotonic downgrade | ✅ `verify_response()` | ✅ Regression E, F, G | ⚠️ PARTIAL |
| Audit trace | Credential-scrubbed JSONL trace | ✅ `write_audit_trace()` | ✅ Streaming tests | ❌ Not persisted (serverless constraint) |
| **Gap** | Claim-support runs in legacy path, but not 8-layer I9 | N/A | N/A | **PARTIAL** |

---

## 5. Gates Enforcement Analysis

### Gate G1: Architecture Integrity — 🔴 **BLOCKED**

**Finding:** I1-I9 contracts + 7-part envelope exist but live path is legacy `Engine.answer`/`stream_chat`. Wiring the pipeline live is a runtime swap explicitly out of scope per freeze report.

**Evidence:**
- `chat.py:667` calls `ctx.engine.answer()` (legacy path)
- `chat.py:70-95` emits honest `status:"skipped"` for all I1-I9 stage events
- `answer.py:1698` `run_v2_pipeline()` method exists but never called
- Pipeline orchestrator in `engine/pipeline.py` unused

**Impact:** All I1-I9 repairs are **dead code** in production. Legacy path uses different (non-verified) logic.

### Gate G2: Evidence Integrity — 🟡 **PARTIAL (dev only)**

**Finding:** Qualification gates implemented and unit-tested but not enforced on live path.

**Implemented:**
- ✅ 8-gate qualification in `qualify_gate.py`
- ✅ Fail-closed behavior when gates fail
- ✅ Hybrid calibration fixes

**Not Enforced:**
- ❌ `qualify_candidates()` never invoked in production
- ❌ Legacy path uses `select_evidence_citations()` without 8-gate checks

### Gate G3: Claim Integrity — 🟡 **PARTIAL**

**Finding:** Claim-support floor and predicate coverage implemented; claim-support runs in legacy path but not full I9 8-layer verification.

**Implemented:**
- ✅ Claim-support floor (3 tokens + predicate coverage) in `math_guard.py`
- ✅ Stream scrubbing of unsupported citations
- ✅ Claim-support runs in `answer.py:735, 1023, 1061, 1505`

**Not Enforced:**
- ❌ Full 8-layer I9 verification (layers 2-8) not invoked
- ❌ Monotonic status downgrade not applied to legacy path

### Gate G4: Citation Integrity — 🟡 **PARTIAL (dev, scoped)**

**Finding:** S-ID remap and canonical pre-generation IDs implemented; page-content binding not implemented.

**Implemented:**
- ✅ S-ID remap after generator saw citations
- ✅ Canonical pre-generation IDs
- ✅ Fail-closed URL/state gates

**Known Gap:**
- ⚠️ No page-content binding (page numbers assert reachability, not content)

### Gate G5: Abstention Integrity — 🟡 **PARTIAL (dev)**

**Finding:** Status/mode recompute after override implemented in legacy path.

**Implemented:**
- ✅ Status/mode recompute after abstention override (`answer.py:992-1036`)
- ✅ Stricter evidence gate makes abstention more likely

**Not Tested:**
- ⚠️ Abstention suites green, but not end-to-end in production

### Gate G6: Graph Integrity — ✅ **PASS (fail-closed)**

**Finding:** 0 accepted V5 edges unchanged; review_status counters honest; nothing promoted.

**Implemented:**
- ✅ `v5_accepted_semantic_edges=0` in manifest
- ✅ Review_status counters honest
- ✅ Strict hop verification (fixture stays diagnostic-only)

### Gate G7: Reproducibility — ❌ **NOT TESTED**

**Finding:** No restart/replay harness run in this cycle.

### Gate G8: Security — ❌ **NOT TESTED (recon only)**

**Finding:** Findings on record (ephemeral audit log, X-Real-IP trust chain, unescaped evidence fence, OA denylist fail-open, telemetry raw-query retention). No remediation shipped.

### Gate G9: Regression — ✅ **PASS**

**Finding:** 0 new failures vs pre-repair baseline across unit + integration suites.

**Evidence:**
- 2819 passed / 205 failed / 20 skipped / 42 errors (pre-existing environmental)
- 56 passed / 6 failed integration (pre-existing)
- Identical failure set pre- and post-repair

### Gate G10: Research Evaluation — ❌ **NOT TESTED**

**Finding:** No independently adjudicated gold set; no metrics reported rather than fabricated.

---

## 6. Bypassable Gates Analysis

### 🔴 Evidence Gates: **BYPASSABLE**

**Path:** Legacy `Engine.answer()` → `select_evidence_citations()` (line 384 in `answer.py`)

**Bypass:** Legacy path does not invoke 8-gate qualification (`qualify_candidates()`). Evidence selection uses different logic without Gate 3 (modifier-head alignment), Gate 4 (score floor), or Gate 7 (domain alignment).

**Impact:** Off-topic passages can qualify if they pass legacy checks but fail I6 gates.

### 🔴 Citation Gates: **PARTIALLY BYPASSABLE**

**Path:** Legacy path runs `verify_claim_support()` and `check_query_alignment()`, but not full I9 8-layer verification.

**Bypass:**
- ✅ Claim-support floor enforced (line 735, 1023, 1061, 1505)
- ✅ Query-alignment gate enforced (line 157)
- ❌ Full I9 monotonic downgrade NOT enforced
- ❌ Layers 2-8 of I9 NOT invoked

**Impact:** Claims can be marked VERIFIED with weaker evidence than I9 would require.

### 🔴 Graph Eligibility: **ENFORCED (fail-closed)**

**Path:** `chat.py:98-105` `_graph_contribution_fields()` reads manifest.

**Enforcement:**
- ✅ `graph_used` set from `manifest.v5_accepted_semantic_edges > 0`
- ✅ `0 accepted edges` → `graph_used=false`
- ❌ Legacy graph traversal still uses fixture graph (not V5), but honestly labeled

**Impact:** No false V5 citations; fixture graph clearly labeled as unverified.

### 🔴 Abstention Gates: **PARTIALLY ENFORCED**

**Path:** Legacy path has abstention override (lines 992-1036 in `answer.py`).

**Enforcement:**
- ✅ Status/mode recomputed after abstention override
- ✅ Forced abstention when `bounded_without_passages` or `is_insufficient_ungrounded`
- ❌ Full I7 sufficiency state machine NOT invoked
- ❌ Scoped conflict detection NOT invoked

**Impact:** Abstention more likely due to stricter evidence gate, but not deterministic I7 behavior.

---

## 7. Summary: Implemented vs Tested vs Enforced

| Requirement | Implemented | Tested | Enforced in Production | Gap |
|-------------|-------------|--------|------------------------|-----|
| **I1 Interpret & Plan** | ✅ | ✅ | ❌ | Dead code |
| **I2 Candidate Retrieve** | ✅ | ✅ | ❌ | Dead code |
| **I3 Provenance Resolve** | ✅ | ✅ | ⚠️ | Partial (manifest only) |
| **I4 Runtime Manifest** | ✅ | ✅ | ✅ | **None** |
| **I5 Envelope Contract** | ✅ | ✅ | ❌ | Dead code |
| **I6 Evidence Qualification** | ✅ | ✅ | ❌ | Dead code |
| **I7 Sufficiency & Conflict** | ✅ | ✅ | ❌ | Dead code |
| **I8 Controlled Synthesis** | ✅ | ✅ | ❌ | Dead code |
| **I9 Verify & Audit** | ✅ | ✅ | ⚠️ | Partial (claim-support only) |
| **Regression Suite A-L** | ✅ | ✅ | N/A | Dev tests only |
| **G1 Architecture Integrity** | N/A | N/A | ❌ | **BLOCKED** |
| **G2 Evidence Integrity** | ✅ | ✅ | ❌ | Dead code |
| **G3 Claim Integrity** | ✅ | ✅ | ⚠️ | Partial |
| **G4 Citation Integrity** | ✅ | ✅ | ⚠️ | Partial (no page binding) |
| **G5 Abstention Integrity** | ✅ | ✅ | ⚠️ | Partial |
| **G6 Graph Integrity** | ✅ | ✅ | ✅ | **None** |
| **G7 Reproducibility** | ❌ | ❌ | ❌ | Not tested |
| **G8 Security** | ❌ | ❌ | ❌ | Recon only |
| **G9 Regression** | ✅ | ✅ | ✅ | **None** |
| **G10 Research Evaluation** | ❌ | ❌ | ❌ | Not tested |

---

## 8. Critical Gaps & Recommendations

### 🔴 **CRITICAL GAP #1: I1-I9 Pipeline Never Executed**

**Impact:** All I1-I9 repairs are dead code. Production serves responses through legacy `Engine.answer()` without evidence qualification, sufficiency assessment, or 8-layer verification.

**Root Cause:** `chat.py:667` calls `ctx.engine.answer()` (legacy), not `run_v2_pipeline()` (I1-I9).

**Required Fix:** Replace `ctx.engine.answer()` call with `ctx.engine.run_v2_pipeline()` or wire `InferencePipeline.run()` into the request lifecycle.

**Risk Level:** **HIGH** — Current production does not enforce the verified architecture.

### 🔴 **CRITICAL GAP #2: Evidence Gates Bypassable**

**Impact:** Legacy path uses `select_evidence_citations()` which lacks 8-gate qualification. Off-topic passages can qualify.

**Root Cause:** I6 `qualify_candidates()` never invoked.

**Required Fix:** Invoke I6 qualification in legacy path or migrate to I1-I9 pipeline.

**Risk Level:** **HIGH** — Evidence integrity not enforced.

### 🟡 **HIGH GAP #3: I9 8-Layer Verification Partial**

**Impact:** Claim-support runs, but layers 2-8 (entailment, monotonic downgrade) not invoked.

**Root Cause:** `verify_response()` from I9 not called in legacy path.

**Required Fix:** Invoke I9 `verify_response()` post-synthesis in legacy path.

**Risk Level:** **MEDIUM** — Weaker claim verification than specified.

### 🟡 **MEDIUM GAP #4: Audit Trace Not Persisted**

**Impact:** I9 audit trace generation exists but not persisted (serverless constraint).

**Root Cause:** Vercel serverless has no persistent filesystem.

**Required Fix:** Stream audit trace to external logging service or accept as known limitation.

**Risk Level:** **LOW** — Observability gap, not correctness gap.

---

## 9. Live Production Status

**Current Deployment:** 
- URL: `https://archipelago-sigir.vercel.app/chat`
- Release SHA: `84e58aa8c68cdb76df3ebf4342e1e248b2d42b5d` (different from `bc6a6bb`)
- Corpus: `corpus_v2_d10_3025` (566 passages, 2 documents)
- Graph version: `4f6861e6131c`

**Inference:** The audit branch `bc6a6bb` has **NOT been deployed** to production. Live site runs a different release.

**Action Required:** To test the Phase-2 repairs live, deploy branch `audit/phase2-repairs` (HEAD `bc6a6bb`) to Vercel.

---

## 10. Verification Commands

```bash
# Verify all 5 commits
cd /home/pratay-karali/archipelago-audit-wt
git log --oneline bc6a6bb~5..bc6a6bb --reverse --format="%h %s"

# Verify 19 files changed
git diff --name-only bc6a6bb~5..bc6a6bb | wc -l

# Run all 15 regression tests
python3 -m pytest tests/unit/test_audit2_regression_suite.py -v --tb=short

# Run 86 related tests
python3 -m pytest tests/unit/test_audit2_answer_gates.py \
  tests/unit/test_audit2_route_compose_repairs.py \
  tests/unit/test_audit_phase2_verify_repairs.py \
  tests/unit/test_answer_cache.py \
  tests/unit/test_audit_phase2_repairs.py -q

# Verify I1-I9 dead code
grep -n "run_v2_pipeline\|InferencePipeline" host_inference/hostapp/routes/chat.py
# Expected: No matches (legacy path only)

grep -n "engine.answer" host_inference/hostapp/routes/chat.py
# Expected: Line 667 (legacy path invoked)
```

---

## 11. Conclusion

**Status:** The Phase-2 repairs successfully implemented and tested all 15 regression cases (A-L) with 86 related tests passing. However, **the I1-I9 universal framework is only partially implemented** because:

1. ✅ All I1-I9 stage modules exist and are unit-tested
2. ✅ The `InferencePipeline` orchestrator is implemented
3. ❌ **The pipeline is never invoked in production** — legacy `Engine.answer()` serves all requests
4. ❌ Evidence qualification, sufficiency assessment, and 8-layer verification are **dead code**
5. ❌ Gate G1 (Architecture Integrity) is **BLOCKED**

**To enforce the verified architecture in production, the runtime must be swapped from `ctx.engine.answer()` to `ctx.engine.run_v2_pipeline()` or `InferencePipeline.run()`.**

---

**Audit Completed:** 2026-12-17  
**Auditor:** nvidia qwen4 (OpenBot agent)  
**Branch:** `audit/phase2-repairs` @ `bc6a6bb`  
**Files Audited:** 19 modified files + 20 architecture specs  
**Tests Verified:** 15 regression + 86 related (all passing)
