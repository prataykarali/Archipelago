#!/usr/bin/env python3
"""Generate the Phase B Inference v2 architectural specification & literature pack.

Outputs 20 formal specification documents (18 Markdown, 2 CSV) plus
``SHA256_MANIFEST.json`` under ``research/architecture/inference_v2/``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "research" / "architecture" / "inference_v2"
AUDIT_HEAD = "b5b3420def53907693c62e12a47ea5343e0cb126"
DEPLOYED_SHA = "cc4010c05683c01d7ba21d18031368eda54809d5"
CORPUS_RELEASE = "460654496f423d88"
PINNED_LIB_REV = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"
PINNED_GRAPH_REV = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _csv_bytes(headers: list[str], rows: list[list[str]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _build_literature_matrix() -> str:
    return """# 01. Literature Review Matrix (Verified Abstract/Summary Baseline)

> **Provenance Notice:** Bibliographic identifiers and high-level methodology claims below reflect abstract/summary inspection completed on 2026-12-14. Full-text experimental setups are marked `UNVERIFIED_FULL_TEXT` where only abstracts or repository cards were inspected.

| # | Citation & Verified Identifier | Core Problem | Mechanism Adopted in Inference v2 | Inspection Scope |
|---|---|---|---|---|
| 1 | Wallat et al. (ICTIR 2025), DOI `10.1145/3731120.3744592` | Faithfulness vs plausibility/correctness in RAG attributions | Separate passage-grounded entailment from post-hoc plausible citations in Gate I9 | Abstract/summary inspected |
| 2 | Qian et al. (SIGIR-AP 2025), *VeriCite*, DOI `10.1145/3767695.3769505` | Unreliable inline citations in generated answers | Post-generation sentence/claim verification against supporting spans (`lexical_entailment_proxy_v1`) | Abstract/summary inspected |
| 3 | Xia et al. (2024), *ReClaim*, `arXiv:2407.01796` | Coarse document citations hide unsupported claims | Claim-level provenance binding & monotonic status downgrade on unsupported claims | Abstract/summary inspected |
| 4 | Zhu, Yan & Song (JASIST 2016) `10.1002/asi.23677`; Zhu (2017) `10.17918/etd-7224` | Typed scientific relations vs co-occurrence noise | Strict distinction between co-occurrence candidates and verified directed edges (`v5_accepted_semantic_edges=0`) | Abstract/summary inspected |
| 5 | Kamath, Jia & Liang (ACL 2020), DOI `10.18653/v1/2020.acl-main.503` | Selective QA under domain shift | Calibrated abstention (`INSUFFICIENT`, `AMBIGUOUS`, `CONFLICTED`) & Risk-Coverage / AURC reporting | Abstract/summary inspected |
| 6 | He et al. (NeurIPS 2024), *G-Retriever*, `arXiv:2402.07630` | Graph-assisted textual QA without structural hallucination | Subgraph grounding requires verified edges; `verified_hops=0` when unreviewed fixtures are active | Abstract/summary inspected |
| 7 | Edge et al. (2024), *GraphRAG*, `arXiv:2404.16130` | Global vs local graph-assisted synthesis | Explicit separation of global fixture topology from per-query retrieved passage evidence | Abstract/summary inspected |
| 8 | Asai et al. (2024/2025), *OpenScholar* | Scholarly synthesis over scientific literature | Structured scholarly response templates with traceable source attributions | Abstract/summary inspected |
| 9 | Skarlinski et al. (2024), *PaperQA2* | High-precision scientific QA with contradiction awareness | Scoped conflict detection across retrieved passages rather than global corpus polling | Abstract/summary inspected |
| 10 | Gao et al. (EMNLP 2023), *ALCE*, `arXiv:2305.14627` | Benchmarking citation precision & recall in LLMs | Offline grounding & citation recall metrics (`eval_grounding_abstention.py`) | Abstract/summary inspected |
| 11 | Medlar, Kotkov & Glowacka (SIGIR Forum June 2024) | Exploratory academic search empirical limits | Honest corpus scope badges & domain coverage transparency on UI entrypoints | Abstract/summary inspected |
| 12 | Hoeber & Shukla (JASIST Aug 2022), *KLink Search* | Visually linked keyword exploration | Explicit fixture-caveat labeling (`UNVERIFIED FIXTURE`) on non-V5 visual graph affordances | Abstract/summary inspected |
"""


def _build_system_architecture() -> str:
    return f"""# 02. System Architecture I1-I9 (Phase B Specification)

- **Branch Baseline:** `sigir/inference-v2-programme` off verified audit HEAD `{AUDIT_HEAD}`
- **Live Parity Baseline (Unmodified):** `{DEPLOYED_SHA}` (`https://archipelago-sigir.vercel.app/`)
- **Authoritative Corpus Release:** `{CORPUS_RELEASE}`

