# ARCHIPELAGO — REMEDIATION CHANGELOG

- **Program:** SIGIR 2027 Master Engineering Remediation
- **Research Branch:** `sigir/vercel-layout-v1`
- **Production Branch:** `session3-stable` (untouched)
- **Baseline Commit:** `fe059e0`
- **Current Stage:** Batch 2 Read-Only Preparation Complete — **STOPPED awaiting owner decision approval across Decisions A–F before any corpus, graph, evaluation, HF, or deployment mutations**
- **Updated:** 2026-12-13

---

## 1. Batch 1 Commit Chain (`sigir/vercel-layout-v1`)

| Order | Short SHA | Commit Message | Scope |
| :--- | :--- | :--- | :--- |
| Baseline | `fe059e0` | Pre-remediation HEAD | Baseline before Batch 1 |
| 1 | `c04eb4c` | `docs(remediation): record verified pre-remediation baseline and changelog` | `REMEDIATION_BASELINE.md`, `REMEDIATION_CHANGELOG.md`, `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md` |
| 2 | `b996491` | `fix(release,links): finish G-A/B/D doc_drift, ledger rename reconciliation, 8-tier provenance, and exact-page redirects` | `checksums.py`, `hf_payload.py`, `hf_release_verify.py`, `provenance.py`, `release_provenance.py`, `evidence_contract.py`, `pearson.py`, `remote_cache.py`, `provenance_v5.{json,md}`, `docs/releases/v5/checksums/*` |
| 3 | `7e6615f` | `docs(release): verify candidate HF manifest branch sigir2027-verified-v5-1 (116/116 PASS)` | Candidate HF branch `sigir2027-verified-v5-1` receipts (`RELEASE_VERIFIER_CANDIDATE_V5_1.json`, `CANDIDATE_BRANCH_SHAS.json`, `RELEASE_VERIFIER_FULL.json`) |
| 4 | `c5dc90e` | `docs(remediation): Batch 1 diagnostics, domain fallback removal, live Vercel check, SIGIR checklist, and security audit` | Source/passage/graph/OKF diagnostic scripts + reports, fallback removal (`pipeline.py`, `library.py`), regression test, `VERCEL_DEPLOYMENT_VERIFICATION.md`, `SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md`, `BATCH1_REMEDIATION_SPEC.md`, `SECURITY_AUDIT_REPORT.{json,md}` |
| 5 | `a7e1188` | `docs(remediation): EGM review, Elephant resolution, drift repairs, and branch cleanup manifest` | `EGM_BATCH1_REVIEW_REPORT.md`, `goldfish_review_report.md`, `2026-12-13_DRIFT_REPORT.md`, `BRANCH_CLEANUP_MANIFEST.json`, drift fixes across Batch 1 docs & `diagnose_v5_graph.py` |
| 6 | `2933733` | `docs(remediation): finalize Batch 1 changelog and verification receipts` | Final Batch 1 `REMEDIATION_CHANGELOG.md` deliverable matrix, verification receipts, branch & disk cleanup record |
| 7 | *(Batch 2 docs commit)* | `docs(remediation): Batch 2 owner decision package, graph validation protocol, and read-only audit reports` | `GRAPH_VALIDATION_PROTOCOL.md`, `REMEDIATION_CHANGELOG.md`, and `docs/remediation/BATCH2_*.md` (strictly read-only docs) |

---

## 2. Deliverable Status Matrix (Section 10 — 16 Deliverables + Batch 1 Artifacts)

