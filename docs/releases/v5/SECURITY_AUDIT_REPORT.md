# Archipelago V5 Security Audit Report

**Audit Framework:** `cloudflare/security-audit-skill` (4-phase)  
**Branch:** `sigir/vercel-layout-v1`  
**Source Artifact:** `docs/releases/v5/SECURITY_AUDIT_REPORT.json`  
**Audit Date:** 2026-12-13  

---

## 1. Executive Summary

- **Candidate Findings:** `30`
- **Confirmed Findings:** `30`
- **Severity Breakdown:**
  - **HIGH:** `12` (`AUTH-001`, `AUTH-002`, `AUTH-003`, `FIND-001`, `FIND-002`, `FIND-003`, `FIND-004`, `FIND-005`, `XSS-01`, `XSS-02`, `SCRUB-01`, `CITE-01`)
  - **MEDIUM:** `15` (`AUTH-004`, `AUTH-005`, `AUTH-006`, `AUTH-007`, `SEC-001`, `SEC-002`, `SEC-003`, `SEC-004`, `FIND-006`, `FIND-007`, `FIND-008`, `FIND-009`, `XSS-03`, `CSP-01`, `REDIR-01`)
  - **LOW:** `3` (`AUTH-008`, `SEC-005`, `FIND-010`)
- **Origin Classification (Batch 1 vs Pre-existing):**
  - **26 findings** are purely **pre-existing** across `host_inference`, `host_research`, `ui/chat`, `archipelago/resolver`, `archipelago/inference`, `vercel.json`, `data/catalogs/pearson_bookshelf.json`, and Supabase project configuration.
  - **4 findings** (`AUTH-007`, `SEC-001`, `FIND-004`, `FIND-007`) have **pre-existing** root causes that directly interact with or are surfaced along the Batch 1 (`b996491`) exact-page redirect path in `archipelago/inference/routes_page_view.py` (`L163-165`, `L208-210`) and `archipelago/resolver/pearson.py` (`L135-146`, `L244-305`) *(interaction with `b996491` inferred from commit subject `exact-page redirects` and `routes_page_view.py:190-193`)*.

### Zero Secret Leakage Statement (Batch 1 Commits)

**Zero secret leakage occurred in Batch 1 commits (`c04eb4c`, `b996491`).**  
- `c04eb4c` (`docs(remediation): record verified pre-remediation baseline and changelog`) is documentation-only and introduces no credentials, tokens, `.env` files, or secret material.  
- `b996491` (`fix(release,links): finish G-A/B/D doc_drift, ledger rename reconciliation, 8-tier provenance, and exact-page redirects`) introduces no API keys, JWTs, passwords, or hardcoded secrets.  
- All secret/identifier exposures identified in this audit (`SEC-001` fallback `subscription_id` in `archipelago/resolver/pearson.py:184`, `SEC-002` catalog entries in `data/catalogs/pearson_bookshelf.json`, `SEC-003` / `AUTH-001` runtime propagation, and `SEC-004` browser `localStorage` JWT persistence) are **pre-existing**. All sensitive values in audit artifacts are redacted to `<REDACTED>`, and `VERCEL_DEPLOYMENT_VERIFICATION.md:30` confirms live environment variable values were neither inspected nor printed.

---

## 2. Trust Boundary Map

```text
+-----------------------------------------------------------------------------------+
| T0: Untrusted Browser / Client (ui/chat/, host_inference/ui/)                     |
| - Holds HttpOnly archipelago_token, non-HttpOnly archipelago_csrf,                |
|   and localStorage Supabase JWTs (persistSession: true) [SEC-004]                 |
| - Renders LLM markdown, roadmap errors, graph cards, and /read redirects          |
|   [XSS-01, XSS-02, XSS-03, REDIR-01]                                              |
+-----------------------------------------+-----------------------------------------+
                                          | HTTPS (CORS, Origin/Referer, CSP, Cookies)
                                          v
+-----------------------------------------+-----------------------------------------+
| T1: Vercel Edge Routing (vercel.json)                                             |
| - /librarian*, /api/librarian/*, /api/library/{koha,opac/live} -> research        |
| - /(.*) -> inference                                                              |
| - research excludeFiles omits .git/** and **/*.sqlite3 [SEC-005]                  |
+-------------------+---------------------------------------------+-----------------+
                    |                                             |
                    v                                             v
+---------------------------------------+     +-------------------------------------+
| T2a: host_inference Flask Boundary    |     | T2b: host_research Flask Boundary   |
| (host_inference/hostapp/)             |     | (host_research/app.py, storage.py)  |
| - _guard() skips non-/api/ &          |     | - Origin check skipped when empty;  |
|   non-reader paths [AUTH-001]         |     |   no X-CSRF-Token check [AUTH-003]  |
| - _check_csrf() bypasses [AUTH-004]   |     | - Process-local _REVOKED_TOKENS /   |
| - AuthGuard.required() env override   |     |   30s _AUTH_CACHE; logout misses 2  |
|   [AUTH-005]                          |     |   cookie names [AUTH-002]           |
| - Permissive CSP [AUTH-006, CSP-01]   |     | - Permissive CSP [CSP-01]           |
| - /open/<id>?direct=1 & reader proxy  |     +------------------+------------------+
|   [SEC-003, FIND-009, FIND-010]       |                        |
+-------------------+-------------------+                        |
                    |                                            |
                    v                                            |
+---------------------------------------+                        |
| T3: Core Archipelago Inference,       |                        |
|     Scrubber, Citations & Resolvers   |                        |
| (archipelago/inference/, resolver/)   |                        |
| - /api/page-view rights gate & path   |                        |
|   traversal [AUTH-007, FIND-004]      |                        |
| - evidence_contract.py [FIND-005,006] |                        |
| - pearson.py / bookshelf JSON         |                        |
|   [SEC-001, SEC-002, FIND-003, 007]   |                        |
| - huggingface.py [FIND-001, 002, 008] |                        |
| - response_scrubber.py & citations    |                        |
|   [SCRUB-01, CITE-01]                 |                        |
+-------------------+-------------------+                        |
                    |                                            |
                    v                                            v
+-----------------------------------------------------------------------------------+
| T4: Upstream Secret-Bearing & Auth Services                                       |
| - Supabase Auth & RPC (spllaastejfwclllfndp, edokbtmhztkhndmxetpy) [AUTH-008]     |
| - Hugging Face Hub API / CDN (Authorization: Bearer <REDACTED>) [FIND-002, 009]   |
| - Pearson eLibrary Viewer (?subscriptionId=<REDACTED>) [AUTH-001, SEC-001..003]   |
+-----------------------------------------------------------------------------------+
```

---

## 3. Confirmed Findings Summary Table

