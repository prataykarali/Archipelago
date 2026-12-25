# Archipelago — Second Test Repair and Validation Audit Report

- **Generated (UTC):** `2026-12-25T15:17:50.691321+00:00`
- **Citation Snapshot Date:** `2026-12-25`
- **Objective:** Verifiable, source-backed, internally consistent academic metadata (zero fabrication, zero unverified merges, zero licensing bypass, zero ranking formulas).

## Phase 0 — Frozen Inputs & SHA-256 Verification

| File | Role | Size (bytes) | SHA-256 |
|------|------|-------------:|---------|
| `test1.xlsx` | First-test compact reference (`bibliometric30.v1`) | 49487 | `c364328b7c71bc5e6d92b01e15a950a5c815834cfd42fe788f3d3a5e3d931b03` |
| `test.xlsx` | First-test expanded reference (`bibliometric83.v2`) | 131136 | `578295379f58e19f3f9c2e0a5ee56691594c17685929c75d1312cf1600a30d53` |
| `2nd.xlsx` | Second-test base input (frozen) | 27652 | `00cfd373a5914181bdc77ce37b5e4ed499bf5cd653330118673ae5d837014e57` |
| `2st.xlsx` | Second-test expanded input (frozen) | 48188 | `00644a73c7be442d926bad0895b74c98b4a1634bf63a95f80ea7310a609612a1` |

## Coverage Comparison (Before vs After Repair vs Test 1)

| Sheet | Test 1 Base | 2nd Base (Before) | **Repaired Base** | Test 1 Expanded | 2st Expanded (Before) | **Repaired Expanded** |
|-------|------------:|------------------:|------------------:|----------------:|----------------------:|----------------------:|
| AUTHORS | 98.69% | 43.18% | **330/440 (75.0%)** | 89.78% | 49.19% | **858/1232 (69.6%)** |
| PUBLICATIONS | 91.3% | 0.0% | **62/64 (96.9%)** | 27.39% | 0.0% | **70/240 (29.2%)** |
| PAPERS | 97.78% | 41.03% | **155/156 (99.4%)** | 56.4% | 30.15% | **192/325 (59.1%)** |

> Note: Numeric coverage in `AUTHORS` is intentionally **selective** rather than artificially maximized because 10/44 authors are unresolved or had homonym-conflated profiles rejected during Phase 1 verification.

## Phase 1 — Author Metadata Repair (44 Authors)

### Mode Breakdown
- **OpenAlex-verified (`oa_verified`):** 32
- **Semantic Scholar-verified (`s2_verified`, clean):** 2
- **Unresolved — homonym conflation rejected (`unresolved_conflated`):** 7
- **Unresolved — no profile found (`unresolved_missing`):** 3

### Complete 44-Author Adjudication Ledger