| # | Deliverable | Status | Notes |
| :---: | :--- | :--- | :--- |
| 1 | `REMEDIATION_BASELINE.md` | **COMPLETED (Batch 1)** | Baseline measurements verified; drift-corrected in `a7e1188` |
| 2 | `SOURCE_MASTER_REGISTRY.csv` | **COMPLETED (Batch 1)** | 123 reconciled rows (diagnostic; no corpus mutation) |
| 3 | `SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md` | **COMPLETED (Batch 1)** | 80 ingested / 65 missing title+URL / 75 missing author documented |
| 4 | `CORPUS_RECONCILIATION_REPORT.md` | **COMPLETED (Batch 1)** | 105 declared, 80 ingested, 18 unmanifested, 43 declared-only, 17,900 missing `document_id` |
| 5 | `DOMAIN_NORMALIZATION_SPEC.md` | **COMPLETED (Batch 1)** | Explicit 20-to-12 mapping proposal + `Distributed Systems` (1,607 staged) isolated; silent fallback removed |
| 6 | `CONCEPT_RECONCILIATION_REPORT.md` | **COMPLETED (Batch 1)** | 22,987 Kùzu vs 51,842 JSONL (50,960 distinct) population lineage analyzed |
| 7 | `GRAPH_RELATIONSHIP_QUALITY_REPORT.md` | **COMPLETED (Batch 1)** | 78,828 candidate pairs, 1,728 FIX07 slots, 0 accepted semantic edges diagnosed (no promotion) |
| 8 | `OKF_KUZU_COMPATIBILITY_REPORT.md` | **COMPLETED (Batch 1)** | 0/130 OKF v1/v2 `doc_refs` matched in V5 ingested; migration blocked pending decision |
| 9 | `GRAPH_VALIDATION_PROTOCOL.md` | **COMPLETED (Batch 2 — protocol & read-only FIX07/Kùzu audit ready; pending owner approval & human annotation)** | Stratified human adjudication protocol, `78,828` Kùzu / `1,728` FIX07 join audit, OKF isolation; `0` edges promoted |
| 10 | `RETRIEVAL_BENCHMARK_REPORT.md` | **PENDING — awaiting Batch 1 review** | Blocked on Phase D retrieval benchmarking on qualified corpus |
| 11 | `RESPONSE_MODE_IMPLEMENTATION_REPORT.md` | **PENDING — awaiting Batch 1 review** | Blocked on Phase E live signal-generation & policy verification |
| 12 | `EVALUATION_PROTOCOL.md` | **PENDING — awaiting Batch 1 review** | Blocked on Phase F new qualified evaluation cohort |
| 13 | `ANNOTATION_AND_ADJUDICATION_REPORT.md` | **PENDING — awaiting Batch 1 review** | Blocked on Phase C/F independent human annotation |
| 14 | `VERCEL_DEPLOYMENT_VERIFICATION.md` | **COMPLETED (Batch 1)** | Live `https://archipelago-sigir.vercel.app/` verified; parity **DIVERGENT / PARTIAL** |
| 15 | `END_TO_END_ACCEPTANCE_REPORT.md` | **PENDING — awaiting Batch 1 review** | Blocked on Phase H end-to-end acceptance suite |
| 16 | `REMEDIATION_CHANGELOG.md` | **COMPLETED (Batch 1)** | Finalized in this commit |

### Supporting Batch 1 Artifacts
- `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md`
- `docs/sigir/SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md`
- `docs/releases/v5/BATCH1_REMEDIATION_SPEC.md`
- `docs/releases/v5/SECURITY_AUDIT_REPORT.json` & `docs/releases/v5/SECURITY_AUDIT_REPORT.md` (30 pre-existing findings: 12 HIGH, 15 MEDIUM, 3 LOW; 0 Batch 1 secrets)
- `docs/releases/v5/EGM_BATCH1_REVIEW_REPORT.md` (14 deduplicated Goldfish findings)
- `docs/releases/v5/goldfish_review_report.md`
- `docs/releases/v5/2026-12-13_DRIFT_REPORT.md`
- `docs/releases/v5/BRANCH_CLEANUP_MANIFEST.json`
- `docs/releases/v5/source_passage_reconciliation.json`, `docs/releases/v5/v5_graph_diagnostics.json`, `docs/releases/v5/okf_kuzu_compatibility.json`
- `docs/releases/v5/checksums/RELEASE_VERIFIER_CANDIDATE_V5_1.json`, `docs/releases/v5/checksums/CANDIDATE_BRANCH_SHAS.json`, `docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json`

---

## 3. Hugging Face Release & Manifest Verification

- **Pinned release (`main` & `sigir2027-layout-v1`) — UNCHANGED**:
  - `Prataykarali/Library_books`: `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`
  - `Prataykarali/graphier`: `3aa89d8875c9ad673ee86c39b76fb15b57399efe`
  - `hf_release_verify.py --full` (`RELEASE_VERIFIER_FULL.json`): `PASS=10 UNKNOWN=2 FAIL=0` (`doc_drift` active on `README.md`)
- **Candidate branch (`sigir2027-verified-v5-1`) — VERIFIED**:
  - `Prataykarali/Library_books`: `1a6fb1f43f9f6735019521125f3d2cbf9f6e7bc8`
  - `Prataykarali/graphier`: `57b2e7931541950b526b5967bf9c2532b0154adf`
  - `scripts/ops/hf_release_verify.py --full` (`RELEASE_VERIFIER_CANDIDATE_V5_1.json`): **116/116 payload files match** (0 skipped), `SHA256SUMS.previous.json` preserved byte-for-byte, external `SHA256SUMS.json.sha256` verified, `PASS=10 UNKNOWN=0 FAIL=0` (exit `0`).
  - GNU `sha256sum -c` on local cached trees prior to cleanup: **117/117 OK** on both repositories.

---

