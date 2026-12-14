# Remaining Blockers & Owner Decision Register

1. **Vercel Preview Environment Scoping (Operational Blocker — Required for Live Preview Testing):**
   - *Symptom:* Preview URL `https://archipelago-sigir-amqzlrmak-sigir1.vercel.app` fails with `RuntimeError: Release blocked: Supabase project is not Research Staging` (`vercel_wsgi.py:34`) and redirects browsers to Vercel Deployment Protection SSO.
   - *Owner Action:* Scope the `18` existing Staging-safe env vars on `sigir1 / archipelago-sigir` to `Preview` in Vercel Dashboard (plus configure a preview bypass token or reviewer test account).
2. **Batch 2 Owner Decisions A–F (`docs/remediation/BATCH2_OWNER_DECISION_PACKAGE.md`):**
   - Decision A (**Path B** recommended), Decision B (`CANONICAL_DOMAINS` + `Distributed Systems`), Decision C (`document_id` / bibliographic recovery), Decision D (**D1** rights hold + Pearson Option C), Decision E (**Option E2** Stage A `300`-slot human adjudication), Decision F (`30` security findings priority matrix).
3. **Remaining `Cloudflare Security Auditor` HIGH/MEDIUM Fixes:**
   - Gate `static.py:98-113` (`index.html`, `academic_graph.html`, `librarian.html`); remove `/api/library/data` from unauthenticated `PUBLIC_API` when in `institutional` profile & apply closed-world filter to `manifest["ebook_shelf"]` (`library.py:230-276`); redact `subscriptionId` from `/api/page-view`, `/api/reader/info`, `/papers/`, and `routes_page_view.py`; remove inline quiz `onclick` (`21-generate-roadmap.js:133`); tighten `HF_TOKEN` redirect forwarding, CSRF `X-CSRF-Token` checks, and `RateLimiter` bounded eviction (`security.py:917-919`).
4. **Codebase Discrepancies Identified by `Goldfish Codebase Auditor`:**
   - Sync `payload["response_status"]`/`response_mode` when `stream_chat` hits `bounded_without_passages` (`host_inference/engine/answer.py:767-773`).
   - Guard split `[STREAM_META:` across chunks (`host_inference/hostapp/routes/chat.py:809`).
   - Add explicit `PyYAML` dependency pin in requirements for `qualify_50q.py` / `run_36q.py` / `run_24q.py`.
   - Update or triage the `5` pre-existing stale-expectation unit tests (`test_reader_gateway.py`, `test_host_inference_pages.py`) and broader repo mypy (`1,137` errors) / legacy test debt.
5. **Local Browser Headless Chromium & HF `doc_drift`:**
   - Local headless Chromium binary fails to launch (`PLAYWRIGHT_CHECK rc=1`); run Playwright live smoke checks inside CI or with system Chromium installed.
   - Pinned HF `main` retains `2` pre-existing `README.md` `UNKNOWN` `doc_drift` checks (`hf_release_verify.py`); candidate `sigir2027-verified-v5-1` is `10 PASS / 0 UNKNOWN / 0 FAIL`.
