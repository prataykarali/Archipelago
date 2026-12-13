# Source Rights and Attribution Matrix

**Date:** 2026-12-13  
**Release Stamp:** `460654496f423d88` (`FIX01H_V1`)  
**Scope:** All 80 ingested sources (`23,352` passages in `cumulative_passages.jsonl`), plus separate accounting for `43` declared-only PDFs (`0` passages) and `40` Pearson catalogue-only titles (`0` passages).  
**Authorization Statement:** **NO production serving or redistribution is authorized.** All `23,352` passages across all `80` ingested sources have `production_authorized=false`, `redistribution_authorized=false`, `production_answer_exposure=HOLD`, and `original_pdf_redistribution=PROHIBITED_BY_CAMPAIGN_POLICY`.

---

## 1. Governance Layer Separation

Four distinct governance layers apply to the V5 corpus and must not be conflated:

1. **Actual Licence Terms (Passage-Level `license` Claim vs Audit Evidence)**  
   Passage-level `license` fields record six Creative Commons licences summing to `23,352` passages:
   - `CC-BY-4.0`: `11,830` passages
   - `CC-BY-SA-3.0`: `5,097` passages
   - `CC-BY-SA-4.0`: `3,971` passages
   - `CC-BY-SA-2.5`: `1,444` passages
   - `CC-BY-2.5-CA`: `538` passages
   - `CC-BY-3.0`: `472` passages  
   No passage-level `license` field records NC or ND; however, `WATT-ENG-DBDESIGN-2014` carries conflicting source-level evidence including `CC-BY-NC-SA-3.0` (Section 2.1). ShareAlike licences (`CC-BY-SA-2.5` 1,444 + `CC-BY-SA-3.0` 5,097 + `CC-BY-SA-4.0` 3,971) total `10,512` passages (`11,050` if combined with `CC-BY-2.5-CA` 538).

2. **Attribution Obligations (CC-BY / CC-BY-SA Legal Requirement)**  
   All six Creative Commons licences present require attribution (author/creator, title where supplied, and licence notice/URL) as a condition of the licence grant. Because `65/80` ingested sources lack `title`, `65/80` lack `source_url`, and `75/80` lack `author`, any public redistribution or attributed answer exposure from the current artifact fails CC-BY/CC-BY-SA attribution obligations regardless of internal policy (Section 2.3).

3. **Campaign Policy (`PROHIBITED_BY_CAMPAIGN_POLICY` / `production_authorized=false`)**  
   All `23,352` passages across all `80` sources are blocked from production serving (`production_authorized=false`, `production_answer_exposure=HOLD`) and from PDF redistribution (`original_pdf_redistribution=PROHIBITED_BY_CAMPAIGN_POLICY`) by internal campaign policy. This is an internal administrative restriction, separate from Creative Commons legal permissions.

4. **Source-Scope and Locator Holds (`FIX01F_SOURCE_RIGHTS_HOLD`)**  
   Even within internal development staging (`13,504` passages with `CONDITIONAL_TEXT_SCOPE_REVIEW` / `EXPLICIT_PAGE_GRANT_NOT_RECOVERED`), `9,848` passages are quarantined under `HOLD`:
   - `FIX01F_SOURCE_RIGHTS_HOLD`: `9,845` passages across `19` fully quarantined sources (plus secondary flags on overlaps: `EXACT_LOCATOR_EVIDENCE_NOT_RECOVERED: 77` on `ERICKSON-ALGORITHMS`, `PASSAGE_MATERIAL_RESTRICTION_SIGNAL: 1` on `LIPICS-ECRTS-2025-15`, and `PAGE_EXCLUSION_OR_MATERIAL_REVIEW: 31` across `8` Springer sources).
   - `EXACT_LOCATOR_EVIDENCE_NOT_RECOVERED` (without `FIX01F_SOURCE_RIGHTS_HOLD`): `3` passages in `LEVIN-DMOI3-2021` (`769` staged, `3` quarantined).

---

## 2. Priority Deep-Dive Cases