| Original ID | Repaired ID | Name | ORCID | Mode | h | Cites | Pubs | Rejected IDs | Rationale |
|-------------|-------------|------|-------|------|---:|------:|-----:|--------------|-----------|
| `author:9fd379e23f343dd4` | `author:A5092725276` | Heonuk Ha | 0000-0002-5614-5095 | `oa_verified` | 4 | 26 | 11 | — | ORCID v3.0 confirms Heonuk Ha, Univ. of Michigan / UT Dallas, cohort DOI present. |
| `author:s2:2185796495` | `author:A5089597721` | Oshma Chakoory | 0000-0002-9706-4275 | `oa_verified` | 3 | 46 | 8 | — | ORCID v3.0 confirms Oshma Chakoory, Université Clermont Auvergne, cohort DOI present. |
| `author:s2:1796637` | `author:A5065664708` | Vincent Barra | 0000-0002-8975-222X | `oa_verified` | 25 | 2682 | 175 | — | ORCID v3.0 confirms Vincent Barra, LIMOS / Université Clermont Auvergne, cohort DOI present. Minor outlier works noted in OA profile. |
| `author:s2:39838457` | `author:A5021892252` | Emmanuelle Rochette | 0000-0001-5180-9916 | `oa_verified` | 18 | 1097 | 80 | — | ORCID v3.0 confirms Emmanuelle Rochette, CHU Clermont-Ferrand (FR), matching pediatrics/clinical domain (cohort DOI not listed publicly on ORCID). |
| `author:s2:145576452` | `author:A5053859235` | Loïc Blanchon | 0000-0001-8842-0162 | `oa_verified` | 26 | 4795 | 100 | — | ORCID v3.0 confirms Loïc Blanchon, GReD Clermont-Ferrand (FR), matching reproduction/placenta domain. |
| `author:s2:3753934` | `author:A5077019788` | Vincent Sapin | 0000-0002-7452-315X | `oa_verified` | 54 | 10612 | 426 | — | ORCID v3.0 resolves to Vincent Sapin (0 public works/employments); OpenAlex A5077019788 matches Clermont-Ferrand biomedical career. |
| `author:s2:102205400` | `author:A5011288919` | Étienne Merlin | 0000-0001-6527-7893 | `oa_verified` | 28 | 2767 | 201 | — | ORCID v3.0 confirms Étienne Merlin, CHU Clermont-Ferrand / Université Clermont-Auvergne (FR). |
| `author:s2:144664490` | `author:A5111519838` | Maguelonne Pons | NOT_PUBLICLY_REPORTED | `oa_verified` | 8 | 239 | 30 | — | No ORCID reported; OpenAlex A5111519838 matches cohort paper and Inserm/CHU Clermont-Ferrand. |
| `author:s2:1952414` | `author:A5028069517` | Denis Gallot | 0000-0003-2182-4781 | `oa_verified` | 40 | 6519 | 349 | rejected_s2=1952414 | CRITICAL REPAIR: Rejected conflated 2st.xlsx S2 1952414 (59-yr career mixing 1968-1989 hepatobiliary surgeon with OB/GYN). Switched to clean OpenAlex A5028069517 + ORCID 0000-0003-2182-4781 (GReD / Université Clermont-Auvergne). |
| `author:s2:2323546581` | `author:A5069277012` | Sophie Comtet-Marre | 0000-0001-9669-6150 | `oa_verified` | 11 | 845 | 31 | — | ORCID v3.0 confirms Sophie Comtet-Marre, cohort DOI present. |
| `author:s2:2130409` | `author:A5002447097` | Pierre Peyret | 0000-0003-3114-0586 | `oa_verified` | 42 | 7155 | 168 | — | ORCID v3.0 confirms Pierre Peyret (101 public works matching microbiome/genomics). |
| `author:s2:29589835` | `author:s2:29589835` | James D. McCabe | NOT_PUBLICLY_REPORTED | `s2_verified` | 5 | 110 | 25 | — | No OpenAlex author ID; S2 29589835 matches NASA computing/networking career (1994-2012, 25 works). Verified non-conflated S2-only profile. |
| `author:be65a7af95be4ee3` | `author:s2:2299300578` | Shuo Wang | 0000-0002-4095-5253 | `s2_verified` | 4 | 32 | 16 | rejected_oa=A5100400183 | CRITICAL REPAIR: Rejected conflated OpenAlex A5100400183 (mixes Tsinghua AI-policy with 2012-2022 NOx emissions & biomaterials). Kept ORCID-verified Tsinghua profile + clean S2 2299300578 (16 AI-policy/ethics works, 2024-2026). |
| `author:s2:3048761` | `author:A5078398236` | Peyman Givi | 0000-0002-9557-5768 | `oa_verified` | 33 | 5036 | 208 | — | ORCID v3.0 confirms Peyman Givi, Univ. of Pittsburgh (US), quantum CFD/fluid dynamics works. |
| `author:s2:50503429` | `author:A5024577147` | Andrew J. Daley | 0000-0001-9005-7761 | `oa_verified` | 52 | 13407 | 215 | — | ORCID v3.0 confirms Andrew Daley, Univ. of Strathclyde / Univ. of Oxford (GB), cohort DOI present. |
| `author:s2:1862171` | `author:A5112064657` | Dimitri J. Mavriplis | NOT_PUBLICLY_REPORTED | `oa_verified` | 59 | 12300 | 318 | — | OpenAlex A5112064657 cleanly matches Dimitri Mavriplis (Univ. of Wyoming / NASA Ames CFD career). |
| `author:s2:47501228` | `author:A5081853656` | Mujeeb Rehman Malik | NOT_PUBLICLY_REPORTED | `oa_verified` | 44 | 8064 | 208 | rejected_orcid=0000-0003-1804-4709 | CRITICAL REPAIR: Rejected false OpenAlex-attached ORCID 0000-0003-1804-4709 (belongs to Barakathullah Malik Mohamed, SUTD Singapore). OpenAlex A5081853656 cleanly matches NASA Langley Mujeeb R. Malik. |
| `author:s2:2116407564` | `author-unverified:2116407564` | Brett Williams | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_oa=A5079998937, rejected_s2=2116407564, rejected_orcid=0000-0001-6307-1779 | CRITICAL REPAIR: Rejected ALL conflated profiles — OA A5079998937 & ORCID 0000-0001-6307-1779 (paramedic educator, SA/AU, 548 works) and S2 2116407564 (mixes 2026 Honey Soy Milk nursing paper). Co-program cluster preserved for P06/P09/P10 lineage only; NOT merged with P07 by name. |
| `author:s2:2069154759` | `author-unverified:2069154759` | Jeffrey Valentine | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_s2=2069154759 | Rejected conflated S2 2069154759 (mixes 2007 FHS education initiative with 1997/2002 materials-science papers). |
| `author:s2:2600378581` | `author-unverified:2600378581` | John Bergman | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_s2=2600378581 | Rejected conflated S2 2600378581 (mixes 2007 FHS with 2006 Marine Forces Reserve and 1965 Rice Tuition article). |
| `author:s2:49154246` | `author-unverified:49154246` | M. Morgan | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_s2=49154246 | Rejected conflated S2 49154246 (mixes 2007 FHS with 47 sociology/9-11 papers spanning 1993-2021). |
| `author:s2:2114064972` | `author-unverified:2114064972` | Joshua Klein | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_s2=2114064972 | Rejected conflated S2 2114064972 (mixes 2007 FHS with 2012 Aiptasia lipidomics and 2024 SAE VICTORY papers). |
| `author:s2:2006248470` | `author:A5047593984` | Jorge Pinera | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | rejected_s2=2006248470 | Rejected S2 2006248470 (adds unverified 2013 database paper). Using clean single-work OpenAlex stub A5047593984 (1/1 COMPLETE). |
| `author-unverified:97a2aea90ec95420` | `author-unverified:97a2aea90ec95420` | Katie Harvey | IDENTITY_UNRESOLVED | `unresolved_missing` | — | — | — | — | No OpenAlex, S2, or ORCID profile found after search. |
| `author-unverified:c9e95d8fba3b3b55` | `author:A5054305539` | Jacob Geistweidt | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | — | Recovered clean single-work OpenAlex stub A5054305539 (1/1 COMPLETE: P07 only). |
| `author-unverified:e078de6932fd98fa` | `author:A5058603421` | Benjamin Itz | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | — | Recovered clean single-work OpenAlex stub A5058603421 (1/1 COMPLETE: P07 only). |
| `author-unverified:3163a727116f6cd6` | `author-unverified:3163a727116f6cd6` | Eric Rode | IDENTITY_UNRESOLVED | `unresolved_missing` | — | — | — | — | No OpenAlex, S2, or ORCID profile found after search. |
| `author-unverified:5f5b487069ebdf07` | `author-unverified:5f5b487069ebdf07` | Rebekah Sosland | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_oa=A5069473598 | Held unresolved: OpenAlex A5069473598 links 2007 FHS paper to Caltech/JPL Mars rover engineer without independent identity confirmation (also incomplete 6/14 inventory). |
| `author-unverified:a5dd656676c790bd` | `author-unverified:a5dd656676c790bd` | Brett Williams | IDENTITY_UNRESOLVED | `unresolved_missing` | — | — | — | — | Preserved strictly separate from P06/P09/P10 Brett Williams (never merge solely on name). No verified persistent profile. |
| `author:s2:69481841` | `author:A5036624448` | James Greathouse | NOT_PUBLICLY_REPORTED | `oa_verified` | 4 | 65 | 14 | — | OpenAlex A5036624448 cleanly matches James Greathouse, NASA JSC / Orion career. |
| `author:s2:29317540` | `author:A5007207274` | Benjamin S. Kirk | NOT_PUBLICLY_REPORTED | `oa_verified` | 14 | 1606 | 52 | rejected_orcid=0000-0002-2972-4489 | CRITICAL REPAIR: Rejected false OpenAlex-attached ORCID 0000-0002-2972-4489 (belongs to Benjamin Kirk, Sheffield Hallam Univ., GB, PE education). OpenAlex A5007207274 cleanly matches NASA JSC libMesh/CFD. |
| `author:s2:46208270` | `author:A5036696904` | Randolph P. Lillard | NOT_PUBLICLY_REPORTED | `oa_verified` | 11 | 339 | 32 | — | OpenAlex A5036696904 cleanly matches Randolph P. Lillard, NASA JSC/Ames aeroheating. |
| `author:s2:32866363` | `author:A5007455066` | Tuan Truong | NOT_PUBLICLY_REPORTED | `oa_verified` | 2 | 26 | 6 | rejected_s2=32866363 | CRITICAL REPAIR: Rejected conflated S2 32866363 (mixes NASA Orion with 2015 truck vibration paper). Switched to clean OpenAlex A5007455066 (NASA JSC / Orion). |
| `author:s2:2066645691` | `author:A5056031837` | Phil Robinson | NOT_PUBLICLY_REPORTED | `oa_verified` | 3 | 35 | 7 | — | OpenAlex A5056031837 cleanly matches Phil Robinson, NASA JSC CFD. |
| `author:s2:15416240` | `author:A5108753183` | Christopher J. Cerimele | NOT_PUBLICLY_REPORTED | `oa_verified` | 13 | 724 | 27 | — | OpenAlex A5108753183 cleanly matches Christopher J. Cerimele, NASA JSC aerocapture/EDL. |
| `author:s2:101462608` | `author-unverified:101462608` | N. Bartel | IDENTITY_UNRESOLVED | `unresolved_conflated` | — | — | — | rejected_oa=A5027039976, rejected_s2=101462608 | CRITICAL REPAIR: Rejected BOTH conflated profiles — OA A5027039976 (1994 radio astronomy + 2018 psychology) and S2 101462608 (German education + Russian astrophysics + heat exchangers). |
| `author:s2:2563174645` | `author:A5019636295` | Efrain Quezada | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | — | Clean single-work OpenAlex stub A5019636295 (1/1 COMPLETE: P09 only). |
| `author:s2:2530145034` | `author:A5112082521` | Chris Pratt | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | rejected_s2=2530145034 | Rejected conflated S2 2530145034 (adds 1992 Pantex high explosives). Using clean single-work OpenAlex stub A5112082521 (1/1 COMPLETE). |
| `author:s2:2535991042` | `author:A5098465287` | Matt Geistweidt | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | — | Clean single-work OpenAlex stub A5098465287 (1/1 COMPLETE: P10 only). |
| `author:s2:47839362` | `author:A5112082522` | Bryce Klein | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | rejected_s2=47839362 | Rejected conflated S2 47839362 (adds 1990 Building Act & 2016 biogas/anti-poaching). Using clean single-work OpenAlex stub A5112082522 (1/1 COMPLETE). |
| `author:s2:2273475680` | `author:A5098229270` | Cassandra Pate | NOT_PUBLICLY_REPORTED | `oa_verified` | 0 | 0 | 1 | rejected_s2=2273475680 | Rejected unverified S2 2273475680 (links 2005 FHS student to 2019-2024 ML microscopy without confirmation). Using clean single-work OpenAlex stub A5098229270 (1/1 COMPLETE). |
| `author:s2:1766712` | `author:A5050142728` | Roy Rada | 0000-0002-1048-5879 | `oa_verified` | 29 | 6448 | 340 | — | ORCID v3.0 confirms Roy Rada, Univ. of Maryland Baltimore County (US), AI/healthcare ethics domain. |
| `author:s2:3939651` | `author:A5087347339` | Donna S. Reese | 0000-0002-5586-6106 | `oa_verified` | 8 | 342 | 59 | — | ORCID v3.0 confirms Donna Reese, Mississippi State Univ. (US), CS education/software eng. domain. |
| `author:s2:16927171` | `author:A5020033857` | Frank Sandon | NOT_PUBLICLY_REPORTED | `oa_verified` | 5 | 95 | 96 | rejected_s2=16927171 | CRITICAL REPAIR: Rejected conflated 2st.xlsx S2 16927171 (1,954 citations inflated by 2021 'Elementary Statistics' book & unrelated high-cite works). Switched to clean OpenAlex A5020033857 (93 works, 1924-1976, Biometrika/Mathematical Gazette). |

