# PHASE 4 DOMAIN NORMALIZATION REPORT (Part 3)

**Companion Artifacts:** [PHASE4_DOMAIN_MAPPING_APPROVAL.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE4_DOMAIN_MAPPING_APPROVAL.csv), [PHASE4_DOMAIN_COVERAGE.json](file:///home/pratay-karali/Desktop/archipelago/PHASE4_DOMAIN_COVERAGE.json).  
**Target Canonical Taxonomy (`12`):** `os, dbms, dsa, net, cmp, aut, math, prob, sec, ai, se, coa`.  
**Reconciliation Check:** Sums cleanly to **`23,352` passages** across `80` ingested sources (`100%` preserve original raw domain labels; zero silent fallbacks to `ai`; zero double-counting).

## 1. Special Cases Requiring Explicit Owner Decisions (Stop Gate 3)

| Case | Raw Count (`cumulative_passages.jsonl`) | Dev-Staged (`safe_index`) | Options & Recommendation | Owner Approval |
|---|---:|---:|---|---|
| **A. `Distributed Systems`** | `1,607` pp (`3` src) | `1,607` pp | Kept isolated (`ISOLATED_PENDING_OWNER_DECISION`). Options: fold into `os`, fold into `net`, or declare 13th canonical domain. Note `94.6%` (`ASPNES` + `HIRVONEN`) have edition-SHA drift. | `OWNER_DECISION_REQUIRED` |
| **B. `Information Retrieval`** | `789` pp (`4` src) | `162` pp | Core **SIGIR** domain. Options: (1) fold into `ai`, (2) add dedicated `ir` domain, (3) keep as noncanonical IR bucket. Not auto-folded into `ai`. | `OWNER_DECISION_REQUIRED` |
| **C. `Statistics`** | `1,595` pp (`4` src) | `192` pp | Compare `prob` (*Probability & Statistics*, aligns with OKF `d14_schema`) vs `math` (*Mathematics for Computing*). | `OWNER_DECISION_REQUIRED` |
| **D. `DSA_Discrete_Mathematics`** | `531` pp (`10` LIPIcs) | `490` pp | Assessed per paper from titles/abstracts in CSV: **`8` proposed `dsa`** (`ESA-2018-43, 2024-84, 2025-81`, `SEA-2020-25, 2021-3, 2025-23, 2026-18`, `STACS-2023-36`); **`2` proposed `cross_domain`** (`CP-2022-26`, `ISAAC-2022-4`). | `OWNER_DECISION_REQUIRED` |
| **E1. Empty Ingested Canonical (`3`)** | `cmp=0`, `aut=0`, `sec=0` | `0` pp | Must display **zero-verified ingested coverage**; declared-only PDFs must not be counted as ingested passages. | Verified |
| **E2. Zero Dev-Staged Raw Labels (`4`)** | `algorithms` (`1,116`), `data_structures` (`538`), `AI` (`265`), `ML` (`2,085`) | `0` pp | 100% of ingested passages in these `4` raw labels are currently rights-quarantined (`0` dev-staged). | Verified |

**Stop Gate 3:** Mapping layer is reversible and unadopted (`owner_approval_status = PENDING_OWNER_APPROVAL / OWNER_DECISION_REQUIRED`) until explicit owner sign-off.