| ID | Severity | Category | Location (`file:line`) | Batch 1 vs Pre-existing | Title |
|---|---|---|---|---|---|
| `AUTH-001` | **HIGH** | `broken_access_control` | `host_inference/hostapp/routes/library.py:385` | Pre-existing | Unauthenticated exposure of institutional Pearson subscription IDs via `/data/catalogs/pearson_bookshelf.json` |
| `AUTH-002` | **HIGH** | `session_management` | `host_research/storage.py:91` | Pre-existing | Missing durable session revocation, timeout checks, and logout cookie coverage in `host_research` |
| `AUTH-003` | **HIGH** | `csrf` | `host_research/app.py:354` | Pre-existing | Missing CSRF token verification and Origin-omission bypass in `host_research` |
| `AUTH-004` | **MEDIUM** | `csrf` | `host_inference/hostapp/middleware.py:189` | Pre-existing | Cookie CSRF token bypass via trusted Origin/Referer/X-Requested-With and logout exemption in `host_inference` |
| `AUTH-005` | **MEDIUM** | `auth_bypass` | `host_inference/hostapp/security.py:458` | Pre-existing | `AuthGuard.required()` allows disabling authentication in production via `ARCHIPELAGO_AUTH_REQUIRED=0` |
| `AUTH-006` | **MEDIUM** | `xss_defense` | `host_inference/hostapp/middleware.py:51` | Pre-existing | Permissive CSP allows `'unsafe-inline'` scripts and broad unpinned CDN origins |
| `AUTH-007` | **MEDIUM** | `broken_access_control` | `archipelago/inference/routes_page_view.py:76` | Pre-existing *(interacts with Batch 1 `b996491` redirects)* | `PassageRightsGate` fails open in `archipelago/inference/routes_page_view.py` when unconfigured |
| `AUTH-008` | **LOW** | `auth_configuration` | `VERCEL_DEPLOYMENT_VERIFICATION.md:49` | Pre-existing | Supabase Auth leaked password protection disabled on production and staging projects |
| `SEC-001` | **MEDIUM** | `hardcoded_subscription_id_and_leakage` | `archipelago/resolver/pearson.py:184` | Pre-existing *(interacts with Batch 1 `b996491` redirects)* | Hardcoded fallback Pearson subscription ID and client-side leakage in pearson resolver |
| `SEC-002` | **MEDIUM** | `hardcoded_subscription_id` | `data/catalogs/pearson_bookshelf.json:13` | Pre-existing | Committed institutional Pearson subscription IDs and tenant URLs in catalog JSON |
| `SEC-003` | **MEDIUM** | `secret_leakage` | `host_inference/remote_cache.py:152` | Pre-existing | `pearson_page_url` leaks server-side `subscription_id` via 302 redirect URL |
| `SEC-004` | **MEDIUM** | `token_exposure` | `ui/chat/auth_bridge.js:442` | Pre-existing | Supabase bearer and refresh tokens persisted in `localStorage` and JS memory |
| `SEC-005` | **LOW** | `deployment_secret_exposure` | `vercel.json:22` | Pre-existing | `research` Vercel function `excludeFiles` omits `.git` and `sqlite3` exclusions |
| `FIND-001` | **HIGH** | `open_redirect` | `archipelago/resolver/huggingface.py:294` | Pre-existing | Substring `'huggingface.co'` check allows arbitrary scheme/host URLs (XSS/open redirect) |
| `FIND-002` | **HIGH** | `ssrf` | `archipelago/resolver/huggingface.py:241` | Pre-existing | Unsanitized `hf://` URI parsing enables HF API path traversal and unsafe URL construction |
| `FIND-003` | **HIGH** | `open_redirect` | `archipelago/resolver/pearson.py:161` | Pre-existing | Substring check on `existing_url` in `resolve_pearson_url()` allows XSS and open redirects |
| `FIND-004` | **HIGH** | `path_traversal` | `archipelago/inference/routes_page_view.py:299` | Pre-existing *(gates Batch 1 `b996491` redirect)* | Path traversal and arbitrary file-existence oracle in `_resolve_pdf_url()` |
| `FIND-005` | **HIGH** | `unsafe_url_construction` | `archipelago/inference/evidence_contract.py:191` | Pre-existing | `retain_observations()` restores rejected unsafe URLs via `{**raw, **normalized}` |
| `FIND-006` | **MEDIUM** | `unsafe_url_construction` | `archipelago/inference/evidence_contract.py:35` | Pre-existing | Permissive prefix and HTTPS validation in `verified_url()` |
| `FIND-007` | **MEDIUM** | `unsafe_url_construction` | `archipelago/resolver/pearson.py:212` | Pre-existing *(interacts with Batch 1 `b996491` redirects)* | Unencoded parameter/fragment injection, unvalidated `reader_base_url`, and `$` regex newline bypass in `pearson.py` |
| `FIND-008` | **MEDIUM** | `path_traversal` | `archipelago/resolver/huggingface.py:199` | Pre-existing | Path traversal and glob injection in `verify_hf_repo_file()` offline fallback |
| `FIND-009` | **MEDIUM** | `ssrf` | `host_inference/hostapp/routes/reader.py:522` | Pre-existing | Unvalidated `allow_redirects=True` on authenticated HF upstream fetch in `hosted_paper()` |
| `FIND-010` | **LOW** | `unsafe_url_construction` | `host_inference/hostapp/routes/reader.py:579` | Pre-existing | Overly permissive `BOOK_ID_PATTERN` and substring matching expose Pearson subscription URLs |
| `XSS-01` | **HIGH** | `DOM/Stored XSS` | `ui/chat/js/01--hide-welcome-with-transitio.js:303` | Pre-existing | DOM/Stored XSS via `sanitizeMarkdown` `inline-cite-btn` event-handler bypass and incomplete HTML sanitization |
| `XSS-02` | **HIGH** | `Reflected DOM XSS` | `ui/chat/js/21-generate-roadmap.js:45` | Pre-existing | DOM XSS in `generateRoadmap()` via unescaped server error reflection into `innerHTML` |
| `XSS-03` | **MEDIUM** | `DOM XSS` | `ui/chat/js/16-render-personalized-graph-ca.js:130` | Pre-existing | DOM XSS via unescaped `doc_id` and HTML-decoded single-quote breakout in inline `onclick` handlers |
| `CSP-01` | **MEDIUM** | `CSP / Security Headers` | `host_inference/hostapp/middleware.py:54` | Pre-existing | Permissive CSP (`'unsafe-inline'`, broad unpinned CDNs without SRI, wildcard `https:` `img-src`) weakens XSS defense |
| `SCRUB-01` | **HIGH** | `Scrubber Bypass` | `host_inference/engine/response_scrubber.py:106` | Pre-existing | Closed-world response scrubber fails to strip removed citations from text/payload and is bypassed during live LLM streaming |
| `CITE-01` | **HIGH** | `Citation Injection` | `archipelago/inference/citations/__init__.py:18` | Pre-existing | Citation injection and validation bypass via unescaped Markdown link rendering and bare-tag-only streaming regex |
| `REDIR-01` | **MEDIUM** | `Open Redirect / Unvalidated URL Sink` | `ui/chat/reader.js:78` | Pre-existing | Unvalidated redirect and `href` URL assignment in `ui/chat/reader.js` |

---

## 4. Per-Finding Breakdown

### `AUTH-001` — Unauthenticated exposure of institutional Pearson subscription IDs via `/data/catalogs/pearson_bookshelf.json`
- **Severity:** HIGH (`broken_access_control`)
- **Location:** `host_inference/hostapp/routes/library.py:385`
- **Introduced:** Pre-existing (Day 3 / OD-2 Option C handler)
- **Attack Path:** An unauthenticated caller sends `GET /data/catalogs/pearson_bookshelf.json`. Because the path neither starts with `/api/` nor matches `_is_protected_reader_path()` in `middleware.py:205-207`, `_guard()` skips authentication and open-access checks. The handler returns raw records from `data/catalogs/pearson_bookshelf.json` containing server-only `subscription_id` values and full `reader_base_url` links with `subscriptionId` parameters, even when `ARCHIPELAGO_AUTH_REQUIRED=1` or `ARCHIPELAGO_ACCESS_PROFILE=open_access`.
- **Evidence:** `host_inference/hostapp/routes/library.py:385-396` (`@app.get("/data/catalogs/pearson_bookshelf.json")` returns `eligible_pearson_entries()`); `host_inference/library_registry.py:269-277` returns raw `LOCAL_SHELF` dicts without calling `public_book()` (`host_inference/remote_cache.py:163-164`: `Subscription ids stay on the server`); `data/catalogs/pearson_bookshelf.json:13,18` contains `"subscription_id": "<REDACTED>"` and `"reader_base_url": "https://ebooks.elibrary.in.pearson.com/wr/pdfviewer.html?subscriptionId=<REDACTED>#book/..."`.
- **Remediation:** Protect `/data/catalogs/pearson_bookshelf.json` behind `ctx.auth.principal()` when `ctx.auth.required()` is `True`, return `404` when `is_open_access_profile()` is `True`, and sanitize each entry with `public_book()` (stripping `subscription_id` and `reader_base_url`).