## Phase 2 — Publication / Venue Repair (9 Original → 8 Canonical Venues)

Consolidated `41st` and `43rd AIAA/ASME/SAE/ASEE Joint Propulsion Conference & Exhibit` into canonical OpenAlex conference series `venue:S7407089015` (preserving exact edition names in `PAPERS` cell comments). All HTML entities (`&amp;`, `&amp;amp;`) decoded.

| Venue ID | Name | Category | ISSN-L | DOAJ (API) | h-index | i100 | Total Works | Total Cites | Cited % |
|----------|------|----------|--------|------------|--------:|-----:|------------:|------------:|--------:|
| `venue:S196139623` | Artificial Intelligence | Journal | 0004-3702 | No (verified absent in DOAJ API) | 326 | 1009 | 4864 | 537785 | 76.2% |
| `venue:S2764830807` | The Mathematical Gazette | Journal | 0025-5572 | No (verified absent in DOAJ API) | 53 | 23 | 26412 | 25489 | 21.0% |
| `venue:S2764853569` | Biomarker Research | Journal | 2050-7771 | Yes (DOAJ API verified — directory listing, not a ranking) | 99 | 98 | 1093 | 43262 | 89.7% |
| `venue:S4210190517` | AI & Society | Journal | 0951-5666 | No (verified absent in DOAJ API) | 132 | 196 | 3961 | 95432 | 83.2% |
| `venue:S4306499433` | AIAA Aerospace Sciences Meeting and Exhibit | Conference | NOT_APPLICABLE | NOT_APPLICABLE | 121 | 184 | 15069 | 177595 | 82.3% |
| `venue:S53336109` | AIAA Journal | Journal | 0001-1452 | No (verified absent in DOAJ API) | 302 | 1707 | 27226 | 890198 | 89.0% |
| `venue:S7407089015` | AIAA/ASME/SAE/ASEE Joint Propulsion Conference & Exhibit (JPC) | Conference | NOT_APPLICABLE | NOT_APPLICABLE | 62 | 21 | 5406 | 47284 | 84.2% |
| `venue:S975621743` | PRESENCE Virtual and Augmented Reality | Journal | 1054-7460 | No (verified absent in DOAJ API) | 147 | 220 | 1384 | 128307 | 84.1% |

