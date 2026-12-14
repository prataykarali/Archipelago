# End-to-End Acceptance Report

**Overall Programme Verdict:** **`READY_WITH_LIMITATIONS` (Local Stabilization & Continuous Testing Ready; Preview Runtime Blocked on Vercel Env Scope; V5 Corpus/Graph/Benchmark Remain `NOT_QUALIFIED`)**

---

## Strict 5-Category Acceptance Separation

| Category | Verdict | Evidence & Key Figures |
| --- | --- | --- |
| **1. Engineering & Continuous Testing** | **PASS (for stabilized layers; pre-existing debt documented)** | `ruff check` & `ruff format --check` `0` errors across all `20` modified/added Python files; `tests/contract/test_stabilization_contracts.py` (`5/5` pass); `tests/browser/test_research_ui.py` (`1` offline WSGI pass, `1` live skip); local `run_36q` (`Day-6` `36/36` HTTP 200, `21/34 = 61.76%`, `10/12` modes; `D10` `36/36` HTTP 200) and `run_24q` (`24/24` HTTP 200). Targeted 9-file legacy unit suite shows `81` passed, `2` skipped, `5` pre-existing stale UI/marker failures (`test_reader_gateway.py`, `test_host_inference_pages.py`). |
| **2. Security & Privacy Stabilization** | **PARTIAL / IN PROGRESS** | Closed `AUTH-001`, `SEC-001`, `FIND-001/002/003/004/005/008`, `XSS-01`, `XSS-02`, `SCRUB-01`, `CITE-01`, `SEC-005` cleanly. Remaining `Cloudflare Security Auditor` `HIGH` findings on live routes (`static.py` unauthenticated shells, `PUBLIC_API` `/api/library/data`, `reader.py` / `routes_page_view.py` `subscriptionId` exposure, CSRF origin bypass, global rate-bucket `.clear()`) are documented for next fix batch. |
| **3. Corpus, Rights & Provenance** | **BLOCKED (FAIL-CLOSED)** | `0` evidence-qualified and `0` serving-eligible V5 passages (`13,504` dev-staged, `9,848` quarantined, `17,900` missing `document_id`, `65/80` missing title+URL, `75/80` missing author). Pearson Option C metadata-only enforced. |
| **4. Graph & Scientific Evaluation** | **NOT_QUALIFIED** | `0` accepted Kùzu semantic edges (`22,987` CandidateConcepts / `1,728` FIX07 slots quarantined; OKF isolated). `qualify_50q` returns **`NOT_QUALIFIED`** (`0/38` V5-answerable, `0/50` human gold, `445` algorithmic qrels, Arm D `UNAVAILABLE`). All `8` frozen evaluation/OKF SHA-256 digests unchanged. |
| **5. Preview Deployment Parity** | **BUILT / ENV-BLOCKED** | Preview `https://archipelago-sigir-amqzlrmak-sigir1.vercel.app` (`dpl_2oHxMX3DEb9qGHqgWjBVK4R2vZM8`) built in `44s` from commit `9e76f16`, but `vercel_wsgi.py:34` rejects startup because all `18` Vercel env vars target `Production` only. Live Production `https://archipelago-sigir.vercel.app` remains untouched (`10773fb`). |