### `AUTH-002` — Missing durable session revocation, timeout checks, and logout cookie coverage in `host_research`
- **Severity:** HIGH (`session_management`)
- **Location:** `host_research/storage.py:91`
- **Introduced:** Pre-existing
- **Attack Path:** A staff user logs out via `host_inference` (which revokes the session in Supabase RPC) or logs out on `host_research` while authenticated via `archipelago_access_token` or `sb-access-token` cookies (or hits a different serverless instance). Because `host_research/storage.py:verify_user()` only checks an in-memory `_REVOKED_TOKENS` set and caches principals in `_AUTH_CACHE` for 30s without calling `archipelago_runtime_session_rpc` or enforcing idle/absolute lifetimes—and `host_research/app.py:632` only reads `archipelago_token` on logout—the revoked/idle token remains accepted on `host_research` routes (`/api/librarian/*`, `/api/library/opac/live`, `/api/research/topics`, `/api/auth/me`) until the Supabase JWT expires.
- **Evidence:** `host_research/storage.py:16-20,69-78,99-105` (`_AUTH_CACHE` 30s TTL and process-local `_REVOKED_TOKENS` only; no `archipelago_runtime_session_rpc` check); `host_research/app.py:403-406` reads `archipelago_token`, `archipelago_access_token`, and `sb-access-token` cookies, whereas `auth_session()` logout at lines `628-634` only revokes `Authorization` or `archipelago_token`.
- **Remediation:** Validate session state against the shared durable `archipelago_runtime_session_rpc` store in `host_research/storage.py:verify_user()`, revoke tokens durably across all three accepted cookie names on logout, and remove or bound `_AUTH_CACHE` behind the durable RPC check.

### `AUTH-003` — Missing CSRF token verification and Origin-omission bypass in `host_research`
- **Severity:** HIGH (`csrf`)
- **Location:** `host_research/app.py:354`
- **Introduced:** Pre-existing
- **Attack Path:** A same-site page or any client request omitting the `Origin` header (or originating from an allowlisted origin) submits a cookie-authenticated `POST`/`PUT`/`PATCH`/`DELETE` request to `host_research` (e.g., `POST /api/librarian/<record_type>` or `POST /api/auth/logout`). Because `host_research/app.py:354-357` only rejects requests when `Origin` is both non-empty and not in `_allowed_origins()`, and never checks `X-CSRF-Token`, `Referer`, or `Sec-Fetch-Site`, the state-changing request executes using the victim's cookies.
- **Evidence:** `host_research/app.py:354-357` (`if request.method in {"POST", "PUT", "PATCH", "DELETE"}: req_origin = request.headers.get("Origin", "").strip().rstrip("/"); if req_origin and req_origin not in _allowed_origins(): return jsonify({"error": "csrf_origin_mismatch"}), 403`), paired with cookie authentication at lines `403-406` and unauthenticated logout exemption at lines `366-370`.
- **Remediation:** Enforce session-bound `X-CSRF-Token` validation on all cookie-authenticated state-changing requests (including logout), reject cookie mutations lacking `Origin`/`Referer`, and verify `Sec-Fetch-Site` consistently with `host_inference`.

### `AUTH-004` — Cookie CSRF token bypass via trusted Origin/Referer/X-Requested-With and logout exemption in `host_inference`
- **Severity:** MEDIUM (`csrf`)
- **Location:** `host_inference/hostapp/middleware.py:189`
- **Introduced:** Pre-existing
- **Attack Path:** An attacker on a same-origin/same-site surface or an allowlisted origin (`ALLOWED_ORIGINS` or `_LIBRARIAN_ORIGIN_RE` on `/api/auth/handoff-ticket` when `VERCEL` is unset) submits a cookie-authenticated `POST`/`PATCH`/`DELETE` request without `X-CSRF-Token`. In `_check_csrf()` (`middleware.py:173-201`), omitting `X-CSRF-Token` skips HMAC validation and passes whenever `origin_trusted`, `referer_trusted`, or `X-Requested-With` is set. Additionally, `is_logout` (`/api/auth/logout`, `DELETE /api/auth/session`) skips the check altogether, and sending an arbitrary `Authorization: Bearer` header bypasses cookie CSRF validation while `_logout_response` (`auth.py:81-85`) still revokes the session cookie.
- **Evidence:** `host_inference/hostapp/middleware.py:174-195` (`if cookie_token and not has_bearer:` ... `if csrf_header:` ... `if not is_logout and not (csrf_valid or has_custom_header or origin_trusted or referer_trusted):`); `host_inference/hostapp/routes/auth.py:81-85` (`for tok in {bearer, cookie_token}: if tok: ctx.auth.end_session(tok)`).
- **Remediation:** Require `csrf_valid` (`X-CSRF-Token` verified against the session cookie) for all cookie-authenticated mutations including logout, remove `origin_trusted`/`referer_trusted`/`X-Requested-With` as CSRF-token bypasses, and do not skip cookie CSRF validation when a `Bearer` header is present if the handler also reads cookies.

### `AUTH-005` — `AuthGuard.required()` allows disabling authentication in production via `ARCHIPELAGO_AUTH_REQUIRED=0`
- **Severity:** MEDIUM (`auth_bypass`)
- **Location:** `host_inference/hostapp/security.py:458`
- **Introduced:** Pre-existing
- **Attack Path:** If `ARCHIPELAGO_AUTH_REQUIRED` is set to `0`, `false`, or `no` in the Vercel or production environment, `AuthGuard.required()` returns `False` because—unlike `archipelago/supabase_auth/part01_verify.py:57-62`—it ignores `ARCHIPELAGO_ENV=production` (set by `host_inference/vercel_wsgi.py:38`) and `VERCEL`. This causes `_resolve_principal()` to return a guest principal or bypass auth checks across `_is_protected_api`, `_is_protected_reader_path`, `AUTH_GATED_PAGES`, and `research_intelligence.py:150-157`.
- **Evidence:** `host_inference/hostapp/security.py:458-465` (`def required(self) -> bool:` checks only `ARCHIPELAGO_AUTH_REQUIRED`, returning `False` for `{"0", "false", "no"}`); compare `archipelago/supabase_auth/part01_verify.py:59-61` (`if environment in PRODUCTION_ENVIRONMENTS: return True`).
- **Remediation:** Update `AuthGuard.required()` to always return `True` when `os.getenv("VERCEL")` is set or `os.getenv("ARCHIPELAGO_ENV", "").strip().lower() in {"production", "prod"}`.

### `AUTH-006` — Permissive CSP allows `'unsafe-inline'` scripts and broad unpinned CDN origins
- **Severity:** MEDIUM (`xss_defense`)
- **Location:** `host_inference/hostapp/middleware.py:51`
- **Introduced:** Pre-existing
- **Attack Path:** If an HTML/DOM injection flaw occurs in the UI, an attacker can execute inline scripts or load arbitrary third-party scripts from unpinned CDN origins (`unpkg.com`, `cdn.jsdelivr.net`, `esm.sh`, `cdnjs.cloudflare.com`, `cdn.tailwindcss.com`) permitted by `script-src`, enabling theft of the non-HttpOnly `archipelago_csrf` cookie or authenticated API abuse.
- **Evidence:** `host_inference/hostapp/middleware.py:51-55` (`script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://unpkg.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://esm.sh; style-src 'self' 'unsafe-inline' ...`); similar policy in `host_research/app.py:315-318`.
- **Remediation:** Remove `'unsafe-inline'` from `script-src` using per-request CSP nonces or hashes, self-host or pin exact script versions with Subresource Integrity (SRI), and avoid whitelisting wildcard CDN origins.

