# Vercel Deployment & Supabase Verification

**Verified Date:** 2026-12-13 (UTC+05:30)  
**Target Deployment URL:** `https://archipelago-sigir.vercel.app/`  
**Vercel Team Context:** `sigir1` (`hobby`, authenticated CLI user `narcist841-6395`)  
**Production Branch Policy:** `origin/session3-stable` untouched; no production deployment was modified.

---

## 1. Live Vercel Deployment Identity (`archipelago-sigir`)

Verified via `vercel inspect https://archipelago-sigir.vercel.app --json` and live read-only HTTP endpoints on 2026-12-13:

| Field | Verified Value | Source |
|---|---|---|
| Deployment ID | `dpl_GQYKdvMiGFPd76Sr675gLiP42v62` | `vercel inspect --json` |
| Project Name | `archipelago-sigir` | `vercel inspect --json` |
| Canonical Deployment URL | `archipelago-sigir-552dpc5k4-sigir1.vercel.app` | `vercel inspect --json` |
| Aliases | `archipelago-sigir.vercel.app`, `archipelago-sigir-sigir1.vercel.app` | `vercel inspect --json` |
| Target / Ready State | `production` / `READY` | `vercel inspect --json` |
| Services | `inference` (`host_inference/app.py`), `research` (`host_research/app.py`) | `vercel inspect --json` |
| `meta` / `gitSource` | `null` (CLI-deployed snapshot, not Git-integration webhook) | `vercel inspect --json` |
| Runtime `release_sha` | `10773fbeb9ec67fa855f8ad718fcd006b1288b1f` | Live `GET /api/health` |
| `10773fb` Git Ancestry | On `origin/main` (`10773fb Restore hosted chat inspector module after main merge`); **NOT** an ancestor of `sigir/vercel-layout-v1` | `git merge-base --is-ancestor` |
| Live Parity Verdict | **DIVERGENT / PARTIAL PARITY**: `/api/library/data` serves 105 `sigir2027_verified_v5/documents/...` paths (matching `sigir2027-layout-v1`), while `/api/health` reports `release_sha = 10773fb`, `graph_version = 939cc30a68cb` (631 OKF concepts), and `candidate_passages = corpus_v4_3_minimum_retest_candidate` (364 passages / 7 docs), NOT V5 Kùzu or Batch 1 commits (`c04eb4c`, `b996491`). | Live HTTP + Git |

### Legacy `.vercel/repo.json` Mismatch (Recorded Blocker)
- Repo `.vercel/repo.json` points to an older project: `prj_yVvxBExHYiLa67oqnABK2vW9FfCS` (`archipelago`, org `team_MYgmprJMXuVV1rVJEaZxbOPr`).
- For CLI user `narcist841-6395` (`sigir1`), `vercel project ls --non-interactive --format json` returns `403 "Not authorized"` and `vercel env ls` fails (`Could not retrieve Project Settings`) because local `.vercel/` is linked to the legacy project rather than `archipelago-sigir` under `sigir1`.
- Environment variable values were not inspected or printed (zero secrets policy).

---

## 2. Live HTTP Connectivity & Library Endpoint Telemetry

| Endpoint | Status | Verified Response Summary |
|---|---|---|
| `GET /api/health` | `200 OK` | `ok: true`, `mode: "inference-only"`, `access_profile: "open_access"`, `open_access_only: true`, `pearson_books: 0`, `concepts: 631`, `graph_version: "939cc30a68cb"`, `candidate_passages.checksum_verified: true` (`364` passages, `7` docs, `source: "supabase_storage"`, `corpus_v4_3_minimum_retest_candidate`), `research_intelligence.runtime_packaged: true` |
| `GET /health` | `200 OK` | Identical health payload |
| `GET /api/library/data` | `200 OK` | `access_profile: "open_access"`, `ebook_stats: "40 institutional e-books + 105 verified HF PDFs"`, `ebook_shelf` = `105` entries (`Textbooks & Course Material`: 33, `Research Papers & Preprints`: 72; `isPearson: false` × 105), opening via `/read?doc=sigir2027_verified_v5%2F...&page=1` |
| `GET /api/catalog/all` | `401 Unauthorized` | `{"detail":"A Supabase session is required.","error":"unauthorized","reason":"missing_session"}` (authentication enforced) |

---

## 3. Supabase Database Verification (Read-Only via `supabase_mcp`)

| Project | Project Ref | Region | Status | Postgres | Public Tables (`rls_enabled: true`) | Security Advisors |
|---|---|---|---|---|---|---|
| `Archipelago` (Prod) | `spllaastejfwclllfndp` | `ap-southeast-2` | `ACTIVE_HEALTHY` | `17.6.1.166` | 20 tables (all RLS enabled) | `rls_enabled_no_policy` (INFO, 31 tables across `public` + `research_intelligence`); `auth_leaked_password_protection` disabled (WARN) |
| `Archipelago Research Staging` | `edokbtmhztkhndmxetpy` | `us-east-1` | `ACTIVE_HEALTHY` | `17.11.0.003` | 9 tables (all RLS enabled) | `rls_enabled_no_policy` (INFO, 19 tables across `public` + `research_intelligence`); `auth_leaked_password_protection` disabled (WARN) |

- Note on `rls_enabled_no_policy`: tables with RLS enabled and no policies deny `anon`/`authenticated` PostgREST access by default and permit access only via `service_role`; verify explicit policies before exposing any client-side Supabase queries.

---

## 4. Remaining Actions for Batch 2 / Phase G3
1. Re-link local project metadata (`.vercel/`) or deploy via GitHub-integrated Vercel preview under `sigir1` (`archipelago-sigir`) so `meta.githubCommitSha` matches `sigir/vercel-layout-v1` HEAD cleanly instead of `meta: null` / `release_sha: 10773fb`.
2. Enable HaveIBeenPwned leaked-password protection in Supabase Auth on both projects (`spllaastejfwclllfndp` and `edokbtmhztkhndmxetpy`).
3. Verify authenticated `/api/catalog/all`, `/api/chat` streaming, and `/api/page-view` end-to-end against the aligned research deployment in Phase G.