## End-to-End Stage Contracts (`I1-I9`)

```
User Query ─▶ [I1 Interpret & Plan] ─▶ [I2 Candidate Retrieve (BM25/Lex/RRF)]
                                                │ (errors -> RETRIEVAL_ERROR, never empty)
                                                ▼
[I6 8-Gate Passage Qualification] ◀──── [I3 Provenance & Title Normalization]
        │
        ▼
[I7 Scoped Conflict & Sufficiency State Machine] ─▶ SUFFICIENT|PARTIAL|INSUFFICIENT|AMBIGUOUS|CONFLICTED|UNVERIFIABLE
        │
        ▼
[I8 Policy-Gated Synthesis (12 Research + OP-1..OP-4)] ─▶ [I9 8-Layer Post-Gen Verifier & Monotonic Downgrade]
        │
        ▼
   EvidenceEnvelope (7-part canonical JSON) + SSE [STAGE_EVENT:{{...}}] + Scrubbed JSONL Audit Trace
```

## Non-Negotiable Constraints
1. **No V5 Promotion:** `v5_serving_eligible_passages` remains `0`; `v5_accepted_semantic_edges` remains `0`.
2. **Thread Safety:** All stage mutations live inside an immutable-input / per-request `PipelineContext`; shared `self.graph._query` mutation is forbidden.
3. **Real-Time Streaming:** Stage transitions emit `[STAGE_EVENT:{{...}}]` inside Flask's generator loop rather than after synchronous completion.
"""


def _build_runtime_manifest_spec() -> str:
    return f"""# 03. Runtime Manifest and Provenance Specification

- **Manifest File:** `host_inference/release_manifest.json` (plus runtime loader `host_inference/engine/runtime_manifest.py`)
- **Corpus Release ID:** `{CORPUS_RELEASE}`
- **Pinned `Library_books` Revision:** `{PINNED_LIB_REV}`
- **Pinned `graphier` Revision:** `{PINNED_GRAPH_REV}`

## Active vs Staged vs Quarantined Counts (Authoritative Separation)
| Population | Records | Serving Eligible | Notes |
|---|---:|---|---|
| Legacy Active (`corpus_v4_3_minimum_retest_candidate`) | 364 passages / 7 docs / 5 domains | Active dev/chat fixture | Bounded legacy retrieval index |
| V5 Cumulative Candidate Passages | 23,352 passages / 80 ingested sources | No (`0`) | 17,900 legacy missing `document_id` (Phase 4 mapped 10,044 deterministic SHA matches) |
| V5 Development Staged (`DEV_STAGED_ONLY`) | 13,504 passages | No (`0`) | Diagnostic-only; blocked from public V5 serving |
| V5 Quarantined | 9,848 passages | No (`0`) | Rights, edition, or identity quarantine |
| V5 Accepted Semantic Edges | 0 edges | No (`0`) | 945,936 structural slots / 78,828 pairs remain unaccepted |
"""


def _build_retrieval_spec() -> str:
    return """# 04. Retrieval and Ranking Specification (`I2-I3`)

## Diagnosed Baseline Faults
1. **Score Inflation (`max_sc` +20.0 heuristic):** Legacy scoring added `+20.0` bonuses on weak filename/domain substring matches, causing `"learned indexes"` queries to return `sqlite.html` docs above relevant concept matches.
2. **Missing Modifier-Head Preservation:** Multi-word technical noun phrases (e.g., `"learned indexes"`, `"worst-case optimal"`, `"page table"`) were decomposed into unigram bags where generic headwords (`indexes`) dominated domain modifiers (`learned`).
3. **Silent Retrieval Failure Masking:** Exceptions in `research_chat.py` / `library_index.py` returned `[]`, conflating backend/I-O failures with genuine `INSUFFICIENT` corpus coverage.

## Target Behavior (`host_inference/engine/stages/retrieve.py` + `evidence_selection.py`)
- Bounded lexical + RRF normalization onto `[0.0, 1.0]` without uncalibrated `+20.0` filename overrides.
- Explicit modifier-head bigram/phrase weighting and exact-phrase rescue checks inside `interpret_plan.py` & `retrieve.py`.
- Distinct `RetrievalOutcome(ok=False, error_code=..., passages=[])` propagation into `RETRIEVAL_ERROR`.
- Clean title/offset/URL extraction via `provenance.py`, `v4_citations.py`, `source_resolution.py`, `_graph_citations.py` avoiding raw `sqlite html 20261129` clobbering.
"""


def _build_qualification_spec() -> str:
    return """# 05. Evidence Qualification 8-Gate Specification (`I6`)