### `AUTH-007` — `PassageRightsGate` fails open in `archipelago/inference/routes_page_view.py` when unconfigured
- **Severity:** MEDIUM (`broken_access_control`)
- **Location:** `archipelago/inference/routes_page_view.py:76`
- **Introduced:** Pre-existing *(interacts with Batch 1 `b996491` exact-page 302 redirects at `L165`, `L210`)*
- **Attack Path:** When the `archipelago.inference` app runs without `st.passage_rights_gate`, `ENV_FIX01H_MANIFEST`, or `ARCHIPELAGO_REQUIRE_RIGHTS_GATE=1` set, `rights_gate` remains `None` in `/api/page-view`, skipping `PassageRightsGate.check_passage()` and serving Kùzu passages and PDF/Pearson URLs (or issuing exact-page 302 redirects) without rights-gate enforcement or route-level authentication.
- **Evidence:** `archipelago/inference/routes_page_view.py:76-84` (`if rights_gate is None and (_os.environ.get(ENV_FIX01H_MANIFEST) or require_gate): rights_gate = PassageRightsGate.from_manifest_file(); if rights_gate is not None: ...`).
- **Remediation:** Default `ARCHIPELAGO_REQUIRE_RIGHTS_GATE` to fail-closed in production (matching `ARCHIPELAGO_FIX01H_PRODUCTION_MODE` in `state.py`) and enforce `authenticate_request` on `/api/page-view`.

### `AUTH-008` — Supabase Auth leaked password protection disabled on production and staging projects
- **Severity:** LOW (`auth_configuration`)
- **Location:** `VERCEL_DEPLOYMENT_VERIFICATION.md:49`
- **Introduced:** Pre-existing
- **Attack Path:** Users or provisioned accounts using Supabase password authentication can set passwords known to appear in public breach databases, facilitating credential-stuffing attacks against both production and staging Supabase projects.
- **Evidence:** `VERCEL_DEPLOYMENT_VERIFICATION.md:49` (`auth_leaked_password_protection disabled (WARN)` on `Archipelago` (Prod) `spllaastejfwclllfndp`), line `50` (same warning on `Archipelago Research Staging` `edokbtmhztkhndmxetpy`), and line `58` (`Enable HaveIBeenPwned leaked-password protection in Supabase Auth on both projects`).
- **Remediation:** Enable HaveIBeenPwned leaked password protection in Supabase Auth settings for both `spllaastejfwclllfndp` and `edokbtmhztkhndmxetpy`.

### `SEC-001` — Hardcoded fallback Pearson subscription ID and client-side leakage in pearson resolver
- **Severity:** MEDIUM (`hardcoded_subscription_id_and_leakage`)
- **Location:** `archipelago/resolver/pearson.py:184`
- **Introduced:** Pre-existing *(interacts with Batch 1 `b996491` exact-page redirect path at `routes_page_view.py:142-165`)*
- **Attack Path:** Any caller invoking `resolve_pearson_url()` or requesting `/api/page-view` (`archipelago/inference/routes_page_view.py:142-187`) for a Pearson title receives the institutional `subscription_id` directly in JSON (`subscription_id`, `url`, `canonical_url`, `reader_url`, `pdf_url`) or an HTTP 302 `Location` redirect, exposing the hardcoded fallback UUID committed in source control.
- **Evidence:** `L181-185`: `sub_id = (matched_book.get("subscription_id") or subscription_id or "<REDACTED>")`; `L195-209` returns `"url": target_url, "canonical_url": target_url, "reader_url": target_url, "subscription_id": sub_id` where `_reader_url` (`L24-26`) embeds `&subscriptionId={subscription_id}`. `build_reader_url()`/`resolve()` (`L244-305`) likewise embed `subscriptionId` in returned URLs.
- **Remediation:** Remove the hardcoded fallback subscription ID UUID on `L184` (require runtime configuration or fail closed) and omit `subscription_id`/`subscriptionId` from client-facing URLs and JSON payloads returned by `resolve_pearson_url()` and `/api/page-view`.

### `SEC-002` — Committed institutional Pearson subscription IDs and tenant URLs in catalog JSON
- **Severity:** MEDIUM (`hardcoded_subscription_id`)
- **Location:** `data/catalogs/pearson_bookshelf.json:13`
- **Introduced:** Pre-existing
- **Attack Path:** Anyone with repository access—or deployment artifact access, since `vercel.json` does not exclude `data/catalogs/pearson_bookshelf.json`—can extract all committed institutional Pearson subscription IDs, tenant path identifiers, and institution metadata; `pearson.py:35-39` and `remote_cache.py:61,200-202` also read this local file as a fallback.
- **Evidence:** `L3`: `"source": "Pearson eLibrary (Institute of Engineering & Management Trust)"`; `L13, L28`: `"subscription_id": "<REDACTED>"`; `L18, L33`: `"reader_base_url": "https://ebooks.elibrary.in.pearson.com/wr/...?subscriptionId=<REDACTED>#book/..."`; `L15, L30`: `"cover_url": "https://ebooks.elibrary.in.pearson.com/public/<REDACTED>/..."`.
- **Remediation:** Strip `subscription_id` and `subscriptionId` query parameters from committed `data/catalogs/pearson_bookshelf.json` and load institutional subscription IDs strictly at runtime from private Supabase storage or server environment variables.

### `SEC-003` — `pearson_page_url` leaks server-side `subscription_id` via 302 redirect URL
- **Severity:** MEDIUM (`secret_leakage`)
- **Location:** `host_inference/remote_cache.py:152`
- **Introduced:** Pre-existing
- **Attack Path:** Requesting `GET /open/<book_id>?direct=1` (`host_inference/hostapp/routes/reader.py:598-599`) issues a 302 redirect whose `Location` header contains the institutional `subscriptionId` query parameter, leaking it to browser history, client JS, and proxy logs despite `public_book()`'s invariant that subscription IDs stay on the server.
- **Evidence:** `L152-153,160`: `sub = str(book.get("subscription_id") or "").strip()`, `sub_query = f"&subscriptionId={sub}" if sub else ""`, returning `f"https://ebooks.elibrary.in.pearson.com/wr/{viewer}?version=1.0.317.1{sub_query}#book/{book.get('id')}{page_part}"`, contrasting with `L163-164` `def public_book(book: dict) -> dict: """Browser payload. Subscription ids stay on the server."""`.
- **Remediation:** Keep `subscription_id` server-side (e.g., via institutional SSO/proxy handoff without query-string `subscriptionId`) or restrict `direct=1` redirects to authenticated users with `Cache-Control: private, no-store` and `Referrer-Policy: no-referrer`.

### `SEC-004` — Supabase bearer and refresh tokens persisted in `localStorage` and JS memory
- **Severity:** MEDIUM (`token_exposure`)
- **Location:** `ui/chat/auth_bridge.js:442`
- **Introduced:** Pre-existing
- **Attack Path:** Because the app CSP allows `'unsafe-inline'` scripts and broad CDNs, any XSS payload running on the origin can read Supabase JWT `access_token` and `refresh_token` entries from `localStorage` (persisted by `persistSession: true`) as well as principal metadata in `sessionStorage`, enabling persistent session hijacking outside HttpOnly cookies.
- **Evidence:** `L441-443`: `supabase = createClient(config.url, config.publishableKey, { auth: { persistSession: true, autoRefreshToken: true } });`; `L420-429` attaches `Authorization: Bearer ${cachedAccessToken}` from `supabase.auth.getSession()`; `L248,255,259` reference `sb-*` and `archipelago_access_token` in `localStorage`/`sessionStorage`; `L64` caches `/api/auth/me` principal in `sessionStorage` (`archipelago_me_cache_v1`).
- **Remediation:** Set `persistSession: false` in the browser Supabase client and rely solely on `HttpOnly`, `Secure`, `SameSite` server session cookies for `/api/` authentication so bearer JWTs and refresh tokens are not exposed in `localStorage` or JS memory.

