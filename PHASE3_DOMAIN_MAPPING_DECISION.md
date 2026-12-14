# PHASE 3 DOMAIN MAPPING DECISION (Owner Approval Pending)

**Companion table:** [PHASE3_DOMAIN_MAPPING_DECISION.csv](file:///home/pratay-karali/Desktop/archipelago/PHASE3_DOMAIN_MAPPING_DECISION.csv)  
**Measurement verification:** Passage counts aggregated directly from pinned `cumulative_passages.jsonl` (`11f7p0Lg…`, `23,352` passages) match `SOURCE_MASTER_REGISTRY.csv` (`20` ingested raw labels + `UNASSIGNED` for `43` declared-only PDFs = `21` rows) 100%.

**Canonical target taxonomy (12 keys):** `os, dbms, dsa, net, cmp, aut, math, prob, sec, ai, se, coa`.  
No domain label was modified in Phase 3. Every mapping requires explicit owner approval (`Decision B`).

## 1. Decision Cases Requiring Explicit Owner Judgment

1. **`Distributed Systems` (`3` sources / `1,607` passages — ISOLATED):** `ASPNES-DISTRIBUTED-SYSTEMS-2020` (`1,138` pp), `HIRVONEN-SUOMELA-DA2020-2025` (`382` pp), `LIPICS-DISC-2025-6` (`87` pp). Not silently moved to `os`, `net`, or `ai`. Options: map explicitly to `os` (OS & Distributed Systems), `net`, or declare a 13th canonical bucket.
2. **`Information Retrieval` (`4` sources / `789` passages — DO NOT AUTO-MAP TO `ai`):** For a **SIGIR 2027** submission, folding IR into `ai` vs keeping IR as a distinct category/sub-track is a first-class taxonomy choice requiring owner sign-off.
3. **`Statistics` (`4` sources / `1,595` passages — UNRESOLVED `prob` vs `math`):** Either normalize into `prob` ("Probability & Statistics", matching OKF `d14_schema.py`) or `math` ("Mathematics for Computing").
4. **`DSA_Discrete_Mathematics` (`10` `day01_papers` LIPIcs papers / `531` passages — CROSS-DOMAIN):** Cannot be wholesale assigned without losing `dsa` vs `math` distinction. Per-source list (unsplit):
   - `LIPICS-CP-2022-26` (35 pp): *From Cliques to Colorings and Back Again*
   - `LIPICS-ESA-2018-43` (50 pp): *Round-Hashing for Data Storage: Distributed Servers and External-Memory*
   - `LIPICS-ESA-2024-84` (60 pp): *Insights into (k, ρ)-Shortcutting Algorithms*
   - `LIPICS-ESA-2025-81` (56 pp): *An O(n log n) Algorithm for Single-Source Shortest Paths in Disk Graphs*
   - `LIPICS-ISAAC-2022-4` (81 pp): *Algorithms for Coloring Reconfiguration Under Recolorability Digraphs*
   - `LIPICS-SEA-2020-25` (41 pp): *Zipping Segment Trees*
   - `LIPICS-SEA-2021-3` (51 pp): *Fast and Robust Vectorized In-Place Sorting of Primitive Types*
   - `LIPICS-SEA-2025-23` (46 pp): *Elias-Fano Compression for Space-Efficient Rank and Select Structures*
   - `LIPICS-SEA-2026-18` (49 pp): *DeltaSort: Incremental Sorting of Arrays with Known Updates*
   - `LIPICS-STACS-2023-36` (62 pp): *Dynamic Maintenance of Monotone Dynamic Programs and Applications*
5. **Empty V5 canonical domains (`3` of `12`):** `cmp` (Compilers & Languages), `aut` (Automata & Computation), and `sec` (Information Security) have **0 V5 ingested sources/passages**. Note that in [host_inference/hostapp/routes/library.py](file:///home/pratay-karali/Desktop/archipelago/host_inference/hostapp/routes/library.py), V5's `open_access_catalog` reports `cmp=1` and `sec=2` only because it includes uningested `43` declared-only PDFs + legacy docs (`v5_open_catalog_summary.json`). When measuring V5 *ingested* passages (`cumulative_passages.jsonl`), `cmp`, `aut`, and `sec` are all **`0`**.
6. **`UNASSIGNED` (`43` declared-only PDFs / `0` passages):** Must remain `UNKNOWN` unless ingested under Decision A.