Every candidate passage retrieved in `I2` enters `stages/qualify_gate.py` and must pass all 8 deterministic checks before qualifying as supporting evidence:
1. **Gate 1 — Provenance Identity:** Valid non-empty `source_id`, `passage_id`, and resolved canonical/legacy title (never raw filesystem slug if metadata exists).
2. **Gate 2 — Rights & Tier Check:** Reject quarantined (`V5_QUARANTINED`) or blocked commercial sources (`license_gate.py`); permit only explicitly authorized active fixture (`corpus_v4_3`) or diagnostic dev mode when toggled.
3. **Gate 3 — Modifier-Head Lexical Guard:** If query contains a technical modifier-head phrase, at least one modifier+head pair or qualified synonym must align, preventing off-topic unigram hijacks.
4. **Gate 4 — Score & Calibration Floor:** Normalized evidence score exceeds configured abstention threshold `tau_qualify`.
5. **Gate 5 — Offset & Span Integrity:** Character/page offsets (`page`, `offset_start`, `offset_end`) must be internally consistent (`0 <= start <= end` when provided) and non-fabricated.
6. **Gate 6 — External Link & HF Redirect Integrity:** Links must point to verified pinned HF revisions or verified Open-Access DOIs (no guessed URLs or `/blob/main/` assumptions).
7. **Gate 7 — Domain Alignment:** Domain tag reconciled against canonical taxonomy; unmapped records remain explicit rather than defaulting to AI & ML.
8. **Gate 8 — Deduplication & Per-Source Cap:** Collapses duplicate chunk hits from the same document page before synthesis.
"""


def _build_sufficiency_spec() -> str:
    return """# 06. Sufficiency and Abstention State Machine (`I7`)

## Canonical Sufficiency States
1. `SUFFICIENT`: >=1 qualified passage covers all decomposed query sub-claims without unresolved contradictions.
2. `PARTIAL`: Qualified evidence supports at least one sub-claim, while other sub-claims lack coverage. **Must not be erased by downstream structural templates.**
3. `INSUFFICIENT`: Retrieval succeeded (`ok=True`), but zero passages pass Gate `I6`. Forces `OP-1` abstention.
4. `AMBIGUOUS`: Multiple distinct interpretations or underspecified domain entities without disambiguating context.
5. `CONFLICTED`: Scoped conflict detector finds mutually incompatible quantitative/conceptual assertions **within the top-k retrieved qualified passages** (replaces broken global 364-passage polling).
6. `UNVERIFIABLE`: Claim requires verified V5 multi-hop graph edges while `v5_accepted_semantic_edges == 0` (`verified_hops = 0` invariant).
7. `RETRIEVAL_ERROR`: Retrieval engine failed (`ok=False`). Forces fail-closed `OP-4` operational error notice instead of false "not in library" claims.
"""


def _build_policy_spec() -> str:
    return """# 07. Response Policy 16-Mode Specification (`I8`)

Integrates `response_policy.py` and `response_templates_v2.py` directly into `stages/synthesize.py` (fixing the bypass in `stream_chat()`):

- **12 Core Research Modes (Supported / Conditionally Supported):**
  1. Direct Factual Answer
  2. Single-Concept Explanation
  3. Multi-Hop Reasoning (requires `verified_hops > 0` or explicitly labeled `retrieved-passage chain, 0 V5 graph edges`)
  4. Comparative Analysis
  5. Cross-Document Synthesis
  6. Relationship Explanation (non-prerequisite functional tie)
  7. Prerequisite / Sequential Explanation (gated on verified edge direction; declines when unverified)
  8. Method / Algorithm Walkthrough
  9. Tradeoff & Limitation Analysis
  10. Evidence-Scoped Survey
  11. Formula / Complexity Breakdown
  12. Contrastive Disambiguation

- **4 Operational Templates (`OP-1..OP-4`):**
  - `OP-1`: Honest Insufficient-Evidence Abstention
  - `OP-2`: Ambiguous Query Clarification Request
  - `OP-3`: Scoped Conflict Report (presents conflicting retrieved passages side-by-side)
  - `OP-4`: Retrieval / Service Degradation Fail-Closed Response (`RETRIEVAL_ERROR` -> never answers parametrically)
"""


def _build_verifier_spec() -> str:
    return """# 08. Post-Generation 8-Layer Verifier Specification (`I9`)

