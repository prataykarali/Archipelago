# Browser & UI Test Report

**Status:** `OFFLINE_UI_CONTRACTS_PASS — LOCAL_CHROMIUM_UNAVAILABLE — PREVIEW_SSO_BLOCKED`

## 1. Layer 4 Offline WSGI UI Contract Tests (`tests/browser/test_research_ui.py`)
Executed via `pytest -q tests/browser/test_research_ui.py`:
- **`/` (Landing):** HTTP `200` (PASS)
- **`/chat` (Research Chat UI, `ARCHIPELAGO_AUTH_REQUIRED=0`):** HTTP `200` (PASS)
- **`/library` (Library Catalogue):** HTTP `200` (PASS)
- **`/research` (Research Portal):** HTTP `200` (PASS)
- **`/academic/graph` (Graph UI):** HTTP `200` (PASS)
- **`/graph` redirect contract:** HTTP `302` -> `/academic/graph` (PASS)
- **`/api/research/version`, `/api/research/health`, `/api/research/eval-suites`:** HTTP `200` JSON contracts verified (PASS)
- **`test_live_preview_playwright_smoke`:** `SKIPPED` when `ARCHIPELAGO_PREVIEW_URL` unset (or when headless Chromium binary fails to launch locally, `rc=1`).

## 2. Live Vercel Preview Browser Check (`c9f77fa9`)
- **Target:** `https://archipelago-sigir-amqzlrmak-sigir1.vercel.app/`
- **Host-Verified Navigation (`BROWSER_HOST_FACTS`):**
  - `visited_origins: https://vercel.com`
  - `blocked_origins: none`
  - `latest_screenshot: /home/pratay-karali/.gemini/antigravity/brain/7d8b48c4-2805-4dd7-8a1e-6309dea36642/browser_evidence/c9f77fa9-169b-4c40-816e-27783674b415/final_step_2.png`
- **Observed Result:** **BLOCKED_BY_VERCEL_DEPLOYMENT_PROTECTION** — unauthenticated browser requests to the preview deployment redirect to Vercel SSO login (`https://vercel.com/login?next=%2Fsso-api...`). In addition, server logs show preview env vars must be scoped on Vercel before the underlying Flask app boots (see `DEPLOYMENT_PARITY_REPORT.md`).
