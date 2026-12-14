# Deployment Parity & Vercel Verification Report

**Live Website URL:** `https://archipelago-sigir.vercel.app/`  
**Active Deployment ID:** `dpl_Hm6XUboVqbEaY9emk4p4KRScBJYE` (`https://archipelago-sigir-igka0pkgg-sigir1.vercel.app`, aliased to `https://archipelago-sigir.vercel.app`)  
**Previous Rollback Point:** `dpl_GQYKdvMiGFPd76Sr675gLiP42v62` (`https://archipelago-sigir-552dpc5k4-sigir1.vercel.app`, `10773fbeb9ec67fa855f8ad718fcd006b1288b1f`)  
**Duplicate Preview Cleanup:** Deleted earlier session preview `https://archipelago-sigir-amqzlrmak-sigir1.vercel.app` (`dpl_2oHxMX3DEb9qGHqgWjBVK4R2vZM8`)  
**Status:** **`DEPLOYED_AND_PARITY_VERIFIED — OPEN_ACCESS LIVE ON SIGIR RESEARCH DEPLOYMENT`**

## 1. Live `https://archipelago-sigir.vercel.app/` Endpoint Receipts
Verified immediately after `vercel deploy --prod --scope sigir1 --yes` (commit `9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`):

| Endpoint | HTTP Status | Verified Payload Summary |
| --- | --- | --- |
| `GET /api/research/version` | `200` | `git_commit_sha = manifest_commit_sha = 9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`, `git_branch = sigir/vercel-layout-v1`, `access_profile = open_access`, `open_access_only = true`, `runtime_concepts = 631`, `hf_library_revision = 0bd19a9b115d...`, `hf_graphier_revision = 3aa89d8875c9...` |
| `GET /api/research/health` | `200` | `application_healthy = true`, **`deployment_parity_verified = true`**, `evidence_eligible = false`, `graph_qualified = false`, `model_available = true`, `external_provider_degraded = false`, explicit `v5_status` (`0` serving-eligible / `0` accepted semantic edges) |
| `GET /api/health` | `200` | `ok = true`, `release_sha = 9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`, `concepts = 631`, `candidate_passages`: `corpus_v4_3_minimum_retest_candidate` (`364` passages / `7` docs), `pearson_books = 0`, `open_access_only = true` |
| `GET /api/research/eval-suites` | `200` | Aggregate metadata only (`protected_50q.qualification_gate = "NOT_QUALIFIED"`, `questions_exposed = false`) |
| `GET /api/library/data` | `200` | Open-access HF library catalogue (`len = 544,326` bytes, zero `subscription_id` exposure) |
| `GET /api/catalog/all` | `401` | Fail-closed auth gate (`missing_session`) |
| `GET /data/catalogs/pearson_bookshelf.json` | `401` | Fail-closed auth gate (`authentication_required`, zero `subscription_id` leak) |
| `POST /api/chat` (unauthenticated) | `401` | Fail-closed auth gate (`missing_session`) |
| `GET /`, `/library`, `/research` | `200` | Live HTML delivery confirmed |

## 2. Branch & Deployment Hygiene Check
- **Local Git Branches (`2` only):** `sigir/vercel-layout-v1` (active research) and `codex/blue-research-v2` (`4b03826`, untouched).
- **Remote Branches (`--no-merged` into `sigir/vercel-layout-v1`):** `origin/session3-stable`, `origin/codex/blue-research-v2`, `origin/main`, `origin/research_metadata_enrichment_engine`, `origin/fix_chat_ui_loop`, `origin/sigir/d12-recovery`, `origin/sigir/d9-figures-manuscript-part`, `origin/sigir/d9-scientific-manuscript-sprint`, `origin/sigir/d9-stats-repro-part`, `origin/sigir/swarm-c-evaluation-manuscript`, `origin/sigir/swarm-d-campus-assessment`. Preserved per safety rules (unmerged history cannot be deleted on remote without explicit confirmation per branch).
- **`blue.vercel.app` & `origin/session3-stable`:** Strictly untouched (`4c8f6e901fd6a70a01ce085d9581795e681e7a95`).
