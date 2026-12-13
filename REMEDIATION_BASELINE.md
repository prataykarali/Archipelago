# Archipelago — Remediation Baseline

**Recorded:** 2026-12-13 (UTC+05:30)  
**Repository:** `/home/pratay-karali/Desktop/archipelago` (`https://github.com/prataykarali/Archipelago.git`)  
**Research Branch:** `sigir/vercel-layout-v1`  
**Production Branch:** `origin/session3-stable` (`origin/HEAD` → `origin/session3-stable`)  
**Baseline Code Commit (before Batch 1 edits):** `fe059e0c24b6b6f3de54130d77cca1e0522bbd57` (`docs(release): G-A/G-B/G-D receipt — CI, checksums, day6 exclusions, vercel UNKNOWN`)  
**Previous Code Commit (`c5e0012`):** `c5e0012275123846caf773d9d41b966107ae684d` (`fix(release): type the per-label summary so mypy is clean`)

---

## 1. Source Control & Rollback State

| Item | Verified Value |
|---|---|
| Active research branch | `sigir/vercel-layout-v1` |
| Pre-Batch-1 baseline anchor (`HEAD` at baseline start) | `fe059e0c24b6b6f3de54130d77cca1e0522bbd57` (frozen pre-Batch-1 reference commit) |
| Current Batch 1 `HEAD` | `c5dc90e91172dca36586f797faa3e7e2939e41b0` (`4` Batch 1 commits ahead of `fe059e0`: `c04eb4c`, `b996491`, `7e6615f`, `c5dc90e`) |
| `origin/sigir/vercel-layout-v1` | `d7673846ac6289c2ea08b028a58672e2b8d42093` (local is ahead by 35 commits) |
| Production branch (`origin/session3-stable`) | `4c8f6e901fd6a70a01ce085d9581795e681e7a95` (strictly isolated; no SIGIR commits) |
| Local `codex/blue-research-v2` | `4b038263ac9490e6078aadade7a844a2cc75e844` (matches `origin/codex/blue-research-v2`) |
| Working tree at baseline start | 1 untracked file: `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md` (clean otherwise) |
| Rollback tags | `d11-a4-frozen` (`3c72443`), `sigir-day0` (`7f7c4f6`), `sigir-browser-leg` (`331962e`), `sigir-auth-leg` (`84778b6`), `sigir-day6-modules` (`f663634`), `sigir-day6-wired` (`5fbaef9`), `sigir-day7` (`cd5f5ab`) |
| Local branch count | 2 (`sigir/vercel-layout-v1`, `codex/blue-research-v2`) |
| Remote branch count (`origin/*`) | 24 branches + `origin/HEAD` pointer (12 fully merged into `origin/sigir/vercel-layout-v1`, 12 with unmerged commits including `session3-stable`) |

---

## 2. Hugging Face Release Revisions (Live-Verified via HF API)

| Repository | Visibility | `main` SHA | `sigir2027-layout-v1` SHA | Pinned in `host_inference/hf_revision.py` | Payload Status |
|---|---|---|---|---|---|
| `Prataykarali/Library_books` | private | `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` | `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` | `LIBRARY_REVISION = 0bd19a9b...` | 524 total repo files (0.81 GB); 117 files in `sigir2027_verified_v5/` |
| `Prataykarali/graphier` | private | `3aa89d8875c9ad673ee86c39b76fb15b57399efe` | `3aa89d8875c9ad673ee86c39b76fb15b57399efe` | `GRAPH_REVISION = 3aa89d88...` | 543 total repo files (7.77 GB); 117 files in `sigir2027_verified_v5/` |

- Release stamp: `460654496f423d88` (policy version `FIX01H_V1`).
- Prior `hf_release_verify.py --full` at `fe059e0`: `PASS=10 UNKNOWN=0 FAIL=0 exit_code=0` (`3` skipped entries in `Library_books` due to suffixed ledger names vs unsuffixed `manifests/*.json`, and unreachable `doc_drift` check).
- Updated in Batch 1 Step 1 (`b996491`, `docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json`): `12` checks total — `PASS=10`, **`UNKNOWN=2`** (`doc_drift` on `README.md` for both repos), `FAIL=0`, `exit_code=0`.
- Candidate branch verification (`7e6615f`, `docs/releases/v5/checksums/RELEASE_VERIFIER_CANDIDATE_V5_1.json`, `sigir2027-verified-v5-1`): `10` checks total — `PASS=10`, `UNKNOWN=0`, `FAIL=0`, `exit_code=0` (`116/116` payload files match on both `Prataykarali/Library_books` @ `1a6fb1f43f9f` and `Prataykarali/graphier` @ `57b2e7931541`).

---

## 3. Local Corpus, Graph, and Evaluation Artifact Checksums (GNU `sha256sum`)

