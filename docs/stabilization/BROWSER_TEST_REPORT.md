# Browser & UI Test Report

**Status:** `LIVE_SITE_VERIFIED_ON_ARCHIPELAGO_SIGIR_VERCEL_APP` (Auth-Gated Routes Redirect Cleanly)

## 1. Live Browser Verification on `https://archipelago-sigir.vercel.app/` (`15daceb4`)
- **Host-Verified Origin (`BROWSER_HOST_FACTS`):**
  - `visited_origins: https://archipelago-sigir.vercel.app`
  - `blocked_origins: none`
  - `latest_screenshot: /home/pratay-karali/.gemini/antigravity/brain/7d8b48c4-2805-4dd7-8a1e-6309dea36642/browser_evidence/15daceb4-b233-4460-b417-fbf68e3c4e38/final_step_14.png`
- **Route Results (Desktop `1280x800` & Mobile `390x844`):**
  - **`/` (Landing Page):** HTTP `200`, title `"Archipelago — Built for the Curious"`, renders clean hero, navigation (`Chat`, `Library`, `Sign In`), CTAs (`Enter the chat`, `Library details`, `Librarian Space`, `Research`), partner portals (`IEMCRP`, `UEMK OPAC`, `IEEE Xplore`, `Pearson eLibrary`, `Indian Journals`), and footer. Zero console errors, zero failed requests, and zero horizontal overflow at `390x844`.
  - **`/library`:** Redirects unauthenticated users to `/login?next=/library` (`200`, `"Sign in — Archipelago"`). Expected `GET /api/auth/me -> HTTP 401`, zero 5xx or console errors.
  - **`/research`:** Serves HTTP `200` (`"Research — Archipelago Research"`), then redirects client-side to `/login?next=%2Fresearch` when `GET /api/auth/me` returns `401`. Zero 5xx or console errors.
  - **`/graph`:** Redirects directly to `/login?next=/graph` (`200`), zero 5xx or console errors.
  - **`/chat`:** Redirects directly to `/login?next=/chat` (`200`), zero 5xx or console errors.

## 2. Layer 4 Offline WSGI UI Contract Tests (`tests/browser/test_research_ui.py`)
- Executed via `pytest -q tests/browser/test_research_ui.py` (`ARCHIPELAGO_AUTH_REQUIRED=0`):
  - `/`, `/chat`, `/library`, `/research`, `/academic/graph`, `/api/research/version`, `/api/research/health`, `/api/research/eval-suites` all return `200`; `/graph` returns `302` -> `/academic/graph` (PASS; `1` local Chromium Playwright test skipped when binary unavailable locally).