## 4. Verification Receipts (Post-`a7e1188`)

| Check Category | Command / Scope | Observed Result |
| :--- | :--- | :--- |
| Lint | `ruff check` on all 16 touched `.py` files | Exit `0` (`All checks passed!`) |
| Formatting | `ruff format --check` on all 16 touched `.py` files | Exit `0` (`16 files already formatted`) |
| Type checking | `mypy --ignore-missing-imports` on `archipelago/release/{checksums,hf_payload,provenance}.py`, `archipelago/corpus/pipeline.py` | Exit `0` (`Success: no issues found in 4 source files`) |
| Secret scan | Diff scan across `git diff fe059e0..HEAD` | `hits=0` |
| Targeted unit suite | 11 targeted pytest files (`test_release_checksums.py`, `test_release_provenance.py`, `test_source_links.py` [25/25], `test_resource_resolver.py`, `test_link_resolver.py`, `test_ingestion_intake.py`, `test_d10_s3_source_redirect.py`, `test_pearson_connector.py`, `test_hf_storage.py`, `test_d14_corpus_pipeline.py`, `test_d11_b_ux_backend.py`) with `PYTHONPATH=host_inference` | **124 passed, 0 failed** (83.75s, exit `0`) |
| Graph structural check | `python3 scripts/validate_graph.py --json-report /tmp/graph_integrity_batch1.json` | **PASS** (exit `0`: 610 nodes, 1,988 edges, 0 dupes, 0 broken refs) |
| Integration suite | `pytest tests/integration -q -p no:cacheprovider` | **58 passed, 4 failed** (baseline: 57 passed, 5 failed; 1 fewer failure, 0 regressions) |
| Unit suite | `pytest tests/unit -q -p no:cacheprovider -k "not test_heavy_gpu"` | **2813 passed, 143 failed, 15 skipped, 22 errors** (baseline: 2775..2795 passed, 159 failed, 13 skipped, 22 errors; 16 fewer failures) |
| Contamination guard | `day6_contamination_manifest.py` | Exit `0` |

### Five-Category Evidence Separation (Phase H Rule)
1. **Engineering tests passed:** 124/124 targeted pytest, ruff/mypy/secret-scan clean, `validate_graph.py` PASS, HF candidate manifest `116/116` (`PASS=10 UNKNOWN=0 FAIL=0`), no regressions vs integration/unit baselines.
2. **Research evaluation:** **NOT RUN / BLOCKED** (baseline Day-6 `day6_golden_queries.json` verified emitting 10/12 response modes — modes `5` and `10` never emitted; protected 50-question set not yet aligned to V5 qualified corpus).
3. **Human evidence validation:** **0/1,728** FIX07 slots adjudicated and **0/50** protected qrels human-judged; **0 accepted semantic edges** in V5 graph.
4. **Rights and provenance:** **0 serving-eligible passages**, **0 evidence-qualified passages**, **13,504** staged, **9,848** quarantined, **17,900** passages missing `document_id`, **65/80** sources missing title+URL, **75/80** missing author.
5. **Deployment verification:** `https://archipelago-sigir.vercel.app/` inspected live (`dpl_GQYKdvMiGFPd76Sr675gLiP42v62`, `sigir1` / `archipelago-sigir`, `readyState: READY`). Live `/api/health` serves `release_sha=10773fbeb9ec67fa855f8ad718fcd006b1288b1f` (`origin/main`), `concepts=631`, `candidate_passages=364`, while `/api/library/data` serves 105 `sigir2027_verified_v5` PDFs — **DIVERGENT / PARTIAL PARITY** with `sigir/vercel-layout-v1`.

---

## 5. Branch & Disk Space Cleanup

- **Local branches strictly 2:** `sigir/vercel-layout-v1` (research) and `codex/blue-research-v2` (blue).
- **Remote `origin` cleanup (`docs/releases/v5/BRANCH_CLEANUP_MANIFEST.json`):**
  - Created `archive/branch/<slug>` tags and deleted **11** 100%-merged remote branches; pruned stale `origin/pr-20`.
  - Protected **1** production/default branch (`origin/session3-stable`) and **9** unmerged remote branches (`main`, `research_metadata_enrichment_engine`, `fix_chat_ui_loop`, `sigir/d12-recovery`, `sigir/d9-*` x3, `sigir/swarm-c-*`, `sigir/swarm-d-*`).