### `SEC-005` — `research` Vercel function `excludeFiles` omits `.git` and `sqlite3` exclusions
- **Severity:** LOW (`deployment_secret_exposure`)
- **Location:** `vercel.json:22`
- **Introduced:** Pre-existing
- **Attack Path:** Deploying the `research` serverless function bundles `.git/**` and `**/*.sqlite3` if present under `host_research`, exposing repository history or local SQLite data if any static route, path traversal, or debug error leaks workspace files.
- **Evidence:** `L11` (`inference`) sets `"excludeFiles": "{.env,.env.*,**/.env,**/.env.*,.git/**,AUDIT.md,**/AUDIT.md,**/*.sqlite3,**/*.bak,**/*stripped_backup*,**/__pycache__/**,**/*.pyc}"`, whereas `L22` (`research`) sets `"excludeFiles": "{.env,.env.*,**/.env,**/.env.*,**/__pycache__/**,**/*.pyc,AUDIT.md,**/AUDIT.md,**/*.bak*,**/*.stripped_backup*}"` without `.git/**` or `**/*.sqlite3`.
- **Remediation:** Add `.git/**`, `**/*.sqlite3`, `**/*.db`, `**/*.pem`, `**/*.key`, and sensitive catalog files to `excludeFiles` for the `research` (and `inference`) Vercel functions.

### `FIND-001` — Substring `'huggingface.co'` check allows arbitrary scheme/host URLs (XSS/open redirect)
- **Severity:** HIGH (`open_redirect`)
- **Location:** `archipelago/resolver/huggingface.py:294`
- **Introduced:** Pre-existing
- **Attack Path:** Supply an `input_str` containing `'huggingface.co'` as a substring—such as `'javascript:alert("huggingface.co")'`, `'data:text/html,huggingface.co'`, `'http://huggingface.co.evil.com/x'`, or `'https://evil.com/?q=huggingface.co'`—to `resolve_huggingface_url()`. The check bypasses scheme, hostname, and existence verification and returns the attacker-controlled URL as `working=True, status='resolved'`.
- **Evidence:** `archipelago/resolver/huggingface.py:294-314`: `if "huggingface.co" in input_str: clean_input = input_str; blob_url = clean_input.replace("/resolve/", "/blob/"); raw_resolve_url = clean_input.replace("/blob/", "/resolve/")` returns `{"working": True, "status": "resolved", "url": blob_url, "resolve_url": raw_resolve_url, ...}` with no `urlparse`/scheme/hostname check.
- **Remediation:** Parse `input_str` with `urllib.parse.urlsplit()`, require `scheme == 'https'` and exact `hostname in {'huggingface.co', 'www.huggingface.co'}`, reject embedded credentials/whitespace/control characters, and still run existence verification when `verify_existence=True`.

### `FIND-002` — Unsanitized `hf://` URI parsing enables HF API path traversal and unsafe URL construction
- **Severity:** HIGH (`ssrf`)
- **Location:** `archipelago/resolver/huggingface.py:241`
- **Introduced:** Pre-existing
- **Attack Path:** Supply a crafted `hf://` URI such as `'hf://..%2F../api/whoami-v2/file'` or `'hf://owner/repo@rev/../../other?x=1#y'` to `resolve_huggingface_url()`. Unvalidated `p_type`, `p_repo`, `p_rev`, and `rel_path` are interpolated raw into `blob_url`/`resolve_url` and into `get_hf_repo_files()` (`L152`) where `requests.get()` attaches `Authorization: Bearer <REDACTED>` to arbitrary Hugging Face API paths, and overrides `DEFAULT_HF_REPO`/`DEFAULT_REVISION`.
- **Evidence:** `archipelago/resolver/huggingface.py:241-275`: `parts = rem.split("/", 2)` ... `if "@" in p_repo: p_repo, p_rev = p_repo.split("@", 1)` ... `raw_resolve_url = f"https://huggingface.co/{p_type}s/{p_repo}/resolve/{p_rev}/{rel_path}"` and `verify_hf_repo_file(repo_id=p_repo, filename=rel_path, repo_type=p_type, hf_token=token)`, which calls `get_hf_repo_files()` at `L151-153`: `headers = {"Authorization": f"Bearer {token}"} if token else {}` / `tree_url = f"https://huggingface.co/api/{repo_type}s/{repo_id}/tree/main?recursive=true"`.
- **Remediation:** Validate `p_repo` against a strict `owner/name` regex, restrict `p_type` to `{'dataset', 'model', 'space'}`, validate `p_rev` (or enforce pinned `DEFAULT_REVISION`), reject `'..'` segments and query/fragment characters in `rel_path`, and URL-encode path segments with `urllib.parse.quote(seg, safe='')`.

### `FIND-003` — Substring check on `existing_url` in `resolve_pearson_url()` allows XSS and open redirects
- **Severity:** HIGH (`open_redirect`)
- **Location:** `archipelago/resolver/pearson.py:161`
- **Introduced:** Pre-existing
- **Attack Path:** Pass `existing_url` such as `'javascript:alert("http://pearson.com")'`, `'https://evil.com/?http://pearson.com'`, or `'http://pearson.com.attacker.tld/http'` to `resolve_pearson_url()`. Substring matching on both `'pearson.com'` and `'http'` accepts arbitrary schemes and attacker-controlled domains as `working=True, verified=True`.
- **Evidence:** `archipelago/resolver/pearson.py:161-172`: `if existing_url and "pearson.com" in existing_url and "http" in existing_url:` returns `{"working": True, "url": existing_url, "canonical_url": existing_url, "source": "pearson", "verified": True, ...}`.
- **Remediation:** Parse `existing_url` with `urllib.parse.urlsplit()`, enforce `scheme == 'https'` and `hostname in {'elibrary.in.pearson.com', 'ebooks.elibrary.in.pearson.com'}` (or exact Pearson suffix), and reject whitespace or control characters.

### `FIND-004` — Path traversal and arbitrary file-existence oracle in `_resolve_pdf_url()`
- **Severity:** HIGH (`path_traversal`)
- **Location:** `archipelago/inference/routes_page_view.py:299`
- **Introduced:** Pre-existing *(gates Batch 1 `b996491` exact-page 302 redirect at `L189-210`)*
- **Attack Path:** Send `GET` or `POST /api/page-view` with `doc_id='/etc/passwd'` or `doc_id='../../.env'`. `Path(pdf_dir) / doc_id` discards `pdf_dir` on leading `'/'` or escapes it via `'..'`, and `local.is_file()` evaluates to `True`, bypassing the 404 guard (`L189`) and returning `200` (`pdf_available=True`) or `302` as a filesystem file-existence oracle while emitting unnormalized `'../'` paths in `/pdfs/` URLs.
- **Evidence:** `archipelago/inference/routes_page_view.py:299-301`: `pdf_dir = Path(getattr(st, "PDF_DIR", Path("pdfs"))); local = pdf_dir / doc_id; avail = local.is_file()`; `L204` & `L241`: `"url": f"/pdfs/{quote(doc_id, safe='/')}#page={page}"`; `L296-297`: `encoded = "/".join(quote(seg, safe="") for seg in doc_id.split("/"))` (note `quote` leaves `'.'` unencoded).
- **Remediation:** Reject `doc_id` values containing `'..'`, `'\\'`, null bytes, or leading `'/'`; resolve `local = (pdf_dir / rel).resolve()` and verify `local.is_relative_to(pdf_dir.resolve())` before calling `is_file()`; and reject `'..'` segments when constructing `/pdfs/` URLs.

