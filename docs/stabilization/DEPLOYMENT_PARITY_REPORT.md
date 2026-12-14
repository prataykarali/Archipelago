# Deployment Parity & Vercel Verification Report

**Production Alias (Untouched):** `https://archipelago-sigir.vercel.app/`  
**Candidate Preview URL:** `https://archipelago-sigir-amqzlrmak-sigir1.vercel.app`  
**Preview Deployment ID:** `dpl_2oHxMX3DEb9qGHqgWjBVK4R2vZM8` (`sigir1 / archipelago-sigir`)  
**Status:** **`PREVIEW_BUILT_AND_UPLOADED — RUNTIME_ENV_BLOCKED & SSO_PROTECTED` (NO `--prod` DEPLOYED)**

## 1. Deployment Verification Receipts
1. **Production Parity Check (Verified Untouched):**
   - `GET https://archipelago-sigir.vercel.app/api/health` returned `release_sha = "10773fbeb9ec67fa855f8ad718fcd006b1288b1f"`, `concepts = 631`, `open_access_only = true` after preview deployment completed. Production was strictly untouched.
2. **Vercel Preview Build (`task-845`):**
   - Staged clean copy in `/tmp/archipelago_vercel_preview` (with `host_inference/release_manifest.json` pinned to `git_commit_sha = 9e76f16ed9d9111d46a2e338d37ab05eacdb06bc`) and ran `vercel deploy --scope sigir1 --yes` (without `--prod`).
   - Build succeeded in `44s`: `services/inference/flask` (`75.65MB` `[iad1]`) and `services/research/flask` (`5.19MB` `[iad1]`) reached Vercel `Ready` build status; `/tmp/archipelago_vercel_preview` deleted afterwards.
3. **Live Preview Probe (`task-850`, `vercel curl`) & Runtime Logs:**
   - All Python endpoints (`/api/research/version`, `/api/research/health`, `/api/health`, `/api/research/eval-suites`, `/api/library/data`, `/api/catalog/all`, `/data/catalogs/pearson_bookshelf.json`, `/research`, `/api/chat`) returned `HTTP 500 FUNCTION_INVOCATION_FAILED`.
   - `vercel logs` (`dpl_2oHxMX3DEb9qGHqgWjBVK4R2vZM8`) recorded exact startup exception:
     ```text
     File "/var/task/vercel_wsgi.py", line 34, in create_vercel_app
       raise RuntimeError("Release blocked: Supabase project is not Research Staging")
     ```
4. **Root Cause (`vercel env ls --scope sigir1`):**
   - All `18` configured environment variables in `sigir1/archipelago-sigir` (`SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_PUBLISHABLE_KEY`, `HF_TOKEN`, `ARCHIPELAGO_CSRF_SECRET`, `XKIRO_API_KEY`, `NVIDIA_API_KEY`, `ARCHIPELAGO_ACCESS_PROFILE`, `ARCHIPELAGO_RELEASE_SHA`, `ARCHIPELAGO_CORPUS_VERSION`, `ARCHIPELAGO_CANDIDATE_PASSAGES_STORAGE`, `ARCHIPELAGO_CANDIDATE_PASSAGES_SHA256`, `ARCHIPELAGO_AUTH_REQUIRED`, `ARCHIPELAGO_ENV`, `ARCHIPELAGO_LLM_PROVIDER`, `HF_DATASET_REPO`, `ARCHIPELAGO_SESSION_MAX_AGE_SECONDS`, `ARCHIPELAGO_IDLE_TIMEOUT_SECONDS`) are assigned **exclusively to `Production`** — **none are assigned to `Preview`**.
5. **Vercel Deployment Protection SSO:**
   - Browser subagent (`c9f77fa9`) visiting the preview URL redirected to `vercel.com` (`BROWSER_HOST_FACTS` confirmed) with Vercel SSO Deployment Protection.

## 2. Exact Owner Actions Required to Boot Preview Live
1. In Vercel Project Settings (`sigir1 / archipelago-sigir -> Environment Variables`), assign the Staging-safe environment variables (`SUPABASE_URL=https://edokbtmhztkhndmxetpy.supabase.co`, Supabase keys, `HF_TOKEN`, `XKIRO_API_KEY`, `NVIDIA_API_KEY`, `ARCHIPELAGO_CSRF_SECRET`, `ARCHIPELAGO_ACCESS_PROFILE`, `ARCHIPELAGO_AUTH_REQUIRED`, etc.) to the **`Preview`** target (never exposing production credentials, keeping Research Staging Supabase `edokbtmhztkhndmxetpy`).
2. Either re-deploy Preview (`vercel deploy --scope sigir1 --yes`) or add a Vercel Protection Bypass token / disable Deployment Protection for Preview if SIGIR reviewers or automated CI need unauthenticated preview access, while keeping app-level `/chat` auth intact.
