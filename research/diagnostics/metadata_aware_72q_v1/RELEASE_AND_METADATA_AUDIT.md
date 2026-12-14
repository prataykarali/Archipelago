# Release and Metadata Audit (`metadata_aware_72q_v1`)

**Captured UTC:** `2026-12-14T07:15:12.055447+00:00`  
**Deployed URL:** `https://archipelago-sigir.vercel.app`  
**Branch / Deployed SHA:** `sigir/vercel-layout-v1` / `771ab7151167a160587a955b8fe4f0f67125ec12`  
**Corpus Release ID:** `460654496f423d88`  

## 1. Release Identifiers & Configuration

| Identifier | Verified Value | Source |
|---|---|---|
| `git_commit_sha` | `771ab7151167a160587a955b8fe4f0f67125ec12` | `/api/research/version` |
| `frontend_build_sha` | `e2bb51c193ea21c2400d9f9c3f6e4e899ad5da5c` | `/api/research/version` |
| `backend_release_sha` | `1127156e9b4bbd0b2dec9e271384ce7c70e60ded` | `/api/research/version` |
| `corpus_release_id` | `460654496f423d88` | `/api/research/version` |
| `hf_library_revision` | `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` | `Prataykarali/Library_books` |
| `hf_graphier_revision` | `3aa89d8875c9ad673ee86c39b76fb15b57399efe` | `Prataykarali/graphier` |
| `runtime_graph_version` | `939cc30a68cb` (`631` concepts) | `/api/research/version` |
| `schema_version` | `2026.12-stabilization-v1` | `/api/research/version` |
| `policy_version` | `FIX01H_V1` | `/api/research/version` |
| `response_policy_version` | `s10_12modes_v2_status` | `/api/research/version` |

## 2. Corpus, Catalog, and Graph Population Counts (Separated)

| Population | Exact Count | Eligibility / Limitation |
|---|---:|---|
| Live `/api/library/data` `open_access_catalog` | `113` | `105` declared V5 PDFs + `7` legacy `corpus_v4_3` + `1` `graphier` ref; includes `43` uningested PDFs |
| V5 Declared PDFs (`Library_books@0bd19a9b`) | `105` | `62` ingested + `43` `DECLARED_ONLY_ZERO_PASSAGES` |
| V5 Ingested Sources (`cumulative_passages.jsonl`) | `80` | `62` declared + `18` `INGESTED_UNMANIFESTED` (`8 net`, `6 coa`, `4 os`) |
| V5 Total Passages | `23,352` | `17,900` lack raw `document_id` (`10,044` deterministic SHA match, `7,856` unresolved) |
| V5 `DEV_STAGED_ONLY` Passages | `13,504` | Private development only (`0` evidence-qualified, `0` serving-eligible) |
| V5 Quarantined Passages | `9,848` | Blocked under `FIX01F_SOURCE_RIGHTS_HOLD` / partial holds |
| V5 Verified-ID `DEV_STAGED_ONLY` Passages | `6,245` | `5,688` across `33` sources in 6 canonical domains (`dbms`, `dsa`, `math`, `prob`, `ai`, `se`) + `557` across `9` sources pending Decision B |
| Legacy Active `/api/chat` Corpus (`corpus_v4_3`) | `364` (`7` docs) | Isolated bounded retest index across 5 domains (`os=33, dbms=294, sec=7, ai=24, se=6`) |
| V5 Candidate Graph Slots (`Kuzu` / `FIX07`) | `945,936` / `1,728` | Structural candidate slots & quarantined records — **NOT accepted edges** |
| V5 Accepted Semantic Edges | **`0`** | Human adjudication pending Batch 2 Decision E |

## 3. Discrepancy Root Causes (Local Repo vs Pinned HF vs Live Vercel Website)

1. **Why Stack of Books (`/api/library/data`) shows `0` docs for `Automata`, `Computer Networks`, and `Computer Architecture`:**
   - `aut` (`Automata & Computation`) truly has **`0` declared PDFs and `0` ingested passages** in both V5 and `corpus_v4_3`.
   - `net` (`Computer Networks`) and `coa` (`Computer Architecture`) DO have V5 ingested passages (`2,427` pp across `8` sources in `net`; `754` pp across `6` sources in `coa`), **HOWEVER all 8 `net` sources and all 6 `coa` sources belong to the `18` `INGESTED_UNMANIFESTED` sources** absent from `Library_books@0bd19a9b`'s `105` declared PDFs, so `v5_open_catalog_summary.json` has `0` declared PDFs under `net` or `coa`.
   - `cmp` has only `1` declared-only uningested PDF (`0` passages), and `sec` has `1` declared-only PDF + `1` legacy OWASP doc (`0` V5 passages).
2. **Why active `/api/chat` shows only 5 Knowledge Areas (`364` passages / `7` docs):** Because V5 has **`0` serving-eligible passages**, `/api/chat` is intentionally restricted to the isolated bounded `corpus_v4_3_minimum_retest_candidate` fixture rather than serving unapproved V5 candidate passages.
3. **Graph discrepancy:** Live topology UI uses `graph_v2_d14` (`631` concepts / `1,766` isolated edges, `human_verified_edges=0`), whereas V5 `graphier@3aa89d88` has `0` accepted semantic edges.

Detailed domain-by-domain numbers are recorded in [`DOMAIN_SOURCE_COVERAGE.csv`](file:///home/pratay-karali/Desktop/archipelago/research/diagnostics/metadata_aware_72q_v1/DOMAIN_SOURCE_COVERAGE.csv).
