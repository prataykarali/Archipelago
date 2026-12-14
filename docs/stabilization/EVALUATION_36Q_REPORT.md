# Evaluation Report — 36-Case Programmes (`Day-6 36Q` & `D10 36Q`)

**Run Receipt:** `docs/stabilization/runs/run_36q_local_20261214T002514Z.json` & `.md`  
**Environment:** `local` (`hostapp.create_app()` in-memory Flask test client against commit `9e76f16` runtime)

> `Day-6 36Q` and `D10 36Q` are completely distinct instruments and are never merged.

## 1. Day-6 Golden 36Q (`tests/evaluation/golden_queries.yaml`)
- **Frozen SHA-256:** `50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3` (verified unchanged)
- **HTTP 200 Completion Rate:** **`36/36`** (`0` errors, `0` rate-limit drops in unthrottled harness)
- **Raw Mode Matches:** `21/36`
- **Clean Denominator (excluding contaminated cases `#22` & `#24`):** **`21/34` (`61.76%` descriptive mode agreement)** — matches historical clean baseline (`21/34`, `61.76%`).
- **Observed Distinct Response Modes (`10/12`):** `[1, 2, 3, 4, 6, 7, 8, 9, 11, 12]`
- **Unobserved Modes:** `5` (`CROSS_DOCUMENT`) and `10` (`CONFLICT`)

## 2. D10 Original 36Q (`docs/sigir/D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`)
- **Frozen SHA-256:** `c10a7da52aabf8e31ceb167b6bb856155065170e2a48a12d54dfec50be7e7f99` (verified unchanged)
- **HTTP 200 Completion Rate:** **`36/36`**
- **V5-Answerable Questions:** **`0/36`** (HTTP 200 reflects endpoint behavior against legacy fixture only; ZERO human gold answers or V5 passage coverage)

## 3. Manual Review Status (`D14.14`)
- Blank reviewer adjudication template generated verbatim from `golden_queries.yaml` at `docs/stabilization/MANUAL_36Q_REVIEW_WORKSHEET.csv` (`36` rows, `#22` & `#24` marked `contaminated=true`). Zero synthetic reviewer judgments were entered.