Implemented in `host_inference/engine/stages/verify_audit.py`:
1. **Layer 1 — Citation Key Existence:** Every inline citation `[p:...]` / `[src:...]` matches a retrieved & Gate-I6-qualified passage ID in the current `PipelineContext`.
2. **Layer 2 — Page & Offset Bounds:** Cited page numbers and character spans match verified provenance records; mismatches are stripped and logged.
3. **Layer 3 — Lexical Entailment Proxy (`lexical_entailment_proxy_v1`):** Scores claim-sentence token/entity overlap against cited passage text. Explicitly named `lexical_entailment_proxy_v1` — not NLI/human entailment.
4. **Layer 4 — Parametric Leakage Check:** Flags declarative technical assertions unsupported by any retrieved passage above threshold.
5. **Layer 5 — Graph Edge Honesty Guard:** Blocks claims asserting verified prerequisite/semantic graph topology while `v5_accepted_semantic_edges == 0` (`verified_hops == 0`).
6. **Layer 6 — Monotonic Status Downgrade:** Answer sufficiency may only stay equal or downgrade (`SUFFICIENT -> PARTIAL -> UNVERIFIABLE -> INSUFFICIENT`); post-gen verification can never upgrade an abstention.
7. **Layer 7 — Scrubber & Citation Normalization:** Invokes `response_scrubber.py` and `math_guard.py` cleanly.
8. **Layer 8 — Canonical `EvidenceEnvelope` Emission:** Emits 7-part structured JSON (`query_plan`, `retrieval_outcome`, `qualified_evidence`, `sufficiency_assessment`, `policy_decision`, `verification_report`, `audit_metadata`).
"""


def _build_concurrency_cache_spec() -> str:
    return """# 09. Concurrency, Cache & Streaming Specification

1. **Per-Request Graph & Context Isolation:** Eliminate shared mutable `self.graph._query` state in `pipeline.py` and `answer.py`; pass request-scoped `PipelineContext` across I1-I9.
2. **Real-Time Stage Events:** Emit `[STAGE_EVENT:{"stage": ..., "status": ...}]` inline from Flask's `Response(stream_with_context(generate()))` loop so UI progress reflects real execution stages.
3. **Release-Bound Cache Key:** Update `cache_service.py` key derivation to include `(corpus_release_id, policy_version, response_policy_version, manifest_sha, role_scope, normalized_query)` plus explicit `fresh_run=True` cache bypass flag (solving stale first-turn suggestion cache replay).
"""


def _build_audit_spec() -> str:
    return """# 10. Audit Trace and Observability Specification

- Durable JSONL trace writer per request emitting structured timing, `corpus_release_id`, selected mode, `sufficiency_state`, `verified_hops`, cited passage IDs, downgrade events, and `lexical_entailment_proxy_v1` statistics.
- **Credential & Secret Scrubbing:** Strips bearer tokens, API keys (`sk-*`, `hf_*`, `xai-*`, `nvapi-*`), cookies, and user emails before persisting audit records.
- Traces remain bounded and exclude private verbatim passage bodies where corpus policy restricts storage.
"""


def _build_ui_parity_spec() -> str:
    return """# 11. Chat UI and Inspector Parity Specification (Workstream C2)

- **Strict Sync Invariant:** All modified assets under `host_inference/ui/` remain byte-for-byte identical in `ui/chat/` (enforced by `test_ui_link_integrity.py` and `test_inference_v2_ui_parity.py`).
- **Day-4 Cleanliness Lock:** Preserve `window.showGraphCards = false;` in `11-populate-topology.js`, keep `inspector-tab-btn-graph` absent, keep `SEPARATE_SOURCES_PANEL_ENABLED = false`, and retain `## Source IDs` in `23-followups-export.js` (`test_day4_chat_ui_cleanliness.py`).
- **Fixes Required:**
  1. Deduplicate stacked/repeated `sqlite html 20261129` cards in `05-display-books.js` & `15-inspector.js`; render human-readable titles and collapsible **Relevant Resources** table (`Title | Page/Section | Evidence ID | Source | Corpus Tier | Eligibility`).
  2. Deterministic Shuffle in `22-welcome-suggestions.js` (handling pools of size `0`, `1`, `5`, `>5` with explicit Fisher-Yates seed support) paired with expanded 12-question verified `corpus_v4_3` pool in `candidate_corpus.py` (0 overlap with protected 50Q).
  3. Surface `18` `ingested_unmanifested_sources` in `library.py` as `UNMANIFESTED_DEV_CANDIDATE` with verified Dagstuhl DOI URLs for the 15 LIPIcs entries (`7 net`, `5 coa`, `3 os`), titles-only without invented URLs for the 3 textbooks, and `aut = 0 docs`.
  4. Label `11-populate-topology.js`, `13-render-horizontal-graph-card.js`, and `21-generate-roadmap.js` with `UNVERIFIED FIXTURE — UI NAVIGATION ONLY — 0 V5 ACCEPTED SEMANTIC EDGES`.
