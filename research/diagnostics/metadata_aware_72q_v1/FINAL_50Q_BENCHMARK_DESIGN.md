# Final 50-Case Evaluation Benchmark Design Specification (Future Cohort)

**Status:** DESIGN ONLY — **NOT GENERATED AND NOT FROZEN** (Section 7 constraint).

## 1. Proposed 5 x 10 Target Allocation & Snapshot Feasibility

| Category | Target | Current V5 Snapshot Feasibility | Blocking Precondition |
|---|---:|---|---|
| Direct factual / evidence cases | 10 | **PARTIAL (`6/12` domains have verified-ID dev-staged text; `0` serving-eligible)** | Needs Decision B/C/D approval + OS/NET/COA/CMP/AUT/SEC coverage |
| Technical explanation cases | 10 | **PARTIAL (`6/12` domains; same identity & qualification blocker)** | Needs evidence qualification of passage quality + serving gate |
| Multi-hop / cross-document cases | 10 | **PARTIAL (`6/12` domains have >=2 verified-ID sources; `0` serving-eligible)** | Needs cross-domain & unresolved-ID reconciliation (especially OS/NET/COA) |
| Graph / prerequisite reasoning cases | 10 | **BLOCKED (`0/10` feasible — 0 accepted semantic edges)** | Requires human adjudication of Batch 2 Decision E pilot edges |
| Difficult (abstention / ambiguity / conflict / unsupported premise) | 10 | **FEASIBLE FOR METADATA/RIGHTS/GAP ABSTENTION; genuine intra-corpus contradiction sparse** | Genuine claim conflicts require multi-source curated conflict pairs |

## 2. Disjointness Strategy vs Diagnostic 72Q

- **Zero overlap:** Final 50Q must NEVER sample or paraphrase slots from `DIAGNOSTIC_72Q` (`M72-*`).
- **Evidence-unit separation:** Reserve distinct held-out `passage_id`s (and where corpora permit, distinct pages/sections or distinct held-out LIPIcs/ACL/textbook documents, e.g. unused sections of `MIT-MCS-2018`, `LEVIN-DMOI3-2021`, `KELLER-TROTTER-COMB-2017`, and unpicked pages `p >= 6` of LIPIcs/ACL papers) for the future 50Q cohort.
- **Legacy Protected 50Q Note:** `research/d5_sigir_evaluation/queries_heldout_50.json` remains preserved untouched byte-for-byte (`sha256: 9e394309...`) and is NOT modified or replaced by this specification.