### `FIND-005` — `retain_observations()` restores rejected unsafe URLs via `{**raw, **normalized}`
- **Severity:** HIGH (`unsafe_url_construction`)
- **Location:** `archipelago/inference/evidence_contract.py:191`
- **Introduced:** Pre-existing
- **Attack Path:** Pass a record with an unsafe `url` (e.g., `'javascript:alert(1)'`, `'http://169.254.169.254/'`, or `'//evil.com'`) to `retain_observations()`. `evidence_record()` rejects the URL via `verified_url()` and pops `'url'` from `normalized` (`L156-157`), so `{**raw, **normalized}` at `L191` preserves the original unvalidated `raw['url']` in the output.
- **Evidence:** `archipelago/inference/evidence_contract.py:154-157`: `if url: record["url"] = url` / `else: record.pop("url", None)`; `L191`: `kept.append({**raw, **normalized})`.
- **Remediation:** Do not merge unvalidated keys from `raw` over `normalized` in `retain_observations()`, or explicitly sanitize/remove `raw['url']` (and set `normalized['url'] = ''`) when `verified_url()` rejects it.

### `FIND-006` — Permissive prefix and HTTPS validation in `verified_url()`
- **Severity:** MEDIUM (`unsafe_url_construction`)
- **Location:** `archipelago/inference/evidence_contract.py:35`
- **Introduced:** Pre-existing
- **Attack Path:** Supply `'/open//evil.com'`, `'/papers/../../etc/passwd'`, or `'https://user:pass@evil.com\n'` to `verified_url()`. The local path check only tests prefix matching and the HTTPS check allows arbitrary external hosts, embedded credentials, and control characters.
- **Evidence:** `archipelago/inference/evidence_contract.py:35-43`: `parsed = urlparse(url); if parsed.scheme == "https" and parsed.netloc: return url; if url.startswith(("/api/page-view?", "/read?", "/open/", "/papers/")): return url`.
- **Remediation:** Reject control characters, backslashes, `'..'`, and `'//'` after the leading slash in local paths; reject userinfo (username/password) in HTTPS URLs and restrict external HTTPS hosts where appropriate.

### `FIND-007` — Unencoded parameter/fragment injection, unvalidated `reader_base_url`, and `$` regex newline bypass in `pearson.py`
- **Severity:** MEDIUM (`unsafe_url_construction`)
- **Location:** `archipelago/resolver/pearson.py:212`
- **Introduced:** Pre-existing *(interacts with Batch 1 `b996491` exact-page redirect at `routes_page_view.py:165`)*
- **Attack Path:** Pass crafted `book_id` or `subscription_id` containing `'&'`, `'#'`, or `'/'` to `resolve_pearson_url()` to inject arbitrary query parameters or fragments into the generated Pearson URL, pass a trailing newline in `raw_id` to `build_reader_url()` bypassing `$` regex anchor, or rely on an unvalidated catalog `reader_base_url` returned to `redirect()` in `routes_page_view.py:165`.
- **Evidence:** `archipelago/resolver/pearson.py:212-213`: `if book_id and subscription_id: canonical_url = _reader_url(book_id, subscription_id)` (`L24-26` interpolates `subscription_id` and `book_id` unencoded); `L268-269`: `base_url = _with_reader_version(matched_book["reader_base_url"])` without scheme/host check; `L278`: `re.match(r"^[0-9a-fA-F-]{8,}$", raw_id)` allows trailing `'\n'`.
- **Remediation:** Validate `book_id` and `subscription_id` formats (e.g., UUID/alphanumeric regex with `re.fullmatch`), URL-encode parameters with `quote()`, enforce `https://ebooks.elibrary.in.pearson.com/` on `reader_base_url` and `pearson.resolve()` outputs, and validate `pearson_url` before redirecting in `routes_page_view.py`.

### `FIND-008` — Path traversal and glob injection in `verify_hf_repo_file()` offline fallback
- **Severity:** MEDIUM (`path_traversal`)
- **Location:** `archipelago/resolver/huggingface.py:199`
- **Introduced:** Pre-existing
- **Attack Path:** When HF repo file listings are unavailable (empty `files` set), call `verify_hf_repo_file()` with a filename containing `'../'` or glob metacharacters (`'*'`, `'?'`). `clean_name` only strips leading `'/'` and is joined to `pdfs/` and `library_books/` cache directories without containment checks, allowing local file-existence probing outside those directories.
- **Evidence:** `archipelago/resolver/huggingface.py:178,199-207`: `clean_name = filename.lstrip("/")` ... `candidate = base_dir / "pdfs" / clean_name; if candidate.is_file(): return True` ... `for p in (base_dir / "pdfs").glob(f"**/{base_lower}"):` ... `cache_dir = Path.home() / ".cache" / "archipelago" / "library_books" / clean_name; return bool(cache_dir.is_file())`.
- **Remediation:** Reject `'..'` segments and `'\\'` in `clean_name`, verify `.resolve().is_relative_to(root.resolve())` for both `pdfs/` and `cache_dir`, and avoid glob interpolation of untrusted filenames (compare normalized names over `rglob('*.pdf')` instead).

### `FIND-009` — Unvalidated `allow_redirects=True` on authenticated HF upstream fetch in `hosted_paper()`
- **Severity:** MEDIUM (`ssrf`)
- **Location:** `host_inference/hostapp/routes/reader.py:522`
- **Introduced:** Pre-existing
- **Attack Path:** During PDF streaming in `hosted_paper()`, `requests.get()` sends `Authorization: Bearer <REDACTED>` (when `HF_TOKEN` is configured) with `allow_redirects=True` and no validation on redirect target scheme/host/IP. Same-host redirects on `huggingface.co` retain `Authorization`, and redirects to non-HF or internal addresses are followed blindly (SSRF via redirect). Also `quote(verified, safe='/')` does not strip `'..'` segments.
- **Evidence:** `host_inference/hostapp/routes/reader.py:522-528`: `response = requests.get(f"{resolve_base}/{quote(verified, safe='/')}", headers={"Authorization": f"Bearer {token}"} if token else {}, stream=True, timeout=HF_STREAM_TIMEOUT_SEC, allow_redirects=True)`.
- **Remediation:** Disable automatic redirects (`allow_redirects=False`) and manually validate any 30x `Location` URL against an allowlist of HTTPS Hugging Face / CDN hosts (dropping `Authorization` on cross-host hops and rejecting private/loopback IPs), and assert `'..'` is absent from verified path segments.

### `FIND-010` — Overly permissive `BOOK_ID_PATTERN` and substring matching expose Pearson subscription URLs
- **Severity:** LOW (`unsafe_url_construction`)
- **Location:** `host_inference/hostapp/routes/reader.py:579`
- **Introduced:** Pre-existing
- **Attack Path:** Request `/open/%20?direct=1` or `/open/a?direct=1`. `BOOK_ID_PATTERN` allows spaces and single characters, and `_find_pearson_book()` performs case-insensitive substring matching against book titles, redirecting to `pearson_page_url()` and exposing the institutional `subscription_id` in the `Location` header (also exposed in JSON at `L245-247`).
- **Evidence:** `host_inference/hostapp/routes/reader.py:61`: `BOOK_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-\. ]+$")`; `L92-93`: `if doc_id and doc_id.lower() in (book.get("title") or "").lower(): return book`; `L598-599`: `if request.args.get("direct") == "1": return redirect(pearson_page_url(book, pearson_page), code=302)`.
- **Remediation:** Require exact ID/slug/ISBN matching (or a minimum length / strict UUID/slug pattern without spaces) in `_find_pearson_book()` and `open_pearson()`, and avoid exposing `subscription_id` in unauthenticated or generic JSON/redirect responses if intended to remain server-side.

