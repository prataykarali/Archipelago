# Archipelago SIGIR 2027 — Stabilization Changelog

**Branch:** `sigir/vercel-layout-v1` | **Pre-Stabilization Rollback Tag:** `stabilization-pre-9ee97ab` (`9ee97ab3897046605a0c27d4b324cd876a9be758`)

## Commits & Deployments

1. **`9ee97ab3897046605a0c27d4b324cd876a9be758`** — Batch 2 owner decision package & read-only audit reports (`GRAPH_VALIDATION_PROTOCOL.md`, `docs/remediation/BATCH2_*.md`). Tagged cleanly as `stabilization-pre-9ee97ab`.
2. **`9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`** — **Batch B+C Code, Security Hardening & Continuous Testing Infrastructure** (31 files changed: `/api/research/{version,health,eval-suites}`, `AUTH-001`, `SEC-001`, `FIND-001..005/008`, `XSS-01/02`, `SCRUB-01`, `CITE-01`, `SEC-005`, `response_status`, chunk buffering & `STREAM_INCOMPLETE`, domain `'unknown'` fallback, contract/browser/eval runners, CI gate updates).
3. **`cafac00`** — Initial stabilization report bundle, pinned `host_inference/release_manifest.json` (`git_commit_sha=9e76f16`), `SIGIR_2027_DEMO_PAPER_ORCHESTRA_PLAN.md`, and local evaluation run receipts.
4. **Live Deploy to `https://archipelago-sigir.vercel.app/` (`dpl_Hm6XUboVqbEaY9emk4p4KRScBJYE`)** — Built and aliased commit `9e76f16` (with pinned `host_inference/release_manifest.json`) directly to `https://archipelago-sigir.vercel.app/`, verified live endpoint parity (`deployment_parity_verified: true`) and live browser rendering (`15daceb4`), and deleted duplicate session preview `archipelago-sigir-amqzlrmak-sigir1.vercel.app`.
5. **Final Docs Update Commit** *(local on `sigir/vercel-layout-v1`, no push)* — Updated `DEPLOYMENT_PARITY_REPORT.md`, `BROWSER_TEST_REPORT.md`, `END_TO_END_ACCEPTANCE_REPORT.md`, and `STABILIZATION_CHANGELOG.md` with live `archipelago-sigir.vercel.app` & remote branch hygiene receipts.