### 2.1 `WATT-ENG-DBDESIGN-2014` (`Database Systems`, 184 Passages)
- **Ingestion & Manifest Status:** `INGESTED_AND_DECLARED` (`sigir2027_verified_v5/documents/books/WATT-ENG-DBDESIGN-2014.pdf`; manifest SHA-256 `154b3557e6568747e7ec79a2782652cd7cdbe11936e5402bb7288410144b29f7`; passage `document_sha256` `d6311d2fcc2344c7809f3be03d93e195a3ab063425bdd5aa24c6a723a4f87e44`).
- **Attribution & Provenance:** `title=MISSING`, `author_or_org=MISSING`, `edition_version=MISSING`, `publication_year=UNVERIFIED`, `source_url=MISSING`, `document_id=MISSING` (`0/184`), `section=MISSING` (`0/184`), `passage_sha256=MISSING` (`0/184`), `_v5_origin=UNKNOWN`.
- **Conflicting Licence Evidence:** Passage-level `license` records `CC-BY-4.0` (`https://creativecommons.org/licenses/by/4.0/`), but the audit record (`category=UNRESOLVED_SOURCE_SCOPE`) records five conflicting licence signals:
  `CC-BY-3.0`, `CC-BY-4.0`, `CC-BY-NC-SA-3.0`, `CC-BY-SA-2.0`, `CC-BY-SA-3.0`.
- **Disposition:** All `184/184` passages are `FULLY_QUARANTINED` (`FIX01F_SOURCE_RIGHTS_HOLD: 184`, `rights_status=HOLD`). The presence of `CC-BY-NC-SA-3.0` as a component licence signal prevents commercial or non-SA clearance without edition- and component-level adjudication. `production_authorized=false`, `redistribution_authorized=false`, `local_inference_authorized=false`.

### 2.2 `HILDEBRAND-OPTIMIZATION-BOOK1` (`Optimization`, 1,200 Passages)
- **Ingestion & Manifest Status:** `INGESTED_AND_DECLARED` (`sigir2027_verified_v5/documents/books/HILDEBRAND-OPTIMIZATION-BOOK1.pdf`; SHA-256 `70b87fba1905cda5f2702427bbe00d301624fcf3d20929c8e3db61dcd2e45f24`).
- **Attribution & Provenance:** `title=MISSING`, `author_or_org=MISSING`, `edition_version=MISSING`, `publication_year=UNVERIFIED`, `source_url=MISSING`, `document_id=MISSING` (`0/1,200`), `section=MISSING` (`0/1,200`), `passage_sha256=MISSING` (`0/1,200`), `_v5_origin=UNKNOWN`.
- **Conflicting Licence Evidence:** Passage-level `license` records `CC-BY-SA-4.0` (`https://creativecommons.org/licenses/by-sa/4.0/`), while the audit record (`category=UNRESOLVED_SOURCE_SCOPE`) records three conflicting CC licence versions: `CC-BY-3.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`.
- **Disposition:** All `1,200/1,200` passages are `FULLY_QUARANTINED` (`FIX01F_SOURCE_RIGHTS_HOLD: 1200`, `rights_status=HOLD`). Licence version and ShareAlike applicability cannot be resolved until pinned to the exact edition. `production_authorized=false`, `redistribution_authorized=false`, `local_inference_authorized=false`.

### 2.3 Attribution Gap Across the 80 Ingested Sources
Verified source-level counts from `source_passage_reconciliation.json` and `SOURCE_MASTER_REGISTRY.csv`:
- **Complete across all 3 core fields (`title` + `author` + `source_url`):** `5 / 80` sources (`ERICKSON-ALGORITHMS`, `KELLER-TROTTER-COMB-2017`, `LEVIN-DMOI3-2021`, `MIT-MCS-2018`, `ODS-PSEUDOCODE` — the five `day01_base` books, which also carry `edition_version`, with `publication_year=UNVERIFIED`).
- **Missing `title`:** `65 / 80` sources (`15 / 80` carry `title`: the 5 `day01_base` books plus 10 `LIPICS-*` papers).
- **Missing `source_url`:** `65 / 80` sources (`15 / 80` carry `source_url`: the same 5 `day01_base` books plus 10 `LIPICS-*` papers).
- **Missing `author`:** `75 / 80` sources (all `10` `LIPICS-*` papers that carry `title` and `source_url` still have `author_or_org=MISSING`).
- **Carrying `license_url`:** `80 / 80` sources.
- **Release-Readiness Impact:** Every CC-BY and CC-BY-SA licence requires attribution to the creator/author, title (when supplied), and licence link. Even if campaign policy (`PROHIBITED_BY_CAMPAIGN_POLICY`) were lifted, `75/80` sources cannot satisfy CC attribution requirements from stored corpus metadata.