### `XSS-01` — DOM/Stored XSS via `sanitizeMarkdown` `inline-cite-btn` event-handler bypass and incomplete HTML sanitization
- **Severity:** HIGH (`DOM/Stored XSS`)
- **Location:** `ui/chat/js/01--hide-welcome-with-transitio.js:303`
- **Introduced:** Pre-existing
- **Attack Path:** An LLM reply (via prompt injection or untrusted corpus/scholarly metadata), cached response, or shared chat loaded via `?share=<id>` passes through `marked.parse()` and `sanitizeMarkdown()`, which explicitly exempts any element with `class="inline-cite-btn"` from `on*` event-handler removal and only removes `script`/`style`/`iframe`/`object`/`embed` tags. Injecting e.g. `<img src=x class="inline-cite-btn" onerror="...">` or `<svg class="inline-cite-btn" onload="...">` executes arbitrary JavaScript in the user's session, allowed by `'unsafe-inline'` in CSP `script-src`. Additionally, `href` sanitization only checks literal prefix `'javascript:'` and allows protocol-relative `'//evil.com'` links and non-`href` executable attributes like `xlink:href` or `formaction`.
- **Evidence:** `ui/chat/js/01--hide-welcome-with-transitio.js:298` (`template.content.querySelectorAll('script, style, iframe, object, embed').forEach(node => node.remove());`), `L303` (`if (name.startsWith('on') && !node.classList.contains('inline-cite-btn')) node.removeAttribute(attribute.name);`), `L304` (`if (name === 'href' && value.startsWith('javascript:')) node.removeAttribute(attribute.name);`), `L311` (`const ok = /^(https?:\/\/|mailto:|\/|\.\/|\.\.\/|#|\?)/i.test(href);`), `L428/444` (`html = marked.parse(protectedText); ... target.innerHTML = sanitizeMarkdown(html);`); also mirrored in `host_inference/ui/js/01--hide-welcome-with-transitio.js:294-444`.
- **Remediation:** Replace the custom blocklist sanitizer with DOMPurify using a strict tag/attribute/URI-scheme allowlist (rejecting `'//'` protocol-relative URLs and `xlink:href`/`formaction`), attach `[N]` citation click handlers via `addEventListener` with `data-*` attributes instead of inline `onclick` and the `inline-cite-btn` exemption, and remove `'unsafe-inline'` from `script-src`.

### `XSS-02` — DOM XSS in `generateRoadmap()` via unescaped server error reflection into `innerHTML`
- **Severity:** HIGH (`Reflected DOM XSS`)
- **Location:** `ui/chat/js/21-generate-roadmap.js:45`
- **Introduced:** Pre-existing
- **Attack Path:** In `generateRoadmap()`, the topic string from `#chat-input` (or `?query=` deep-link) is posted to `/api/roadmap`, where `host_inference/host_roadmap.py:80-81` reflects the unescaped topic string inside `{"error": f"No indexed concept matches '{clean}'."}`. On error, `generateRoadmap()` assigns `data.error` directly into `content.innerHTML` without `escapeHTML()`, executing injected HTML/event handlers (e.g., `<img src=x onerror=...>`). Separately, `generateQuiz()` at `L130` interpolates `escapeHTML(q.answer).slice(0,2)` into a single-quoted JS string inside an `onclick` attribute, where backslash/entity decoding can break JS string context.
- **Evidence:** `ui/chat/js/21-generate-roadmap.js:45` (``content.innerHTML = `<div class="p-4 bg-rose-500/20 text-rose-300 rounded-lg text-sm">${data.error || 'Failed to generate roadmap'}</div>`;``), `L130` (``onclick="this.className=this.innerText.startsWith('${escapeHTML(q.answer).slice(0,2)}')?..."``), `host_inference/host_roadmap.py:81` (`return {"error": f"No indexed concept matches '{clean}'."}`); also in `host_inference/ui/js/21-generate-roadmap.js:45,130`.
- **Remediation:** Render `data.error` using `textContent` (or `escapeHTML(data.error)`) in `generateRoadmap()`, and replace inline `onclick` handlers in `generateQuiz()` with `addEventListener` bound to `data-*` attributes.

### `XSS-03` — DOM XSS via unescaped `doc_id` and HTML-decoded single-quote breakout in inline `onclick` handlers
- **Severity:** MEDIUM (`DOM XSS`)
- **Location:** `ui/chat/js/16-render-personalized-graph-ca.js:130`
- **Introduced:** Pre-existing
- **Attack Path:** `renderPersonalizedGraphCard()` interpolates unescaped `doc_id` and `page_number` directly into inline `onclick="..."` attributes and passes `label`/`summary` through `escapeHTML()` (which encodes `'` as `&#39;`). Because the HTML parser decodes `&#39;` back to a literal single quote before JS parses the `onclick` handler, any single quote or backslash in `doc_id`, `label`, `summary`, or `anchorLabel` (e.g., from scholarly paper titles or research topics) breaks out of the JS string literal and executes arbitrary JavaScript on click (same pattern in `13-render-horizontal-graph-card.js:206`).
- **Evidence:** `ui/chat/js/16-render-personalized-graph-ca.js:130` (``<button onclick="openPrerequisiteRemediationReader('${gapNodes[0].doc_id}', ${gapNodes[0].page_number || 1}, '${escapeHTML(gapNodes[0].label)}', '${escapeHTML(gapNodes[0].summary)}')"``), `L160` (``<button onclick="openPrerequisiteRemediationReader('${st.doc_id}', ${st.page_number || 1}, '${escapeHTML(st.name || st.id)}', '${escapeHTML(st.summary)}')"``), and `ui/chat/js/13-render-horizontal-graph-card.js:206` (``onclick="autoPrompt('Tell me about ${escapeHTML(anchorLabel)}')"``); also mirrored in `host_inference/ui/js/`.
- **Remediation:** Avoid building inline `onclick` handlers via template interpolation; store node IDs/`doc_id`s/labels in HTML-escaped `data-*` attributes or closures and bind click handlers with `addEventListener`.

### `CSP-01` — Permissive CSP (`'unsafe-inline'`, broad unpinned CDNs without SRI, wildcard `https:` `img-src`) weakens XSS defense
- **Severity:** MEDIUM (`CSP / Security Headers`)
- **Location:** `host_inference/hostapp/middleware.py:54`
- **Introduced:** Pre-existing
- **Attack Path:** `CONTENT_SECURITY_POLICY` enables `'unsafe-inline'` in both `script-src` and `style-src` and whitelists broad open package CDNs (`unpkg.com`, `cdn.jsdelivr.net`, `esm.sh`, `cdnjs.cloudflare.com`) without path pinning or Subresource Integrity (SRI) on external scripts in `ui/chat/index.html` and `ui/chat/reader.html`. As a result, any HTML/DOM injection (such as `XSS-01`/`XSS-02`/`XSS-03`) can execute inline event handlers or load arbitrary third-party npm packages from whitelisted CDNs, while `img-src 'self' data: blob: https:` allows external image beacons for exfiltration. The companion `host_research/app.py` CSP shares `'unsafe-inline'` and open CDNs and additionally omits `form-action`.
- **Evidence:** `host_inference/hostapp/middleware.py:51-60` (`script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://unpkg.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net https://esm.sh; style-src 'self' 'unsafe-inline' ...; img-src 'self' data: blob: https:;`), `host_research/app.py:315-323` (omits `form-action` and includes `'unsafe-inline'` + `unpkg`/`jsdelivr`), `ui/chat/index.html:8-24` & `ui/chat/reader.html:7-8` (no `integrity=` attributes).
- **Remediation:** Eliminate `'unsafe-inline'` from `script-src` (move inline handlers to modules and use per-request nonces if needed), self-host or pin exact CDN script paths with SRI `integrity` attributes, restrict `img-src` away from wildcard `https:`, and add `form-action 'self'` to `host_research/app.py`.

