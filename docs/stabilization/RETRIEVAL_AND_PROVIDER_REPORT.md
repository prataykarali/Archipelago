# Retrieval and Provider Reliability Report

**Status:** `VERIFIED_LOCALLY — PREVIEW_PROVIDER_ENV_UNSCOPED`

## 1. Configured Providers & Models (`host_inference/release_manifest.json`)
- **Primary LLM Provider Env:** `XKIRO_API_KEY` (configured locally during `run_36q`/`run_24q` runs; configured only on Vercel `Production`, absent from `Preview`).
- **Secondary Fallback Env:** `NVIDIA_API_KEY` (configured locally; scoped only to Vercel `Production`).
- **Default Cache Model Version:** `qwen3.8-max`.
- **V5 Dense Embedding Matrix:** `arctic_v5_safe_passages.npy` (`13,504 x 768 <f4`; metadata manifest `arctic_v5_safe_passages.meta.json` missing in repo per Batch 2 audit).

## 2. Controlled Retrieval Arms Status
- **BM25 / Dense / Hybrid RRF:** Implemented over runtime fixture (`631` concepts, `364` candidate V4.3 passages); V5 serving corpus remains empty (`0` serving-eligible passages), so no scientific BM25 vs Dense vs Hybrid vs Graph benchmark claim can yet be made against V5.
- **Graph-Assisted Retrieval (Arm D):** Fail-closed (`v5_accepted_semantic_edges = 0`).

## 3. Observed Local API & Rate-Limiter Behavior
- Live `/api/chat` invocation during local `task-773` triggered `RateLimiter.check_chat()` (`HTTP 429`) after burst requests because `hostapp/security.py` enforces `CHAT_RATE_MIN_GAP_SEC` and `CHAT_RATE_MAX_PER_MIN` per IP/account.
- Clearing in-memory test-client rate-limiter buckets exclusively inside the local harness (`run_36q.py --environment local`) without weakening server `RateLimiter` enabled clean end-to-end execution of all `36 + 36 + 24 = 96` local queries (`task-790`: `96/96` HTTP 200, zero provider hangs or crashes).
- **RateLimiter Finding (`Cloudflare Security Auditor`):** `security.py:917-919` clears the entire `bucket_map` when `MAX_TRACKED_BUCKETS` is reached; replacing full `.clear()` with bounded FIFO/LRU eviction is tracked as a `MEDIUM` security follow-up.