## Phase 3 — Paper Metadata Repair (13 Papers)

| # | Paper ID | DOI | Type | Yr | Orig Date | Repaired Date (Prec) | OA Cites | CR Cites | S2 Cites (Inf) | OC Non-Self / Self | FWCI | RCR |
|---|----------|-----|------|---:|-----------|----------------------|---------:|---------:|----------------|--------------------|-----:|----:|
| P01 | `3df697e4-8663-5f84-8cc7-37a49ab0d104` | `10.1007/s00146-025-02466-9` | article | 2025 | 2025-07-28 | 2025-07-28 (day) | 7 | 2 | 2 (0) | INSUFFICIENT_SOURCE_DATA / INSUFFICIENT_SOURCE_DATA | 2.70 | NOT_APPLICABLE |
| P02 | `c870eb2b-f50f-528f-b35d-158c9c007bd3` | `10.1186/s40364-024-00557-1` | article | 2024 | 2024-02-14 | 2024-02-14 (day) | 20 | 15 | 15 (2) | INSUFFICIENT_SOURCE_DATA / INSUFFICIENT_SOURCE_DATA | 5.84 | 1.93 |
| P03 | `a2a232e8-e421-5bd7-a7b7-467445d0447c` | `10.1162/pres.1995.4.2.110` | article | 1995 | 1995-01-01 | 1995-01 (month) | 1 | 0 | 0 (0) | 1 / 0 | 0.00 | NOT_APPLICABLE |
| P04 | `f2595506-2f1f-5261-87f3-e861cc8ca37f` | `10.1007/s00146-025-02687-y` | editorial | 2025 | 2025-10-15 | 2025-10-15 (day) | 0 | 0 | 0 (0) | 0 / 0 | NOT_APPLICABLE | NOT_APPLICABLE |
| P05 | `97e41316-1a8d-5645-add0-ff7714689ec6` | `10.2514/1.j059183` | article | 2020 | 2020-08-01 | 2020-08 (month) | 64 | 44 | 47 (0) | INSUFFICIENT_SOURCE_DATA / INSUFFICIENT_SOURCE_DATA | 1.65 | NOT_APPLICABLE |
| P06 | `b0392876-d02d-5b2e-9bde-70561874cce9` | `10.2514/6.2007-5154` | conference-paper | 2007 | 2012-06-18 | 2007-07-08 (day) | 0 | 0 | 0 (0) | 0 / 0 | 0.00 | NOT_APPLICABLE |
| P07 | `74bf92da-a470-54cc-88cc-b001fae014e5` | `10.2514/6.2007-5353` | conference-paper | 2007 | 2012-06-18 | 2007-07-08 (day) | 0 | 0 | None (NOT_FOUND_AFTER_SEARCH) | 0 / 0 | 0.00 | NOT_APPLICABLE |
| P08 | `88d3e568-7989-530e-a63f-ca9cf58cec8f` | `10.2514/6.2007-603` | conference-paper | 2007 | 2007-06-18 | 2007-01-08 (day) | 22 | 17 | 23 (0) | INSUFFICIENT_SOURCE_DATA / INSUFFICIENT_SOURCE_DATA | 11.69 | NOT_APPLICABLE |
| P09 | `66eb86a5-523b-51fc-9234-dee3029ca786` | `10.2514/6.2005-3518` | conference-paper | 2005 | 2012-06-19 | 2005-07-10 (day) | 0 | 0 | 0 (0) | 0 / 0 | 0.00 | NOT_APPLICABLE |
| P10 | `f1741965-c88d-51ee-9c71-cccd3cb9013e` | `10.2514/6.2005-3907` | conference-paper | 2005 | 2012-06-19 | 2005-07-10 (day) | 0 | 0 | 0 (0) | 0 / 0 | 0.00 | NOT_APPLICABLE |
| P11 | `7a311388-a63d-5c03-aa2c-2623730c48dc` | `10.1016/0004-3702(86)90034-2` | article | 1986 | 1986-02-01 | 1986-02 (month) | 14 | 5 | 15 (0) | INSUFFICIENT_SOURCE_DATA / INSUFFICIENT_SOURCE_DATA | 0.00 | NOT_APPLICABLE |
| P12 | `f632962d-39a6-5795-ac44-b20cbe323ca1` | `10.1016/0004-3702(85)90088-8` | book-review | 1985 | 1985-09-01 | 1985-09 (month) | 5 | 2 | 3 (0) | INSUFFICIENT_SOURCE_DATA / INSUFFICIENT_SOURCE_DATA | NOT_APPLICABLE | NOT_APPLICABLE |
| P13 | `7b731976-c597-5b35-9679-0d6ed7de17cc` | `10.1017/s002555720020644x` | book-review | 1945 | 2016-11-03 | 1945-02 (month) | 1 | 1 | 0 (0) | 1 / 0 | NOT_APPLICABLE | NOT_APPLICABLE |

