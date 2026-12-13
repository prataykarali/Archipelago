# Batch 2 Deployment Parity Report

- **Date:** 2026-12-13 (UTC+05:30)
- **Active Research Checkout:** `/home/pratay-karali/Desktop/archipelago` on `sigir/vercel-layout-v1` @ `2933733` (`2933733496766caf2c4ab74a36ec30e437bef10a`)
- **Production Branch (`origin/session3-stable`):** `4c8f6e901fd6a70a01ce085d9581795e681e7a95` (strictly isolated, untouched)
- **Blue Branch (`codex/blue-research-v2`):** `4b038263ac9490e6078aadade7a844a2cc75e844` (strictly isolated, untouched)
- **Status:** **READ-ONLY VERIFICATION COMPLETE — LIVE DEPLOYMENT IS `READY` BUT `DIVERGENT / PARTIAL PARITY`**
- **Action Constraint:** Zero Vercel deployments, project relinks, env mutations, HF pinned uploads, or Supabase changes were performed in Batch 2.

---

## 1. Cross-Surface Identity & Parity Matrix

| Surface | Verified Identifier / Commit / Revision | Data / Graph / Access Payload | Parity Verdict vs `sigir/vercel-layout-v1` (`2933733`) | Verification Receipt |
|---|---|---|---|---|
| **Local Research Repo (`sigir/vercel-layout-v1`)** | `2933733` (ahead 41 of `origin/sigir/vercel-layout-v1`, 7 Batch 1 commits from `fe059e0`) | Pinned HF `host_inference/hf_revision.py` (`0bd19a9b...` / `3aa89d88...`); Batch 1 G-A/B/D fixes, exact-page `#page=N` redirects, silent `AI & Machine Learning` fallback removal | **Baseline Reference (Research HEAD)** | `git rev-parse HEAD` & `git log -n 8` |
| **Live Vercel (`https://archipelago-sigir.vercel.app/`)** | Deployment `dpl_GQYKdvMiGFPd76Sr675gLiP42v62` (`archipelago-sigir` / `sigir1`, CLI snapshot `meta: null`, `readyState: READY`, `target: production`); runtime `release_sha = 10773fbeb9ec67fa855f8ad718fcd006b1288b1f` | `/api/health`: `mode: inference-only`, `access_profile: open_access`, `open_access_only: true`, `pearson_books: 0`, `concepts: 631`, `graph_version: 939cc30a68cb`, `candidate_passages: 364` / `7` docs (`corpus_v4_3_minimum_retest_candidate`, `supabase_storage`, sha `9fef26a6...`); `/api/library/data`: `105` `sigir2027_verified_v5` HF PDFs (`33` books + `72` papers); `/api/catalog/all`: `401` | **DIVERGENT / PARTIAL PARITY** (`10773fb` is on `origin/main`, NOT an ancestor of `sigir/vercel-layout-v1`; serves V4.3 candidate passages + 631 OKF concepts rather than V5 corpus/Kùzu or Batch 1 code fixes) | Re-verified 2026-12-13 via `vercel inspect --json`, `GET /api/health`, and [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md) |
| **Local `.vercel/repo.json` Project Link** | `prj_yVvxBExHYiLa67oqnABK2vW9FfCS` (`archipelago`, `team_MYgmprJMXuVV1rVJEaZxbOPr`) | `vercel project ls` / `vercel env ls` return `403 "Not authorized"` under CLI user `narcist841-6395` (`sigir1`) | **DIVERGENT / LINK BLOCKER** (local metadata linked to legacy team project, not `sigir1/archipelago-sigir`) | [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L27-L30) |
| **Production Branch (`origin/session3-stable`)** | `4c8f6e901fd6a70a01ce085d9581795e681e7a95` (`origin/HEAD`) | Production codebase prior to SIGIR research remediation | **ISOLATED (INTENTIONAL)** | `git rev-parse origin/session3-stable` |
| **Blue Branch (`codex/blue-research-v2`)** | `4b038263ac9490e6078aadade7a844a2cc75e844` (merge-base w/ HEAD `ef4e7779...`) | Separate research enrichment workstream | **ISOLATED (INTENTIONAL)** | `git rev-parse codex/blue-research-v2` |
| **HF Pinned Release (`main` & `sigir2027-layout-v1`)** | `Library_books`: `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`; `graphier`: `3aa89d8875c9ad673ee86c39b76fb15b57399efe` | `23,352` passages (`80` sources, `13,504` dev-staged, `9,848` quarantined, `0` serving-eligible); Kùzu `22,987` concepts / `78,828` pairs / `0` accepted semantic edges; `105` declared PDFs | **PINNED & INTACT** (`doc_drift` active on legacy `README.md` in `RELEASE_VERIFIER_FULL.json`) | Live HF API `list_repo_refs` + `hf_release_verify.py --full` |
| **HF Candidate Branch (`sigir2027-verified-v5-1`)** | `Library_books`: `1a6fb1f43f9f6735019521125f3d2cbf9f6e7bc8`; `graphier`: `57b2e7931541950b526b5967bf9c2532b0154adf` | Cleaned `SHA256SUMS.json` (`116/116` payload match, `0` skipped), `SHA256SUMS.previous.json` preserved byte-for-byte, external `.sha256` receipt | **VERIFIED CANDIDATE — NOT PINNED** (`PASS=10, UNKNOWN=0, FAIL=0` re-verified in Batch 2) | Re-run `/tmp/batch2_candidate_verifier.json` & [CANDIDATE_BRANCH_SHAS.json](file:///home/pratay-karali/Desktop/archipelago/docs/releases/v5/checksums/CANDIDATE_BRANCH_SHAS.json) |
| **Supabase Production (`Archipelago`)** | Project Ref `spllaastejfwclllfndp` (`ap-southeast-2`, Postgres `17.6.1.166`) | `20` public tables (all `rls_enabled: true`); advisors: `rls_enabled_no_policy` (31 tables), `auth_leaked_password_protection` disabled (`WARN`) | **UNMODIFIED (READ-ONLY)** | [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L47-L52) |
| **Supabase Staging (`Archipelago Research Staging`)** | Project Ref `edokbtmhztkhndmxetpy` (`us-east-1`, Postgres `17.11.0.003`) | `9` public tables (all `rls_enabled: true`); advisors: `rls_enabled_no_policy` (19 tables), `auth_leaked_password_protection` disabled (`WARN`) | **UNMODIFIED (READ-ONLY)** | [VERCEL_DEPLOYMENT_VERIFICATION.md](file:///home/pratay-karali/Desktop/archipelago/VERCEL_DEPLOYMENT_VERIFICATION.md#L47-L52) |

---

## 2. Live Verification Receipt (Batch 2 Re-Verification, 2026-12-13)

### 2.1 Live Vercel HTTP & CLI Check (`task-431`)
- `vercel inspect https://archipelago-sigir.vercel.app --json` (`rc = 0`):
  - `id`: `dpl_GQYKdvMiGFPd76Sr675gLiP42v62`
  - `name`: `archipelago-sigir`
  - `url`: `archipelago-sigir-552dpc5k4-sigir1.vercel.app`
  - `target`: `production`, `readyState`: `READY`
  - `aliases`: `archipelago-sigir.vercel.app`, `archipelago-sigir-sigir1.vercel.app`
- `GET https://archipelago-sigir.vercel.app/api/health` (`200 OK`):
  - `release_sha`: `10773fbeb9ec67fa855f8ad718fcd006b1288b1f`
  - `concepts`: `631` (`graph_version`: `939cc30a68cb`)
  - `candidate_passages`: `loaded=true`, `count=364`, `document_count=7`, `corpus_version="corpus_v4_3_minimum_retest_candidate"`, `source="supabase_storage"`, `checksum_verified=true` (`9fef26a62f23e86bb47eb62d9818b5de36b9bd0b6a1d263ac830efebde6c031b`)
- Unknown live items (cannot inspect without `sigir1` project env access / authenticated browser session):
  - Runtime environment variable values on `archipelago-sigir` (`ARCHIPELAGO_AUTH_REQUIRED`, `HF_LIBRARY_REVISION`, `HF_TOKEN`, Supabase URL routing between Prod vs Staging): **UNKNOWN** (`vercel env ls` blocked by legacy `.vercel/repo.json` project mismatch).
  - End-to-end authenticated `/api/chat`, `/api/page-view`, `/read`, and `/api/catalog/all` responses on `archipelago-sigir`: **UNVERIFIED IN BATCH 2** (`401` enforced on unauthenticated `/api/catalog/all`).

### 2.2 Candidate HF Release Re-Verification (`task-392`)
Command run read-only in Batch 2:
```bash
python3 scripts/ops/hf_release_verify.py --full \
  --library-revision sigir2027-verified-v5-1 \
  --graph-revision sigir2027-verified-v5-1 \
  --json /tmp/batch2_candidate_verifier.json
```
Observed output (`exit_code = 0`, `PASS=10 UNKNOWN=0 FAIL=0`):

| Repo | Check | Status | Observed Detail |
|---|---|---|---|
| `Prataykarali/Library_books` | `pinned_main_intact` | `PASS` | `main == 0bd19a9b115d` |
| `Prataykarali/Library_books` | `candidate_revision` | `PASS` | `sigir2027-ve matches sigir2027-verified-v5-1` (`1a6fb1f43f9f6735019521125f3d2cbf9f6e7bc8`) |
| `Prataykarali/Library_books` | `tree` | `PASS` | `529 files, 0.81 GB` |
| `Prataykarali/Library_books` | `sha256sums` | `PASS` | `116/116 payload all files match (0 skipped)` |
| `Prataykarali/Library_books` | `frozen_corpus` | `PASS` | `sha256 matches, 23352 passages` |
| `Prataykarali/graphier` | `pinned_main_intact` | `PASS` | `main == 3aa89d8875c9` |
| `Prataykarali/graphier` | `candidate_revision` | `PASS` | `sigir2027-ve matches sigir2027-verified-v5-1` (`57b2e7931541950b526b5967bf9c2532b0154adf`) |
| `Prataykarali/graphier` | `tree` | `PASS` | `543 files, 7.77 GB` |
| `Prataykarali/graphier` | `sha256sums` | `PASS` | `116/116 payload all files match (0 skipped)` |
| `Prataykarali/graphier` | `embeddings` | `PASS` | `matrix 13504x768 (<f4)` |

---

## 3. Blockers & Pre-Conditions Before Promoting Parity

1. **Research corpus & serving gates (Decisions A–E):** `0/23,352` V5 passages are serving-eligible or evidence-qualified today, and `0` semantic edges are accepted. Deploying V5 data to a public URL before Phase B–D gates pass would violate attribution (`65/80` missing title+URL, `75/80` missing author) and campaign holds.
2. **Security P0 blockers (Decision F):** The `12 HIGH` security findings (`AUTH-001` Pearson bookshelf JSON exposure, `XSS-01`, `XSS-02`, `SCRUB-01`, `CITE-01`, `FIND-001`–`005`, `AUTH-002`, `AUTH-003`) should be remediated before exposing a new public research deployment.
3. **Vercel project linking & GitHub SHA provenance:** Local `.vercel/repo.json` points to the legacy `403` project (`prj_yVvxBExHYiLa67oqnABK2vW9FfCS`) while `archipelago-sigir` (`sigir1`) shows `meta: null`. Re-linking local preview metadata to `sigir1/archipelago-sigir` (explicitly NOT production `session3-stable`) and connecting a Staging Supabase project (`edokbtmhztkhndmxetpy`) will allow verifiable Git SHA parity without guessing.
4. **CSP vs HF Spaces iframe (`Decision` note):** `host_inference/hostapp/middleware.py:58` does not allow `https://*.hf.space` in `frame-src` (per [SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md](file:///home/pratay-karali/Desktop/archipelago/docs/sigir/SIGIR_2027_READINESS_CHECKLIST_AND_ROADMAP_REVIEW.md#L118)). Wait for owner approval before expanding CSP `frame-src`.