### 2.4 All 19 Fully Quarantined Sources and Domain Impact
The `19` fully quarantined sources account for `9,845` passages (plus `3` quarantined passages in `LEVIN-DMOI3-2021` = `9,848` total quarantined passages):

| # | `source_id` | Domain | Passages | Licence | Attribution | Hold Reason(s) |
|---:|---|---|---:|---|---|---|
| 1 | `ERICKSON-ALGORITHMS` | `algorithms` | 1,116 | CC-BY-4.0 | COMPLETE | `FIX01F_SOURCE_RIGHTS_HOLD:1116`; `EXACT_LOCATOR_EVIDENCE_NOT_RECOVERED:77` |
| 2 | `ODS-PSEUDOCODE` | `data_structures` | 538 | CC-BY-2.5-CA | COMPLETE | `FIX01F_SOURCE_RIGHTS_HOLD:538` |
| 3 | `SPRINGER-METALEARNING` | `Machine Learning` | 1,073 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:1073`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:3` |
| 4 | `SPRINGER-AUTOML-2019` | `Machine Learning` | 660 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:660`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:3` |
| 5 | `SPRINGER-AUTOML-SURVEY-2024` | `Machine Learning` | 352 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:352`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:3` |
| 6 | `SPRINGER-INVERSE-RL-SURVEY` | `Artificial Intelligence` | 157 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:157`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:3` |
| 7 | `SPRINGER-DISTRIBUTED-DRL-SURVEY` | `Artificial Intelligence` | 108 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:108`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:5` |
| 8 | `HEFFERON-LINALG-4E` | `Linear Algebra` | 1,444 | CC-BY-SA-2.5 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:1444` |
| 9 | `OPENINTRO-STATISTICS-4E` | `Statistics` | 1,403 | CC-BY-SA-3.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:1403` |
| 10 | `HILDEBRAND-OPTIMIZATION-BOOK1` | `Optimization` | 1,200 | CC-BY-SA-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:1200` |
| 11 | `WATT-ENG-DBDESIGN-2014` | `Database Systems` | 184 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:184` |
| 12 | `ANGELOPOULOU-CORG-2022` | `Computer Architecture` | 309 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:309` |
| 13 | `SPRINGER-OBJECT-DETECTION-SURVEY` | `Computer Vision` | 255 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:255`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:4` |
| 14 | `SPRINGER-CNN-CV-REVIEW` | `Computer Vision` | 141 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:141`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:3` |
| 15 | `SPRINGER-SEMANTIC-SEGMENTATION-REVIEW` | `Computer Vision` | 38 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:38` |
| 16 | `SPRINGER-NTCIR-EVALUATION-2020` | `Information Retrieval` | 627 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:627`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:3` |
| 17 | `LIPICS-ECRTS-2025-15` | `Operating Systems` | 104 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:104`; `PASSAGE_MATERIAL_RESTRICTION_SIGNAL:1` |
| 18 | `SPRINGER-DEEP-LEARNING-SURVEY` | `Deep Learning` | 95 | CC-BY-4.0 | MISSING(title,author,source_url) | `FIX01F_SOURCE_RIGHTS_HOLD:95`; `PAGE_EXCLUSION_OR_MATERIAL_REVIEW:4` |
| 19 | `LIPICS-SEA-2020-25` | `DSA_Discrete_Mathematics` | 41 | CC-BY-3.0 | MISSING(author) | `FIX01F_SOURCE_RIGHTS_HOLD:41` |

**Domain Emptying and Thinning Breakdown (Quarantine vs Staged):**
- **4 Domains Completely Emptied (0 staged passages remaining):**
  - `algorithms`: `1,116` quarantined (`ERICKSON-ALGORITHMS`), `0` staged.
  - `data_structures`: `538` quarantined (`ODS-PSEUDOCODE`), `0` staged.
  - `Machine Learning`: `2,085` quarantined (`SPRINGER-AUTOML-2019` 660, `SPRINGER-AUTOML-SURVEY-2024` 352, `SPRINGER-METALEARNING` 1,073), `0` staged.
  - `Artificial Intelligence`: `265` quarantined (`SPRINGER-DISTRIBUTED-DRL-SURVEY` 108, `SPRINGER-INVERSE-RL-SURVEY` 157), `0` staged.
- **11 Domains Partially Thinned:**
  - `Linear Algebra`: `1,444` quarantined / `232` staged (`1,676` total; `86.2%` quarantined).
  - `Statistics`: `1,403` quarantined / `192` staged (`1,595` total; `88.0%` quarantined).
  - `Optimization`: `1,200` quarantined / `183` staged (`1,383` total; `86.8%` quarantined).
  - `Database Systems`: `184` quarantined / `354` staged (`538` total; `34.2%` quarantined).
  - `Computer Architecture`: `309` quarantined / `445` staged (`754` total; `41.0%` quarantined).
  - `Computer Vision`: `434` quarantined / `124` staged (`558` total; `77.8%` quarantined).
  - `Information Retrieval`: `627` quarantined / `162` staged (`789` total; `79.5%` quarantined).
  - `Operating Systems`: `104` quarantined / `1,707` staged (`1,811` total; `5.7%` quarantined).
  - `Deep Learning`: `95` quarantined / `53` staged (`148` total; `64.2%` quarantined).
  - `DSA_Discrete_Mathematics`: `41` quarantined / `490` staged (`531` total; `7.7%` quarantined).
  - `discrete_mathematics`: `3` quarantined (`LEVIN-DMOI3-2021`) / `3,795` staged (`3,798` total; `0.08%` quarantined).
- **5 Domains With Zero Quarantined Passages (Staged-Only):** `Computer Networks` (`2,427` staged), `Distributed Systems` (`1,607` staged), `Software Engineering` (`1,379` staged), `Probability` (`226` staged), `Natural Language Processing` (`128` staged).

---

## 3. Master Matrix — All 80 Ingested Sources

Every row below has `production_authorized=false`, `redistribution_authorized=false`, `production_answer_exposure=HOLD`, and `original_pdf_redistribution=PROHIBITED_BY_CAMPAIGN_POLICY`. `Staged` denotes `DEV_STAGED_ONLY: CONDITIONAL_TEXT_SCOPE_REVIEW` (campaign production hold active). `Quar.` denotes `HOLD`.

| # | `source_id` | Domain | Type | Ingestion Status | Licence | Pass. | Staged | Quar. | Title | Author | `source_url` | Attribution Flag |
|---:|---|---|---|---|---|---:|---:|---:|---|---|---|---|
| 1 | `ACL-BERT-2019` | Natural Language Processing | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 78 | 78 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 2 | `ACL-BINARY-PASSAGE-RETRIEVAL` | Information Retrieval | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 35 | 35 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 3 | `ACL-DPR-2020` | Information Retrieval | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 66 | 66 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 4 | `ACL-ELMO-2018` | Deep Learning | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 53 | 53 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 5 | `ACL-ROCKETQA-2021` | Information Retrieval | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 61 | 61 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 6 | `ACL-SBERT-2019` | Natural Language Processing | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 50 | 50 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 7 | `ACL-VISUAL-GROUNDING-2024` | Computer Vision | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 64 | 64 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 8 | `ACL-VISUAL-ICL-2024` | Computer Vision | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 60 | 60 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 9 | `AMAKOBE-SE-LIFECYCLE-2026` | Software Engineering | books | INGESTED_AND_DECLARED | CC-BY-4.0 | 1,160 | 1,160 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 10 | `ANGELOPOULOU-CORG-2022` | Computer Architecture | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 309 | 0 | 309 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 11 | `ASPNES-DISTRIBUTED-SYSTEMS-2020` | Distributed Systems | books | INGESTED_AND_DECLARED | CC-BY-SA-4.0 | 1,138 | 1,138 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 12 | `ERICKSON-ALGORITHMS` | algorithms | books | INGESTED_AND_DECLARED | CC-BY-4.0 | 1,116 | 0 | 1,116 | Algorithms | Jeff Erickson | https://jeffe.cs.illinois.edu/teaching/algorithms/book/Algorithms-JeffE.pdf | COMPLETE |
| 13 | `HAILPERIN-OSM-REV131` | Operating Systems | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-SA-3.0 | 1,529 | 1,529 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 14 | `HEFFERON-LINALG-4E` | Linear Algebra | books | INGESTED_AND_DECLARED | CC-BY-SA-2.5 | 1,444 | 0 | 1,444 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 15 | `HILDEBRAND-OPTIMIZATION-BOOK1` | Optimization | books | INGESTED_AND_DECLARED | CC-BY-SA-4.0 | 1,200 | 0 | 1,200 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 16 | `HIRVONEN-SUOMELA-DA2020-2025` | Distributed Systems | books | INGESTED_AND_DECLARED | CC-BY-4.0 | 382 | 382 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 17 | `KELLER-TROTTER-COMB-2017` | discrete_mathematics | books | INGESTED_AND_DECLARED | CC-BY-SA-4.0 | 861 | 861 | 0 | Applied Combinatorics | Mitchel T. Keller; William T. Trotter | https://appliedcombinatorics.org/book-pdf/app-comb-2017.pdf | COMPLETE |
| 18 | `LEVIN-DMOI3-2021` | discrete_mathematics | books | INGESTED_AND_DECLARED | CC-BY-SA-4.0 | 772 | 769 | 3 | Discrete Mathematics: An Open Introduction | Oscar Levin | https://discrete.openmathbooks.org/pdfs/dmoi3-tablet.pdf | COMPLETE |
| 19 | `LIPICS-CP-2022-26` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 35 | 35 | 0 | From Cliques to Colorings and Back Again | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2022.26 | MISSING(author) |
| 20 | `LIPICS-DISC-2025-38` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 79 | 79 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 21 | `LIPICS-DISC-2025-6` | Distributed Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 87 | 87 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 22 | `LIPICS-ECRTS-2024-16` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 97 | 97 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 23 | `LIPICS-ECRTS-2025-10` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 114 | 114 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 24 | `LIPICS-ECRTS-2025-11` | Computer Architecture | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 103 | 103 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 25 | `LIPICS-ECRTS-2025-12` | Operating Systems | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 73 | 73 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 26 | `LIPICS-ECRTS-2025-15` | Operating Systems | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 104 | 0 | 104 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 27 | `LIPICS-ECRTS-2025-2` | Computer Architecture | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 81 | 81 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 28 | `LIPICS-ECRTS-2025-3` | Operating Systems | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 105 | 105 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 29 | `LIPICS-ECRTS-2025-8` | Computer Architecture | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 88 | 88 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 30 | `LIPICS-ECRTS-2026-14` | Computer Architecture | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 76 | 76 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 31 | `LIPICS-ECRTS-2026-18` | Computer Architecture | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 97 | 97 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 32 | `LIPICS-ESA-2018-43` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 50 | 50 | 0 | Round-Hashing for Data Storage: Distributed Servers and External-Memory Tables | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ESA.2018.43 | MISSING(author) |
| 33 | `LIPICS-ESA-2024-84` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 60 | 60 | 0 | Insights into (k, ρ)-Shortcutting Algorithms | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ESA.2024.84 | MISSING(author) |
| 34 | `LIPICS-ESA-2025-81` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 56 | 56 | 0 | An O(nlog n) Algorithm for Single-Source Shortest Paths in Disk Graphs | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ESA.2025.81 | MISSING(author) |
| 35 | `LIPICS-ESEM-2026-49` | Software Engineering | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 76 | 76 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 36 | `LIPICS-ESEM-2026-51` | Software Engineering | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 67 | 67 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 37 | `LIPICS-ESEM-2026-88` | Software Engineering | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 76 | 76 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 38 | `LIPICS-ICALP-2016-50` | Optimization | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 49 | 49 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 39 | `LIPICS-ICALP-2025-55` | Linear Algebra | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 73 | 73 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 40 | `LIPICS-ICALP-2025-97` | Linear Algebra | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 61 | 61 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 41 | `LIPICS-ICDT-2025-15` | Database Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 79 | 79 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 42 | `LIPICS-ICDT-2025-17` | Database Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 73 | 73 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 43 | `LIPICS-ICDT-2026-10` | Database Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 83 | 83 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 44 | `LIPICS-ICDT-2026-14` | Database Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 81 | 81 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 45 | `LIPICS-ICDT-2026-24` | Database Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 19 | 19 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 46 | `LIPICS-ICDT-2026-27` | Database Systems | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 19 | 19 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 47 | `LIPICS-ISAAC-2022-4` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 81 | 81 | 0 | Algorithms for Coloring Reconfiguration Under Recolorability Digraphs | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ISAAC.2022.4 | MISSING(author) |
| 48 | `LIPICS-ITCS-2017-2` | Optimization | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 47 | 47 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 49 | `LIPICS-ITCS-2017-45` | Statistics | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 55 | 55 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 50 | `LIPICS-ITCS-2019-28` | Statistics | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 80 | 80 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 51 | `LIPICS-ITCS-2021-53` | Optimization | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 87 | 87 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 52 | `LIPICS-ITCS-2022-5` | Probability | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 88 | 88 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 53 | `LIPICS-ITCS-2024-13` | Linear Algebra | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 98 | 98 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 54 | `LIPICS-ITCS-2025-20` | Statistics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 57 | 57 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 55 | `LIPICS-ITP-2025-21` | Probability | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 75 | 75 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 56 | `LIPICS-OPODIS-2024-38` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 90 | 90 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 57 | `LIPICS-OPODIS-2025-20` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 92 | 92 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 58 | `LIPICS-OPODIS-2025-28` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 72 | 72 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 59 | `LIPICS-OPODIS-2025-31` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 69 | 69 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 60 | `LIPICS-SEA-2020-25` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 41 | 0 | 41 | Zipping Segment Trees | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SEA.2020.25 | MISSING(author) |
| 61 | `LIPICS-SEA-2021-3` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 51 | 51 | 0 | Fast and Robust Vectorized In-Place Sorting of Primitive Types | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SEA.2021.3 | MISSING(author) |
| 62 | `LIPICS-SEA-2025-23` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 46 | 46 | 0 | Elias-Fano Compression for Space-Efficient Rank and Select Structures | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SEA.2025.23 | MISSING(author) |
| 63 | `LIPICS-SEA-2026-18` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 49 | 49 | 0 | DeltaSort: Incremental Sorting of Arrays with Known Updates | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SEA.2026.18 | MISSING(author) |
| 64 | `LIPICS-STACS-2018-18` | Probability | papers | INGESTED_AND_DECLARED | CC-BY-3.0 | 63 | 63 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 65 | `LIPICS-STACS-2023-36` | DSA_Discrete_Mathematics | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 62 | 62 | 0 | Dynamic Maintenance of Monotone Dynamic Programs and Applications | MISSING | https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.STACS.2023.36 | MISSING(author) |
| 66 | `MIT-MCS-2018` | discrete_mathematics | books | INGESTED_AND_DECLARED | CC-BY-SA-3.0 | 2,165 | 2,165 | 0 | Mathematics for Computer Science | Eric Lehman; F. Thomson Leighton; Albert R. Meyer | https://courses.csail.mit.edu/6.042/spring18/mcs.pdf | COMPLETE |
| 67 | `ODS-PSEUDOCODE` | data_structures | books | INGESTED_AND_DECLARED | CC-BY-2.5-CA | 538 | 0 | 538 | Open Data Structures (in pseudocode) | Pat Morin | https://www.opendatastructures.org/ods-python.pdf | COMPLETE |
| 68 | `OPENINTRO-STATISTICS-4E` | Statistics | books | INGESTED_AND_DECLARED | CC-BY-SA-3.0 | 1,403 | 0 | 1,403 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 69 | `PETERSON-DAVIE-NETWORKS-V61` | Computer Networks | UNKNOWN | INGESTED_UNMANIFESTED | CC-BY-4.0 | 1,814 | 1,814 | 0 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 70 | `SPRINGER-AUTOML-2019` | Machine Learning | books | INGESTED_AND_DECLARED | CC-BY-4.0 | 660 | 0 | 660 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 71 | `SPRINGER-AUTOML-SURVEY-2024` | Machine Learning | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 352 | 0 | 352 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 72 | `SPRINGER-CNN-CV-REVIEW` | Computer Vision | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 141 | 0 | 141 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 73 | `SPRINGER-DEEP-LEARNING-SURVEY` | Deep Learning | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 95 | 0 | 95 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 74 | `SPRINGER-DISTRIBUTED-DRL-SURVEY` | Artificial Intelligence | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 108 | 0 | 108 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 75 | `SPRINGER-INVERSE-RL-SURVEY` | Artificial Intelligence | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 157 | 0 | 157 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 76 | `SPRINGER-METALEARNING` | Machine Learning | books | INGESTED_AND_DECLARED | CC-BY-4.0 | 1,073 | 0 | 1,073 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 77 | `SPRINGER-NTCIR-EVALUATION-2020` | Information Retrieval | books | INGESTED_AND_DECLARED | CC-BY-4.0 | 627 | 0 | 627 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 78 | `SPRINGER-OBJECT-DETECTION-SURVEY` | Computer Vision | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 255 | 0 | 255 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 79 | `SPRINGER-SEMANTIC-SEGMENTATION-REVIEW` | Computer Vision | papers | INGESTED_AND_DECLARED | CC-BY-4.0 | 38 | 0 | 38 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| 80 | `WATT-ENG-DBDESIGN-2014` | Database Systems | books | INGESTED_AND_DECLARED | CC-BY-4.0 (conflicting evidence §2.1) | 184 | 0 | 184 | MISSING | MISSING | MISSING | MISSING(title,author,source_url) |
| **Total** | **80 sources** | **20 raw labels** | | **62 declared + 18 unmanifested** | | **23,352** | **13,504** | **9,848** | **15 present / 65 MISSING** | **5 present / 75 MISSING** | **15 present / 65 MISSING** | **5 complete** |

---

## 4. Non-Ingested Holdings (Separate From the 80 Ingested Sources)

### 4.1 Declared-Only PDFs (`43` Sources, `0` Passages)
`43` PDFs are declared in `corpus_manifest.json` (`domain=UNASSIGNED`, `license=UNKNOWN`, `0` passages in `cumulative_passages.jsonl`, `author=MISSING`, `source_url=MISSING`):
- **OSTEP (`books`, `17` chapters):** `00_Dialogue` through `16_Log_Structured_FS` under `sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/`. (`00_Dialogue` and `06_Address_Spaces` also record `sha256=MISSING` in `SOURCE_MASTER_REGISTRY.csv`; the remaining `15` carry SHA-256 digests.)
- **Declared Book (`books`, `1` entry):** `Deisenroth_Math_For_ML`.
- **Foundational AI / IR Papers (`papers`, `25` entries):** `Bahdanau2014_Attention`, `Bai2022_ConstitutionalAI`, `Brown2020_GPT3`, `Dettmers2023_QLoRA`, `Devlin2018_BERT`, `Edge2024_GraphRAG`, `Goodfellow2014_GAN`, `Ho2020_DDPM`, `Hochreiter1997_LSTM`, `Hu2021_LoRA`, `Karpukhin2020_DPR`, `Kingma2013_VAE`, `Kipf2016_GCN`, `Krizhevsky2012_AlexNet`, `Kwon2023_vLLM`, `LeCun1998_ConvNets`, `Lewis2020_RAG`, `Ouyang2022_InstructGPT`, `Rafailov2023_DPO`, `Rumelhart1986_Backpropagation`, `Vaswani2017_Attention_Is_All_You_Need`, `Velickovic2017_GAT`, `Wei2022_ChainOfThought`, `Willard2023_Outlines`, `Yao2022_ReAct`.

### 4.2 Pearson eBook Library (`40` Titles, `0` Passages)
- **Inventory:** `40` titles across `8` subject groups (`ingestion_tier: "deep"`), `0` passages in `cumulative_passages.jsonl`, `0` files served by Archipelago.
- **Licence & Access:** Institutional subscription (vendor peer-to-peer reader); no redistribution or corpus extraction rights.
- **Status:** Catalogue-only metadata. Automated portal checks observed an SSO `SINGLEUSER` role without establishing a reader session (`AccessDenied` on the public catalogue route). Verification beyond the `40` recorded titles is `UNKNOWN`. Do not treat Pearson catalogue entries as ingested evidence and do not build external-link workarounds.
