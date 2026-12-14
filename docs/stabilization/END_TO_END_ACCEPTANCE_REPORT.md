# End-to-End Acceptance Report

**Overall Programme Verdict:** **`READY_WITH_LIMITATIONS` (Deployed & Parity-Verified Live at `https://archipelago-sigir.vercel.app`; Continuous Evaluation Ready; V5 Corpus/Graph/Benchmark Remain `NOT_QUALIFIED`)**

---

## Strict 5-Category Acceptance Separation

| Category | Verdict | Evidence & Key Figures |
| --- | --- | --- |
| **1. Engineering & Continuous Testing** | **PASS (for stabilized layers; pre-existing debt documented)** | `ruff check` `0` errors across all `20` modified/added Python files; `tests/contract/test_stabilization_contracts.py` (`5/5` pass); `tests/browser/test_research_ui.py` (`1` offline WSGI pass, `1` local Chromium skip); local `run_36q` (`Day-6` `36/36` HTTP 200, `21/34 = 61.76%`, `10/12` modes; `D10` `36/36` HTTP 200) and `run_24q` (`24/24` HTTP 200). Targeted 9-file legacy unit suite shows `81` passed, `2` skipped, `5` pre-existing stale UI/marker failures (`test_reader_gateway.py`, `test_host_inference_pages.py`). |
| **2. Security & Privacy Stabilization** | **PARTIAL / IN PROGRESS** | Closed `AUTH-001`, `SEC-001`, `FIND-001/002/003/004/005/008`, `XSS-01`, `XSS-02`, `SCRUB-01`, `CITE-01`, `SEC-005` cleanly. Remaining `Cloudflare Security Auditor` `HIGH` findings (`static.py` unauthenticated shells, `PUBLIC_API` `/api/library/data`, `reader.py` / `routes_page_view.py` `subscriptionId` exposure, CSRF origin bypass, global rate-bucket `.clear()`) are tracked in `SECURITY_STABILIZATION_REPORT.md` & `REMAINING_BLOCKERS.md`. |
| **3. Corpus, Rights & Provenance** | **BLOCKED (FAIL-CLOSED)** | `0` evidence-qualified and `0` serving-eligible V5 passages (`13,504` dev-staged, `9,848` quarantined, `17,900` missing `document_id`, `65/80` missing title+URL, `75/80` missing author). Pearson Option C metadata-only & live `open_access_only: true` enforced (`pearson_books: 0` on live `/api/health`). |
| **4. Graph & Scientific Evaluation** | **NOT_QUALIFIED** | `0` accepted Kùzu semantic edges (`22,987` CandidateConcepts / `1,728` FIX07 slots quarantined; OKF isolated). `qualify_50q` returns **`NOT_QUALIFIED`** (`0/38` V5-answerable, `0/50` human gold, `445` algorithmic qrels, Arm D `UNAVAILABLE`). All `8` frozen evaluation/OKF SHA-256 digests unchanged. |
| **5. Live Research Deployment (`archipelago-sigir.vercel.app`)** | **VERIFIED PARITY (`dpl_Hm6XUboVqbEaY9emk4p4KRScBJYE`)** | Live site updated cleanly to `release_sha = 9e76f16ed9d9111d46a2e338d37ab05eacdb06bc` (`deployment_parity_verified: true`, `HTTP 200` on `/api/research/{version,health,eval-suites}`, `/api/health`, `/`, `/library`, `/research`; `401` on `/api/chat`, `/api/catalog/all`, `/data/catalogs/pearson_bookshelf.json`; zero console/5xx browser errors). Duplicate preview `amqzlrmak` deleted. `blue.vercel.app` & `origin/session3-stable` untouched. |