### `SCRUB-01` — Closed-world response scrubber fails to strip removed citations from text/payload and is bypassed during live LLM streaming
- **Severity:** HIGH (`Scrubber Bypass`)
- **Location:** `host_inference/engine/response_scrubber.py:106`
- **Introduced:** Pre-existing (Day 6)
- **Attack Path:** In `response_scrubber.py`, `scrub()` skips citations with an empty `doc_id`/`id`, never returns the filtered `kept` list, and never removes inline `[S#]` markers or URLs for removed citations from `text` (only rewriting `"passage"` jargon). In its sole caller `host_inference/engine/answer.py:668-694`, when `bounded_doc_ids` is `None`, `known_ids` is populated from `payload['citations']` itself (making the closed-world check a no-op), and `answer.py` ignores `ScrubResult.removed` without calling `retained_citations()`. Moreover, `Engine.stream_chat()` (`answer.py:1058-1192`) streams live LLM tokens directly without ever invoking `scrub()` on the generated prose.
- **Evidence:** `host_inference/engine/response_scrubber.py:106-110` (`doc_id = str(citation.get("doc_id") or citation.get("id") or "")` / `if doc_id and doc_id not in known: removed.append(doc_id); continue` / `kept.append(citation)`), `L115` & `128-130` (only `_rewrite(text, protected_titles)` modifies `text`); `host_inference/engine/answer.py:668-674, 682-694` (`known_ids` falls back to `payload["citations"]`; `retained_citations()` never called), and `L1058-1192` (`stream_chat()` never calls `scrub()`).
- **Remediation:** Require non-empty `doc_id` membership against an authoritative corpus registry, strip removed `[S#]` markers and links from `text` inside `scrub()`, enforce `retained_citations()` on `payload['citations']`, and run post-generation scrubbing over buffered LLM stream output before completion.

### `CITE-01` — Citation injection and validation bypass via unescaped Markdown link rendering and bare-tag-only streaming regex
- **Severity:** HIGH (`Citation Injection`)
- **Location:** `archipelago/inference/citations/__init__.py:18`
- **Introduced:** Pre-existing
- **Attack Path:** In `archipelago/inference/citations/part03_render.py`, `render_citation_from_payload()` formats `f"[{eid}: {title}{page_suffix}]({url})"` without escaping Markdown syntax characters in `title` or `url`, allowing ingested/metadata titles containing `"](https://evil.com)"` to inject arbitrary link targets; `cleanse_model_citations()` only rewrites `"[S1: ...]"` to `"[S1]"` while leaving trailing `"(https://evil.com)"` or standalone Markdown links intact, and `_topic_in_sentence()` returns `True` whenever `topic` has no `>=3`-char words. Similarly, in `host_inference/engine/citations.py:34,157-179`, `_CITATION_TAG_RE` only matches bare `"[S1]"`/`"[P1]"` so fabricated embellished brackets like `"[S99: Fake Book, p. 5]"` or `"[S1, S2]"` evade `validate_response_citations()`, and `chat.py:853-854` validates per raw chunk without buffering across `"["`..`"]"`, allowing split tags to bypass validation.
- **Evidence:** `archipelago/inference/citations/part03_render.py:115-131` (`base = f"[{eid}: {title}{page_suffix}]"` ... `return f"{base}({url})" if url else base`), `L158` (`text = _re.sub(r"\[\s*(S\d+)\s*:[^\]]*\]", r"[\1]", text)`), `L166-171` (`if not words: return True`); `host_inference/engine/citations.py:34` (`_CITATION_TAG_RE = re.compile(r"\[([SP]\d+)\]")`), `L157-179`; `host_inference/hostapp/routes/chat.py:853-854` (`if "[" in chunk and active_citations is not None: chunk, _removed = validate_response_citations(chunk, active_citations)`).
- **Remediation:** Escape Markdown link delimiters (`[ ] ( ) < >`) in citation titles/labels and validate/encode URLs in `render_citation_from_payload()` and `_cite_with_link()`; strip trailing/untrusted Markdown links in `cleanse_model_citations()`; expand `_CITATION_TAG_RE` to match embellished/multi-ID citation brackets and buffer `'['`..`']'` across stream chunks in `chat.py` before calling `validate_response_citations()`.

### `REDIR-01` — Unvalidated redirect and `href` URL assignment in `ui/chat/reader.js`
- **Severity:** MEDIUM (`Open Redirect / Unvalidated URL Sink`)
- **Location:** `ui/chat/reader.js:78`
- **Introduced:** Pre-existing
- **Attack Path:** Unlike `host_inference/ui/reader.js:77-87` (which checks `https:` and `pearson.com`/same-origin), `ui/chat/reader.js` passes `docInfo.reader_url` directly to `window.location.replace()` at `L78` and assigns `docInfo.pdf_url` directly to `btn-raw-pdf.href` and `errorFallbackLink.href` at `L92-95` without scheme or origin validation. An attacker-controlled or malformed `/api/reader/info` response (or `javascript:`/external URL) causes an open redirect or `javascript:` execution when clicked; additionally `decodeURIComponent(resourceId)` at `L53` lacks `try/catch`, and `ui/chat/reader.html:89` opens `#error-fallback-link` with `target="_blank"` without `rel="noopener noreferrer"`.
- **Evidence:** `ui/chat/reader.js:77-80` (`if (docInfo.provider === 'pearson' && docInfo.reader_url) { window.location.replace(docInfo.reader_url); return; }`), `L92-95` (``rawPdfUrl = docInfo.pdf_url || `/papers/${encodeURIComponent(resourceId)}`; ... document.getElementById('btn-raw-pdf').href = anchorUrl; errorFallbackLink.href = anchorUrl;``), `L53` (`return { resourceId: decodeURIComponent(resourceId), targetPage };`), and `ui/chat/reader.html:89` (`<a id="error-fallback-link" href="#" target="_blank" ...>`).
- **Remediation:** Validate `docInfo.reader_url` and `docInfo.pdf_url` against an allowlist of same-origin paths (`/papers/`, `/pdfs/`) or `https:` `pearson.com`/`huggingface.co` origins before navigating or assigning `.href`, wrap `decodeURIComponent` in `try/catch`, and add `rel="noopener noreferrer"` to `#error-fallback-link` in `ui/chat/reader.html`.

---

## 5. Prioritized Remediation Roadmap

1. **P0 (Immediate — Before Public Exposure):**
   - Lock down `/data/catalogs/pearson_bookshelf.json` (`AUTH-001`), scrub committed `subscription_id`s (`SEC-002`, `SEC-001`), and keep Pearson `subscriptionId` server-side (`SEC-003`).
   - Enforce durable `archipelago_runtime_session_rpc` validation and full cookie revocation in `host_research` (`AUTH-002`), plus session-bound `X-CSRF-Token` validation (`AUTH-003`, `AUTH-004`).
   - Fix DOM/Stored XSS (`XSS-01`, `XSS-02`) and open redirect / path traversal / SSRF bugs (`FIND-001`–`FIND-005`).
   - Enforce scrubber citation removal and post-generation streaming validation (`SCRUB-01`, `CITE-01`).
2. **P1 (Hardening):**
   - Fail closed on `AuthGuard.required()` in production (`AUTH-005`) and `PassageRightsGate` (`AUTH-007`).
   - Disable `persistSession` in `auth_bridge.js` (`SEC-004`), validate redirect/link targets in `ui/chat/reader.js` (`REDIR-01`), fix `XSS-03`, harden `CSP-01`/`AUTH-006` (remove `'unsafe-inline'`, add SRI), and harden `FIND-006`–`FIND-009`.
3. **P2 (Hygiene & Infrastructure):**
   - Enable HaveIBeenPwned leaked-password protection in Supabase Prod & Staging (`AUTH-008`), tighten `vercel.json` `excludeFiles` (`SEC-005`), and tighten `BOOK_ID_PATTERN` / `_find_pearson_book()` (`FIND-010`).