"""


def _build_auth_rbac_spec() -> str:
    return """# 12. Institutional Auth and RBAC Specification (Workstream D)

- **Canonical Roles Observed in Repo:** `student`, `faculty`, `librarian`, `administrator` (`host_inference/hostapp/security.py` & `routes/auth.py`). Do not invent `Researcher` or `Reviewer` roles until owner governance creates them.
- **Fixes Required:**
  1. Server-side session/role enforcement on HTML research/analytics/librarian routes in `routes/pages.py` (no relying on client JS redirects alone).
  2. Restrict `/api/analytics/*` and `/api/graph/{page,subgraph}` appropriately by role (`faculty`/`librarian`/`administrator` vs `student` scoped view).
  3. Preserve unauthenticated redirect/401 fail-closed semantics on protected endpoints.
"""


def _build_security_spec() -> str:
    return """# 13. OWASP LLM Security Hardening Specification (Workstream D)

Addresses audited LLM01-LLM09 findings:
- **System-vs-Data Separation:** Move instruction wrappers out of mutable user JSON payloads into dedicated `system` messages; fence retrieved context (`<retrieved_evidence>`).
- **Indirect Injection Sanitization:** Detect/neutralize instruction-override patterns inside retrieved text before prompt assembly (`llm.py` / `middleware.py`).
- **Allowlist Markdown Sanitization:** Replace fragile regex denylist in `01--hide-welcome-with-transitio.js` with strict tag/attribute allowlist blocking `javascript:`, `data:`, inline `on*` handlers, `<script>`, `<iframe>`, `<object>`, `<embed>`.
- **CSRF & Rate-Limiter Hardening:** Validate `Origin`/`Referer` and custom header checks on state-changing routes (`middleware.py`), and replace `.clear()` eviction at `4096` keys with bounded `OrderedDict` LRU eviction (`security.py`).
"""


def _build_privacy_spec() -> str:
    return """# 14. Privacy and Data Governance Specification (Workstream D)

- **Egress PII Redaction:** Redact emails, phone patterns, bearer tokens, and institutional student IDs from `query` / `previous_answer` prior to external LLM provider dispatch (`llm.py`).
- **Complete History Erasure (`DELETE /api/chat/history`):** Clear database history plus linked cache entries and user session hooks cleanly.
- **Compliance Labeling:** Legal compliance with DPDP / GDPR / institutional privacy policies is explicitly marked **`UNVERIFIED / REQUIRES_FORMAL_REVIEW`**.
"""


def _build_reliability_spec() -> str:
    return """# 15. Reliability and Resilience Specification (Workstream D)

- **Per-Provider Circuit Breaker:** Track consecutive upstream failures/timeouts in `llm.py`; trip to `OPEN` for cooldown window, then `HALF_OPEN` probe.
- **Bounded Transient Retries:** Retry idempotent 429/502/503/timeout responses with jittered backoff before tripping breaker.
- **Honest Readiness vs Liveness:** `/api/health` reports process liveness; `/api/readiness` (`analytics.py` / health routes) inspects circuit state, corpus index load, and required manifest integrity, returning degraded (`503`) when primary dependencies fail.
"""


def _build_eval_governance_spec() -> str:
    return """# 16. Evaluation and Benchmark Governance Specification (Workstream E)

All 9 frozen artifacts remain untouched byte-for-byte:
- `golden_queries.yaml` (`50166f16...`) — Day-6 36Q (21/34 clean descriptive baseline)
- `D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` (`c10a7da5...`)
- `diagnostic_24q.yaml` (`c796d8f4...`)
- `queries_heldout_50.json` (`9e394309...`) — PROTECTED, never inspect/tune
- `passage_qrels.json` (`b3e55ab1...`), `qrels.tsv` (`ffb36798...`)
- `okf_graph.json` (`9818ac0e...`), `okf_graph_v2_d14.json` (`4f6861e6...`), `okf_graph_metadata_v4_3.json` (`939cc30a...`)

New evaluation runners (`scripts/eval/eval_retrieval_ir.py`, `eval_grounding_abstention.py`, `run_inference_v2_smoke_eval.py`) compute Recall@k, MRR, nDCG@k, `lexical_entailment_proxy_v1`, Risk-Coverage, AURC, and ECE strictly over local **`SYNTHETIC_TEST_FIXTURE_ONLY`** fixtures or authorized diagnostic runs — never claiming human-verified benchmark results.
"""


def _build_owner_decisions() -> str:
    return """# 17. Owner Decision Gates Matrix (Blocked Pending Explicit Authorization)

