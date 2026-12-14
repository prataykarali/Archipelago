# Security Stabilization Report

**Status:** `BATCH_B_HIGH_SUBSET_CLOSED — REMAINING_CLOUDFLARE_FINDINGS_LOGGED`

## 1. Security Controls Fixed & Contract-Tested (`9e76f16`)
Verified by `tests/contract/test_stabilization_contracts.py` (`5/5` pass) and `Cloudflare Security Auditor`:

| ID | Control Closed | Implementation Evidence |
| --- | --- | --- |
| `AUTH-001` | Pearson bookshelf manifest auth & open-access gate + `subscription_id` scrub | `host_inference/hostapp/routes/library.py:385-395` |
| `SEC-001` | Removed hardcoded fallback Pearson subscription UUID literal | `archipelago/resolver/pearson.py:181-190` (`PEARSON_SUBSCRIPTION_ID` env / empty omit) |
| `FIND-001` / `002` / `008` | Strict HTTPS + hostname verification + `hf://` traversal rejection + `is_relative_to` check | `archipelago/resolver/huggingface.py:196-315` |
| `FIND-003` | Strict `https` + `.pearson.com` hostname parse validation | `archipelago/resolver/pearson.py:160-180` |
| `FIND-004` | PDF local lookup containment (`resolve().is_relative_to(pdf_root)`) | `archipelago/inference/routes_page_view.py:298-303` |
| `FIND-005` | Dropped raw untrusted key spread (`dict(normalized)`) | `archipelago/inference/evidence_contract.py:191-192` |
| `XSS-01` | Removed `on*` inline-cite-btn bypass; stripped `svg/animate/set`; delegated `data-cite-idx` clicks | `host_inference/ui/js/01--hide-welcome-with-transitio.js` & `ui/chat/js/` |
| `XSS-02` | DOM `textContent` error box + URL scheme validation prior to `window.open()` | `host_inference/ui/js/21-generate-roadmap.js` & `ui/chat/js/` |
| `CITE-01` / `SCRUB-01` | Escaped citation brackets + stripped orphan `[S#]` tags synced with `payload["citations"]` | `part03_render.py`, `response_scrubber.py`, `answer.py` |
| `SEC-005` | Excluded `.git/**`, `**/*.sqlite3`, `.env*`, backups across both Vercel services | `vercel.json:11,22` |

## 2. Remaining Live-Serving Security Findings (Verified by `Cloudflare Security Auditor`)
1. **HIGH — Static HTML shell bypass (`host_inference/hostapp/routes/static.py:98-113`):** Direct requests to `/index.html`, `academic_graph.html`, `librarian.html` bypass `pages.py` route auth gates.
2. **HIGH — Unauthenticated `/api/library/data` & closed-world filter bypass (`host_inference/hostapp/config.py:46-47`, `library.py:212-276`):** Under default `institutional` profile, `ebook_shelf` & holdings serialize unauthenticated and the `manifest["ebook_shelf"]` branch bypasses `load_dataset_inventory()`.
3. **HIGH — Server `subscriptionId` exposure & unauthenticated `routes_page_view` (`host_inference/hostapp/routes/reader.py:233,245-247,486-488,598-599`; `archipelago/inference/routes_page_view.py:37-108,163-165,208-210`):** JSON/302 responses embed `pearson_page_url` containing `subscriptionId` or lack auth checks in the legacy blueprint.
4. **MEDIUM — `HF_TOKEN` redirect forwarding (`reader.py:522-528`, `huggingface.py:152-155`):** `requests.get(..., allow_redirects=True)` with `Bearer {HF_TOKEN}` and interpolated `p_repo`/`p_rev`.
5. **MEDIUM — Quiz UI inline `onclick` quoting & CSP `'unsafe-inline'` (`21-generate-roadmap.js:133,142`; `middleware.py:54`):** Practice quiz answer prefix check still uses inline `onclick`.
6. **MEDIUM — CSRF & global rate-bucket `.clear()` (`middleware.py:180-195`, `host_research/app.py:354-358`, `security.py:917-919`):** Origin header waives CSRF token in `host_inference`, `host_research` omits `X-CSRF-Token`, and `RateLimiter` clears all buckets on `MAX_TRACKED_BUCKETS`.

## 3. Secret Scan Discipline
All newly written reports, manifests, and tests contain zero credentials, tokens, passwords, or raw Pearson `subscription_id` UUIDs.