## Phase 4 — Duplicate-Title Investigation & Adjudication

### `Artificial intelligence` — Verdict: **DISTINCT_PUBLICATIONS_SHARING_TITLE** (RETAIN_ALL_RECORDS)
- **Rationale:** Distinct DOIs, distinct publication years, distinct author cohorts/lists, distinct conference editions or journal volumes/pages, and distinct OpenAlex/Crossref/S2 record IDs. Not duplicates and not different editions/versions of the same paper.

| Paper ID | DOI | Year | Date | Authors | Venue / Edition | Vol/Iss/Page | Type | OpenAlex ID | S2 ID |
|----------|-----|-----:|------|---------|-----------------|--------------|------|-------------|-------|
| `7a311388-a63d-5c03-aa2c-2623730c48dc` | `10.1016/0004-3702(86)90034-2` | 1986 | 1986-02 | Roy Rada | Artificial Intelligence | vol=28, iss=1, page=119-121 | article | `W1481644349` | `4a3e4c5a0d1ebb4784fae65b5ca30bf3e61c9fdb` |
| `f632962d-39a6-5795-ac44-b20cbe323ca1` | `10.1016/0004-3702(85)90088-8` | 1985 | 1985-09 | Donna S. Reese | Artificial Intelligence | vol=27, iss=1, page=127-128 | book-review | `W1973969782` | `2742cb39f64183a7e46351697ed2070b56f846d5` |