| Artifact | Verified SHA-256 |
|---|---|
| `/home/pratay-karali/archipelago_v5_runtime_stage/cumulative_passages.jsonl` | `902626255e9647212a0dd326d00b3da8a615d11bbf691a11cd0a66a93b0646e7` |
| `/home/pratay-karali/archipelago_v5_runtime_stage/private_structural_candidate_graph_05b00dabb29621f2.kuzu` | `05b00dabb29621f2db5a3035a88f05e2b6d53b573412eaefbaa5eb1869d0bd0c` |
| `/home/pratay-karali/archipelago_v5_runtime_stage/arctic_v5_safe_passages.npy` | `4aea0f9268ccab6e612d9d934352b54b722b9a107db6eda4e1c440d6e66f613e` |
| `/home/pratay-karali/archipelago_v5_runtime_stage/fix01h_passage_processing_manifest_df71639ef28821e2.json` | `df71639ef28821e2329727d82d1042c2fa4cba3f5381fb65be81073262150130` |
| `/home/pratay-karali/archipelago_v5_runtime_stage/fix07_00_semantic_quarantine_ledger_67f5eadf654cb715.json` | `67f5eadf654cb715e6e9f62a880871ef3af17d135b8fc6adf68d01209ee72e72` |
| `research/d5_sigir_evaluation/queries_heldout_50.json` | `9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a` |
| `docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv` | `c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99` |
| `tests/evaluation/golden_queries.yaml` | `50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3` |
| `docs/reports/cleansing/day6_golden_queries.json` | `a7ff57bbc7e57be193c3f1aced44964dbefa5e475c4f98eaada91c17f2685f91` |
| `host_inference/fixtures/okf_graph.json` | `9818ac0e8fd30e2e94afef67677267c0dfde09e9b87e83be7a582cd8bae42f76` |
| `host_inference/fixtures/okf_graph_v2_d14.json` | `4f6861e6131cbccd7f60fa811492b20cba77fd1012acc7aecb9607f63c5c35ac` |

---

## 4. Verified Corpus, Rights, Graph, Domain & Evaluation Baseline Counts

All counts below were independently recomputed on 2026-12-13 from raw V5 artifacts and verified against `docs/releases/v5/provenance_v5.json` and `ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md`:

| Metric | Prompt Baseline Note | Verified Baseline Measurement | Notes / Nuance |
|---|---:|---:|---|
| Declared documents (`corpus_manifest.json`) | 105 | **105** | 105 entries in `canonical_documents` |
| Ingested sources (`cumulative_passages.jsonl`) | 80 | **80** | Distinct `source_id` values with ≥1 passage |
| Ingested sources absent from declared manifest | 18 | **18** | `ingested - declared = 18` (`62` in both) |
| Declared-only PDFs (0 passages ingested) | 43 | **43** | `declared - ingested = 43` |
| Total ingested passages | 23,352 | **23,352** | Verified across `cumulative_passages.jsonl` and `fix01h_passage_processing_manifest` |
| Development-staged passages | 13,504 | **13,504** | `rights_scope_disposition == CONDITIONAL_TEXT_SCOPE_REVIEW` (staged, NOT qualified) |
| Quarantined passages | 9,848 | **9,848** | `rights_scope_disposition == HOLD` |
| Passages missing `document_id` | 17,900 | **17,900** | 17,900 / 23,352 (`5,452` populated) |
| Sources missing bibliographic attribution metadata | 65 of 80 | **65 (title/url) / 75 (author+title+url)** | Exact measurement: 65 sources lack `title` and `source_url` on any passage; 75 sources lack `author` on any passage (`provenance_v5.json` records `75` for the strict `title AND author AND source_url` predicate; only 5 sources have all 3). Both figures recorded in `SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md`. |
| Rights-qualified sources (source-level staged predicate) | 61 | **61** | Distinct sources with ≥1 passage having `CONDITIONAL_TEXT_SCOPE_REVIEW` (19 sources are 100% quarantined) |
| Evidence-qualified passages | 0 | **0 (`UNMEASURED`)** | `quality_flags` empty on all 23,352; `quality_review` is `PENDING` (5,452) or `null` (17,900) |
| Serving-eligible passages | 0 | **0 (`MEASURED`)** | `production_authorized == false` on 23,352/23,352 passages |
| Kùzu `CandidateConcept` nodes | 22,987 | **22,987** | All 22,987 have `status = 'QUARANTINED'`, `production_authorized = false` |
| Kùzu `CandidatePair` nodes | 78,828 | **78,828** | Also: `EvidencePassage` 11,540; `CANDIDATE_SLOT` 945,936; `PAIR_CONTEXT` 85,125; `MENTIONED_IN` 36,560 |
| Accepted semantic edges | 0 | **0** | `fix07_00_semantic_quarantine_ledger`: 1,728 slots, `0` accepted (`approved_slots = 0`) |
| JSONL concepts (`cumulative_concepts.jsonl`) | 51,842 rows / 50,960 distinct names | **51,842 rows / 50,960 distinct lowercased names** | Distinct raw names: 51,459; Kùzu distinct lowercased names: 22,767 (22,987 raw) |
| Concept overlap (lowercased name) | 18,928 shared / 3,839 Kùzu-only / 32,032 JSONL-only | **18,928 shared / 3,839 Kùzu-only / 32,032 JSONL-only** | Matches exact set arithmetic (`18,928 + 3,839 = 22,767`; `18,928 + 32,032 = 50,960`) |
| Domain labels | 20 raw vs 12 canonical | **20 raw vs 12 canonical** | 5 exact matches, 14 proposed aliases (`approved: false`), 1 unmapped (`Distributed Systems`, 1,607 staged passages), 3 canonical domains absent (`Automata Theory`, `Compiler Design`, `Information Security`) |
| Response modes (Day-6 run) | 12 defined, 9 observed, 3 not observed *(superseded)* | **12 defined, 10 observed, 2 not observed** | Observed modes in `day6_golden_queries.json`: `{1: 5, 2: 5, 3: 2, 4: 3, 6: 3, 7: 2, 8: 1, 9: 5, 11: 8, 12: 2}` (case `n = 3` emitted `observed_mode: 8`, `template: "T7"`); only modes **`5` and `10`** were never emitted (modes `5`, `8`, and `10` had `0` expected-mode matches). |
| Day-6 historical result | 21/36 (2 contaminated) | **21/36 (`21/34` descriptive excluding #22 & #24)** | Cases #22 (Spanner TrueTime vs Q39) and #24 (Paxos vs Q49) overlap protected abstention items with inverted expectations |
| Protected evaluation set (`queries_heldout_50.json`) | 50 (38 supported, 12 unsupported) | **50 (38 supported, 12 unsupported)** | 0/38 supported questions match any V5 ingested passage; targets older `okf_graph.json` lineage |

---

## 5. CI, Deployment & Database Baseline

### 5.1 CI Suite Baseline (`docs/releases/v5/GA_GB_GD_RECEIPT.md` at `c5e0012`)
- **Ruff check**: exit 1 (306 pre-existing errors; 0 in G-A/B/D files)
- **Ruff format**: exit 1 (118 pre-existing files; 0 in G-A/B/D files)
- **Mypy**: exit 1 (1,137 pre-existing errors across 230 files; 0 in `archipelago/release`)
- **Quality gate (`scripts/quality_gate.py`)**: exit 1 (4 pre-existing gates failed)
- **Unit tests (`pytest tests/unit -q -p no:cacheprovider -k "not test_heavy_gpu"`)**: exit 1 (`159 failed, 2795 passed, 13 skipped, 22 errors` — 0 new failures vs `cd5f5ab`, 3 resolved)
- **Integration tests (`pytest tests/integration -q -p no:cacheprovider`)**: exit 1 (`5 failed, 57 passed` — unchanged)
- **Graph integrity (`scripts/validate_graph.py`)**: exit 0 (610 nodes, 1988 edges, 0 dupes, 0 broken refs on `okf_graph.json`)

### 5.2 Vercel & Supabase Baseline
- **Legacy `.vercel/repo.json` project**: `.vercel/repo.json` points to `prj_yVvxBExHYiLa67oqnABK2vW9FfCS` (`archipelago`, org `team_MYgmprJMXuVV1rVJEaZxbOPr`), which returns `403 "Not authorized"` for `narcist841-6395` (`sigir1`).
- **Live SIGIR Vercel Deployment (`https://archipelago-sigir.vercel.app/`)**: Verified via `vercel inspect` (`sigir1` team) and live HTTP endpoints: `id = dpl_GQYKdvMiGFPd76Sr675gLiP42v62`, `readyState = READY`, `meta = null` (CLI-deployed snapshot), `/api/health` reports `release_sha = 10773fbeb9ec67fa855f8ad718fcd006b1288b1f` (not an ancestor of `sigir/vercel-layout-v1`), `concepts = 631` (`graph_version = 939cc30a68cb`), `candidate_passages = 364` (`corpus_v4_3_minimum_retest_candidate`), and `/api/library/data` serves 105 `sigir2027_verified_v5/documents/...` paths. **Deployed parity with Batch 1 `sigir/vercel-layout-v1` is therefore DIVERGENT (not yet deployed)**.
- **Supabase Projects (verified read-only via `supabase_mcp`)**:
  - `spllaastejfwclllfndp` (`Archipelago`, `ap-southeast-2`, `ACTIVE_HEALTHY`, Postgres `17.6.1.166`): 20 `public` tables, all with `rls_enabled: true`.
  - `edokbtmhztkhndmxetpy` (`Archipelago Research Staging`, `us-east-1`, `ACTIVE_HEALTHY`, Postgres `17.11.0.003`): 9 `public` tables, all with `rls_enabled: true`.