| Decision Gate | Current State | Autonomous Action Permitted? | What Awaits Owner Approval |
|---|---|---|---|
| **Decision A — Corpus Alignment** | 43 declared-only vs 80 ingested | **NO** | Choose Path A (rights-cleared subset ingestion) vs Path B (freeze at 80 & retire V1 claims) |
| **Decision B — Domain Taxonomy** | 20 raw vs 12 canonical; `Distributed Systems` (1,607p) | **NO** | Approve 14 aliases & `Distributed Systems` placement |
| **Decision C — Bibliographic Recovery** | 17,900 missing `document_id` (10,044 exact SHA matched) | **NO** | Approve deterministic backfill onto derived V5.1 release |
| **Decision D — Rights & Serving Policy** | `v5_serving_eligible_passages = 0` | **NO** | Separate campaign holds vs rights blocks before any serving promotion |
| **Decision E — Graph Edge Promotion** | `v5_accepted_semantic_edges = 0` | **NO** | Track A / Track B human annotation completion before accepting any edge |
"""


def _build_compliance_gaps() -> str:
    return """# 18. Compliance, Accessibility and Regulatory Gap Ledger

| Area | Standard / Guideline | Current Status | Verification Posture |
|---|---|---|---|
| Privacy / Data Protection | India DPDP Act 2023 / GDPR | Code controls added in Gate D (redaction, history delete) | **`UNVERIFIED / REQUIRES_FORMAL_REVIEW`** |
| AI Risk Management | NIST AI RMF | Engineering provenance & abstention trace implemented | **`UNVERIFIED / REQUIRES_FORMAL_REVIEW`** |
| Accessibility | WCAG 2.2 AA | Keyboard/focus & contrast audit not executed by accessibility specialist | **`UNVERIFIED / REQUIRES_FORMAL_REVIEW`** |
| LLM App Security | OWASP Top 10 for LLM Apps | Hardening in Gate D; external pentest not run | **`UNVERIFIED / REQUIRES_FORMAL_REVIEW`** |
| IR Human Evaluation | SIGIR 2027 Human Eval | Track B 92Q = `0/92`, Track A 864 = `0/864`, Protected 50Q = `0/50` | **`BLOCKED_PENDING_HUMAN_REVIEW`** |
"""


def _build_failure_register_csv() -> bytes:
    headers = [
        "fault_id",
        "area",
        "diagnosed_symptom",
        "primary_file",
        "target_gate",
        "verification_test",
    ]
    rows = [
        [
            "F01",
            "Retrieval",
            "learned indexes query ranks sqlite.html via +20.0 max_sc inflation",
            "host_inference/engine/evidence_selection.py",
            "C1.1",
            "test_inference_v2_retrieval.py",
        ],
        [
            "F02",
            "Retrieval",
            "Missing modifier-head phrase preservation lets generic headwords dominate",
            "host_inference/engine/stages/interpret_plan.py",
            "C1.1",
            "test_inference_v2_retrieval.py",
        ],
        [
            "F03",
            "Provenance",
            "Page, passage_id, and HF/OA URLs dropped or clobbered with sqlite html slug",
            "host_inference/engine/provenance.py",
            "C1.1",
            "test_inference_v2_retrieval.py",
        ],
        [
            "F04",
            "Qualification",
            "File provenance conflated with claim sufficiency; no 8-gate check",
            "host_inference/engine/stages/qualify_gate.py",
            "C1.1/C1.2",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "F05",
            "Sufficiency",
            "PARTIAL state overwritten by structural response mode templates",
            "host_inference/engine/stages/qualify_gate.py",
            "C1.2",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "F06",
            "Conflict",
            "detect_conflict polls global 364 passages instead of top-k retrieved context",
            "host_inference/engine/answer.py",
            "C1.2",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "F07",
            "Graph Truth",
            "Unreviewed fixture graph_v2_d14 edges report hops=2 without accepted V5 edges",
            "host_inference/engine/stages/qualify_gate.py",
            "C1.2",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "F08",
            "Error Masking",
            "Retrieval exceptions return empty list and look like INSUFFICIENT coverage",
            "host_inference/engine/stages/retrieve.py",
            "C1.1/C1.2",
            "test_inference_v2_retrieval.py",
        ],
        [
            "F09",
            "Verification",
            "No post-gen 8-layer verifier or monotonic status downgrade",
            "host_inference/engine/stages/verify_audit.py",
            "C1.2",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "F10",
            "Streaming",
            "Engine.answer() runs synchronously before Flask generator starts SSE output",
            "host_inference/hostapp/routes/chat.py",
            "C1.3",
            "test_inference_v2_streaming_audit.py",
        ],
        [
            "F11",
            "Concurrency",
            "Shared mutable self.graph._query causes cross-request state corruption",
            "host_inference/engine/pipeline.py",
            "C1.3",
            "test_inference_v2_streaming_audit.py",
        ],
        [
            "F12",
            "Cache",
            "Cache key omits manifest/policy versions and replays first-turn suggestions",
            "host_inference/hostapp/services/cache_service.py",
            "C1.3",
            "test_inference_v2_streaming_audit.py",
        ],
        [
            "F13",
            "Observability",
            "No durable scrubbed JSONL audit trace written per request",
            "host_inference/engine/stages/verify_audit.py",
            "C1.3",
            "test_inference_v2_streaming_audit.py",
        ],
        [
            "F14",
            "Chat UI",
            "Inspector renders duplicate sqlite html 20261129 cards without table",
            "host_inference/ui/js/05-display-books.js",
            "C2",
            "test_inference_v2_ui_parity.py",
        ],
        [
            "F15",
            "Chat UI",
            "Welcome Shuffle picks from fixed 5-item tuple and skips permutation",
            "host_inference/ui/js/22-welcome-suggestions.js",
            "C2",
            "test_inference_v2_ui_parity.py",
        ],
        [
            "F16",
            "Catalog Parity",
            "library.py omits 18 ingested_unmanifested_sources (15 LIPIcs + 3 textbooks)",
            "host_inference/hostapp/routes/library.py",
            "C2",
            "test_inference_v2_ui_parity.py",
        ],
        [
            "F17",
            "Auth/RBAC",
            "HTML protected routes and graph endpoints lack strict server-side checks",
            "host_inference/hostapp/routes/pages.py",
            "D",
            "test_inference_v2_security_privacy.py",
        ],
        [
            "F18",
            "OWASP LLM01/02",
            "No system-vs-data isolation, denylist XSS sanitizer, permissive CSRF",
            "host_inference/hostapp/services/llm.py",
            "D",
            "test_inference_v2_security_privacy.py",
        ],
        [
            "F19",
            "Rate Limiting",
            "In-memory bucket map calls .clear() above 4096 entries wiping active limits",
            "host_inference/hostapp/security.py",
            "D",
            "test_inference_v2_security_privacy.py",
        ],
        [
            "F20",
            "Privacy",
            "Unredacted query/previous_answer sent externally; incomplete DELETE cleanup",
            "host_inference/hostapp/routes/chat.py",
            "D",
            "test_inference_v2_security_privacy.py",
        ],
        [
            "F21",
            "Resilience",
            "No per-provider circuit breaker or degraded /api/readiness probe",
            "host_inference/hostapp/routes/analytics.py",
            "D",
            "test_inference_v2_security_privacy.py",
        ],
        [
            "F22",
            "Evaluation",
            "Missing automated IR (Recall@k/MRR/nDCG) and selective-QA AURC/ECE runners",
            "scripts/eval/eval_retrieval_ir.py",
            "E",
            "test_inference_v2_eval_runners.py",
        ],
    ]
    return _csv_bytes(headers, rows)


def _build_traceability_csv() -> bytes:
    headers = [
        "req_id",
        "stage_or_workstream",
        "requirement_summary",
        "target_module",
        "test_suite",
    ]
    rows = [
        [
            "I1",
            "Interpret & Plan",
            "Decompose query, preserve modifier-head pairs, classify intent",
            "host_inference/engine/stages/interpret_plan.py",
            "test_inference_v2_retrieval.py",
        ],
        [
            "I2",
            "Candidate Retrieve",
            "Normalized BM25/RRF retrieval distinguishing empty index vs RetrievalError",
            "host_inference/engine/stages/retrieve.py",
            "test_inference_v2_retrieval.py",
        ],
        [
            "I3",
            "Provenance Resolve",
            "Preserve document_id, title, page, offsets, and pinned HF/OA links",
            "host_inference/engine/provenance.py",
            "test_inference_v2_retrieval.py",
        ],
        [
            "I4",
            "Runtime Manifest",
            "Load corpus_release, pinned HF revisions, and policy versions dynamically",
            "host_inference/engine/runtime_manifest.py",
            "test_inference_v2_retrieval.py",
        ],
        [
            "I5",
            "Envelope Contract",
            "Canonical 7-part EvidenceEnvelope dataclass & serialization",
            "host_inference/engine/envelope.py",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "I6",
            "Evidence Qualification",
            "8-gate deterministic qualification & per-source dedup",
            "host_inference/engine/stages/qualify_gate.py",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "I7",
            "Sufficiency & Conflict",
            "Scoped conflict check, PARTIAL preservation, verified_hops=0 guard",
            "host_inference/engine/stages/qualify_gate.py",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "I8",
            "Controlled Synthesis",
            "12 research modes + OP-1..OP-4 with zero parametric fallback on error",
            "host_inference/engine/stages/synthesize.py",
            "test_inference_v2_sufficiency_verify.py",
        ],
        [
            "I9",
            "Verify & Audit",
            "8-layer verifier, monotonic downgrade, credential-scrubbed JSONL trace",
            "host_inference/engine/stages/verify_audit.py",
            "test_inference_v2_streaming_audit.py",
        ],
        [
            "C2",
            "UI & Catalog Parity",
            "Deduped cards, Relevant Resources table, seed Shuffle, 18 dev candidates, fixture banners",
            "host_inference/ui/js/05-display-books.js",
            "test_inference_v2_ui_parity.py",
        ],
        [
            "D1",
            "Security & Privacy",
            "Server RBAC, prompt isolation, allowlist XSS, CSRF, LRU limits, PII scrub",
            "host_inference/hostapp/middleware.py",
            "test_inference_v2_security_privacy.py",
        ],
        [
            "E1",
            "Offline Evaluation",
            "Recall@k, MRR, nDCG, lexical_entailment_proxy_v1, AURC, ECE runners",
            "scripts/eval/run_inference_v2_smoke_eval.py",
            "test_inference_v2_eval_runners.py",
        ],
    ]
    return _csv_bytes(headers, rows)


def generate_all() -> dict[str, str]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files: dict[str, bytes] = {
        "01_LITERATURE_REVIEW_MATRIX.md": _build_literature_matrix().encode("utf-8"),
        "02_SYSTEM_ARCHITECTURE_I1_I9.md": _build_system_architecture().encode("utf-8"),
        "03_RUNTIME_MANIFEST_AND_PROVENANCE_SPEC.md": _build_runtime_manifest_spec().encode("utf-8"),
        "04_RETRIEVAL_AND_RANKING_SPEC.md": _build_retrieval_spec().encode("utf-8"),
        "05_EVIDENCE_QUALIFICATION_8GATE_SPEC.md": _build_qualification_spec().encode("utf-8"),
        "06_SUFFICIENCY_AND_ABSTENTION_SPEC.md": _build_sufficiency_spec().encode("utf-8"),
        "07_RESPONSE_POLICY_16MODES_SPEC.md": _build_policy_spec().encode("utf-8"),
        "08_POST_GEN_8LAYER_VERIFIER_SPEC.md": _build_verifier_spec().encode("utf-8"),
        "09_CONCURRENCY_CACHE_STREAMING_SPEC.md": _build_concurrency_cache_spec().encode("utf-8"),
        "10_AUDIT_TRACE_AND_OBSERVABILITY_SPEC.md": _build_audit_spec().encode("utf-8"),
        "11_CHAT_UI_AND_INSPECTOR_PARITY_SPEC.md": _build_ui_parity_spec().encode("utf-8"),
        "12_INSTITUTIONAL_AUTH_AND_RBAC_SPEC.md": _build_auth_rbac_spec().encode("utf-8"),
        "13_OWASP_LLM_SECURITY_HARDENING_SPEC.md": _build_security_spec().encode("utf-8"),
        "14_PRIVACY_AND_DATA_GOVERNANCE_SPEC.md": _build_privacy_spec().encode("utf-8"),
        "15_RELIABILITY_AND_RESILIENCE_SPEC.md": _build_reliability_spec().encode("utf-8"),
        "16_EVALUATION_AND_BENCHMARK_GOVERNANCE_SPEC.md": _build_eval_governance_spec().encode("utf-8"),
        "17_OWNER_DECISION_GATES_MATRIX.md": _build_owner_decisions().encode("utf-8"),
        "18_COMPLIANCE_AND_ACCESSIBILITY_GAP_LEDGER.md": _build_compliance_gaps().encode("utf-8"),
        "19_FAILURE_MODES_AND_REMEDIATION_REGISTER.csv": _build_failure_register_csv(),
        "20_ARCHITECTURE_REQUIREMENTS_TRACEABILITY.csv": _build_traceability_csv(),
    }
    manifest_entries: dict[str, dict[str, object]] = {}
    for name, content in sorted(files.items()):
        target = OUT_DIR / name
        target.write_bytes(content)
        manifest_entries[name] = {
            "sha256": _sha256_bytes(content),
            "bytes": len(content),
        }

    manifest = {
        "schema_version": "inference_v2_spec_pack_v1",
        "baseline_head": AUDIT_HEAD,
        "corpus_release": CORPUS_RELEASE,
        "file_count": len(manifest_entries),
        "files": manifest_entries,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (OUT_DIR / "SHA256_MANIFEST.json").write_bytes(manifest_bytes)
    return {name: str(entry["sha256"]) for name, entry in manifest_entries.items()}


if __name__ == "__main__":
    result = generate_all()
    print(f"Generated {len(result)} spec files + SHA256_MANIFEST.json in {OUT_DIR}")