### `Fredericksburg High School Aeroscience Program - Nozzle and Fuel Grain Material Study` — Verdict: **DISTINCT_PUBLICATIONS_SHARING_TITLE** (RETAIN_ALL_RECORDS)
- **Rationale:** Distinct DOIs, distinct publication years, distinct author cohorts/lists, distinct conference editions or journal volumes/pages, and distinct OpenAlex/Crossref/S2 record IDs. Not duplicates and not different editions/versions of the same paper.

| Paper ID | DOI | Year | Date | Authors | Venue / Edition | Vol/Iss/Page | Type | OpenAlex ID | S2 ID |
|----------|-----|-----:|------|---------|-----------------|--------------|------|-------------|-------|
| `74bf92da-a470-54cc-88cc-b001fae014e5` | `10.2514/6.2007-5353` | 2007 | 2007-07-08 | Katie Harvey; Jacob Geistweidt; Benjamin Itz; Eric Rode; Rebekah Sosland; Brett Williams | 43rd AIAA/ASME/SAE/ASEE Joint Propulsion Conference &amp; Exhibit | vol=None, iss=None, page=None | conference-paper | `W4247244878` | `None` |
| `f1741965-c88d-51ee-9c71-cccd3cb9013e` | `10.2514/6.2005-3907` | 2005 | 2005-07-10 | Chris Pratt; Matt Geistweidt; Bryce Klein; Cassandra Pate; Brett Williams | 41st AIAA/ASME/SAE/ASEE Joint Propulsion Conference &amp; Exhibit | vol=None, iss=None, page=None | conference-paper | `W2325719613` | `697b3ff7260a59eb8978baf35949a2b725a8af19` |

## Phase 5 & 6 — Data Model, Missingness & Ranking Eligibility Safety

- **Missingness Vocabulary:** Explicit tokens used consistently across BOTH workbooks: `NOT_PUBLICLY_REPORTED`, `NOT_FOUND_AFTER_SEARCH`, `LICENSE_RESTRICTED`, `NOT_APPLICABLE`, `IDENTITY_UNRESOLVED`, `PROVIDER_UNAVAILABLE`, plus preserved `metric_registry.py` states `INSUFFICIENT_SOURCE_DATA`.
- **Ranking Eligibility Safety:** Zero ranking algorithms, weights, or composite scores implemented. Unresolved/conflated authors (`10/44`) are `Excluded — identity unresolved`. Incomplete OpenAlex/S2-only profiles are explicitly held (`Hold — global profile completeness unverified; not eligible for topic ranking`). Verified global profiles carry `Eligible (global profile only; not auto-qualified for topic ranking)`.
- **Defect Register:** 15 defects catalogued in `SECOND_TEST_DEFECT_REGISTER.csv`.