- **Disk cleanup:** Freed **2.31 GB** (`2,483,003,741` bytes) of SHA-256-verified HF duplicate caches (`/tmp/archipelago_hf_payload`, `/home/pratay-karali/archipelago_hf_stage`, `/home/pratay-karali/.cache/huggingface/hub`, and 8 verified HF files in `/home/pratay-karali/archipelago_v5_runtime_stage`); preserved `~/.cache/huggingface/token` (`hf auth whoami` -> `Prataykarali`) and 3 unique non-HF recovery artifacts (`fix04d_*`, `recovery_02d03d_unlocked`, `recovery_05_*`). Disk usage reduced from `94%` to `92%` (`12G` free).

---

## 6. Pending Work (Batch 2 / Phases B–H — Awaiting Author Sign-Off)

1. Approve promotion/pinning of candidate HF revision `sigir2027-verified-v5-1` (currently quarantined from live pinning).
2. Decide disposition of **18** unmanifested ingested sources and **43** declared-only PDFs, plus bibliometric attribution recovery for **65/80** missing title+URL and **75/80** missing author.
3. Approve the **20-to-12** canonical domain mapping and explicit handling of `Distributed Systems` (**1,607** staged passages).
4. Quarantine vs recovery rule for **17,900** passages missing `document_id`.
5. Graph & OKF decision: authorize Phase C evidence-entailment validation workflow (0/78,828 candidate pairs promoted; OKF v1/v2 has 0/130 `doc_refs` in V5 ingested).
6. Prioritize remediation of the **30** confirmed pre-existing Cloudflare security findings (12 HIGH, 15 MEDIUM, 3 LOW) and Vercel alignment after Phase B–D gates pass.

---

## 7. Batch 2A / 2B Read-Only Preparation (`sigir/vercel-layout-v1` @ `2933733`)

- **Strict Zero-Mutation Verification:** Zero corpus passages ingested/modified, `0` semantic edges promoted, `fix07_00_semantic_quarantine_ledger` & Kùzu read strictly `read_only=True`, pinned HF `main` (`0bd19a9b...` / `3aa89d88...`) & candidate branch `sigir2027-verified-v5-1` (`1a6fb1f4...` / `57b2e793...`) untouched, frozen eval sets (`D10 36Q`, `Day-6 36Q`, `Protected 50Q`, `qrels`) SHA-256 unchanged, `origin/session3-stable` (`4c8f6e90...`) & `codex/blue-research-v2` (`4b038263...`) isolated, and zero Vercel/Supabase/security config changes performed.
- **Re-Verified Candidate HF Manifest & Live Vercel Parity (2026-12-13):**
  - `hf_release_verify.py --full --library-revision sigir2027-verified-v5-1 --graph-revision sigir2027-verified-v5-1` → **`PASS=10, UNKNOWN=0, FAIL=0` (`exit_code=0`, `116/116` payload match)**.
  - Live `https://archipelago-sigir.vercel.app/` (`dpl_GQYKdvMiGFPd76Sr675gLiP42v62`) → `/api/health` confirms `release_sha=10773fbeb9ec67fa855f8ad718fcd006b1288b1f`, `concepts=631`, `candidate_passages=364` (`DIVERGENT / PARTIAL PARITY`).
- **Batch 2 Deliverables Created (All Pending Owner Sign-Off A–F):**
  - `docs/remediation/BATCH2_OWNER_DECISION_PACKAGE.md` (Decisions A–F + Corrected 14-Step D14–D18 sequence)
  - `GRAPH_VALIDATION_PROTOCOL.md` (Master Deliverable #9 + 6-dim Kùzu/FIX07 evidence coverage & OKF isolation)
  - `docs/remediation/BATCH2_CORPUS_RECONCILIATION_PLAN.md` (`105` vs `80` vs `18` vs `43`, `17,900` `document_id`, `65/75` attribution, `19`-source rights backlog vs campaign policy vs Pearson Option C)
  - `docs/remediation/BATCH2_DOMAIN_ONTOLOGY_CROSSWALK.md` (`5` domain schemes, `14` aliases, `Distributed Systems` `1,607`, `3` absent + `4` zero-staged domains)
  - `docs/remediation/BATCH2_EVALUATION_QUALIFICATION_REPORT.md` (D10 36Q / Day-6 36Q / Protected 50Q separation, leakage matrix, corrected 14-step D14–D18 roadmap)
  - `docs/remediation/BATCH2_SECURITY_PRIORITY_MATRIX.md` (30 Cloudflare findings mapped P0 `12 HIGH` / P1 `15 MEDIUM` / P2 `3 LOW`)
  - `docs/remediation/BATCH2_DEPLOYMENT_PARITY_REPORT.md` (Live Vercel, Git branch isolation, Supabase read-only & HF parity receipts)
  - `docs/remediation/BATCH2_CHANGE_AND_AUTHORIZATION_MATRIX.md` (Change targets, rollback anchors, 16-item prohibition check & owner sign-off ledger)
