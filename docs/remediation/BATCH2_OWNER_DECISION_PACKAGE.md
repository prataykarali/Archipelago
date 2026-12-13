# Archipelago SIGIR 2027 — Batch 2 Owner Decision Package

- **Date:** 2026-12-13 (UTC+05:30)
- **Research Branch:** `sigir/vercel-layout-v1` @ `2933733` (`2933733496766caf2c4ab74a36ec30e437bef10a`, 7 Batch 1 commits ahead of `fe059e0`)
- **Production Branch:** `origin/session3-stable` @ `4c8f6e901fd6a70a01ce085d9581795e681e7a95` (strictly isolated, untouched)
- **Blue Branch:** `codex/blue-research-v2` @ `4b038263ac9490e6078aadade7a844a2cc75e844` (strictly isolated, untouched)
- **Candidate HF Release (`sigir2027-verified-v5-1`):**
  - `Prataykarali/Library_books`: `1a6fb1f43f9f6735019521125f3d2cbf9f6e7bc8` (pinned `main` & `sigir2027-layout-v1` unchanged at `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7`)
  - `Prataykarali/graphier`: `57b2e7931541950b526b5967bf9c2532b0154adf` (pinned `main` & `sigir2027-layout-v1` unchanged at `3aa89d8875c9ad673ee86c39b76fb15b57399efe`)
  - **Fresh Batch 2 Verifier Receipt (`/tmp/batch2_candidate_verifier.json`):** `hf_release_verify.py --full --library-revision sigir2027-verified-v5-1 --graph-revision sigir2027-verified-v5-1` → **`PASS=10, UNKNOWN=0, FAIL=0` (`exit_code=0`, `116/116` payload match, `pinned_main_intact=PASS`)**.
- **Batch 2 Scope Attestation:** Strictly read-only preparation. Zero corpus mutations, edge promotions, protected evaluation modifications, HF pinned uploads, or Vercel/Supabase/security changes were performed.

---

## Executive Decision Overview (`6` Owner Decisions — All Pending Approval)

| Decision | Topic | Blocking Dependency | Recommended Option (`NOT APPROVED YET`) | Companion Batch 2B Report |
|---|---|---|---|---|
| **A** | Corpus Alignment (`43` declared-only vs `80` ingested vs `18` unmanifested) | `0/36` D10, `0/38` 50Q, & `0/130` OKF V5 answerability | **Path A** (Controlled OA-cleared ingest of eligible declared PDFs + absent-domain OA books; block commercial & Pearson full text) | [BATCH2_CORPUS_RECONCILIATION_PLAN.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_CORPUS_RECONCILIATION_PLAN.md) |
| **B** | Canonical Domain Ontology (`5` schemes, `20` labels, `Distributed Systems`) | Incompatible ingestion, UI, graph & eval filters; `3` absent domains | Single **12-domain key table (`CANONICAL_DOMAINS`)**, ratify `14` aliases, isolate/explicitly route `Distributed Systems` (`1,607`) | [BATCH2_DOMAIN_ONTOLOGY_CROSSWALK.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_DOMAIN_ONTOLOGY_CROSSWALK.md) |
| **C** | Passage Identity & Bibliographic Recovery (`17,900` `document_id`, `65/75` attrib) | CC-BY legal compliance & passage traceability | Deterministic hash-verified backfill from publisher/DOI/HF records; fail-closed quarantine on untraceable rows (never guess) | [BATCH2_CORPUS_RECONCILIATION_PLAN.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_CORPUS_RECONCILIATION_PLAN.md) |
| **D** | Rights, Attribution & Serving Policy (`19` holds vs policy vs Pearson Option C) | `0` serving-eligible passages; `4` domains zero-staged | Decouple `PROHIBITED_BY_CAMPAIGN_POLICY` from `19` real rights holds; clear top zero-domain blockers first; enforce Pearson Option C | [BATCH2_CORPUS_RECONCILIATION_PLAN.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_CORPUS_RECONCILIATION_PLAN.md) |
| **E** | Graph Validation & Human Gold Adjudication (`1,728` FIX07 / `78,828` Kùzu pairs) | `0` accepted semantic edges; `36/36` graph-on/off parity | Execute `GRAPH_VALIDATION_PROTOCOL.md` strictly on `STANDARD_PILOT_PENDING_QUALIFICATION` (`864` slots / `72` pairs) first; keep OKF isolated | [GRAPH_VALIDATION_PROTOCOL.md](file:///home/pratay-karali/Desktop/archipelago/GRAPH_VALIDATION_PROTOCOL.md) |
| **F** | Security (`30` findings) & Live Vercel Parity (`10773fb` `DIVERGENT`) | `12 HIGH` vulnerabilities (`AUTH-001..003`, XSS, scrubber, citations); demo parity gap | Remediate P0 (`12 HIGH`) + P1 (`15 MEDIUM`) before deploying aligned `sigir1/archipelago-sigir` research preview; never touch prod | [BATCH2_SECURITY_PRIORITY_MATRIX.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_SECURITY_PRIORITY_MATRIX.md), [BATCH2_DEPLOYMENT_PARITY_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_DEPLOYMENT_PARITY_REPORT.md) |

---

## Decision A — Corpus Alignment (`105` Declared vs `80` Ingested)

### 1. Current Evidence
- `corpus_manifest.json` declares `105` documents (`33` books, `72` papers); `cumulative_passages.jsonl` (`90262625...e7`) contains `23,352` passages across `80` `source_id`s (`62` in both + `18` unmanifested w/ `4,992` passages; `43` declared-only PDFs w/ `0` passages: `17` OSTEP chapters, `1` `Deisenroth_Math_For_ML`, `25` foundational AI/IR papers).
- Evaluation & OKF mismatch: **`0/36` D10** (`D10_S3_ANSWERING_BEFORE_AFTER_36Q.csv`, `c10a7da5...99`), **`0/38` Protected 50Q** (`queries_heldout_50.json`, `9e394309...3a`), and **`0/64` (OKF v1) / `0/130` (OKF v2)** `doc_refs` exist in V5's `80` ingested sources (`26` of OKF's `doc_refs` are in the `43` declared-only PDFs; `0` in ingested `80`). Three canonical domains (`Compiler Design`, `Automata Theory`, `Information Security`) have `0` V5 passages, whereas D14 V3 (`D14_SOURCE_INVENTORY.csv`) already cataloged `68` `APPROVED_OA` sources (`11,768` passages) across all `12` domains (minus `2` `ACQUISITION_FAILED` papers: `LeCun1998_ConvNets`, `Rumelhart1986_Backpropagation`).

### 2. Available Alternatives (Mutually Exclusive)
- **Path A — Controlled OA Ingestion into V5 Candidate:** Ingest the verified OA-cleared subset of the `43` declared-only PDFs (e.g., `OSTEP` 17 chapters, `Deisenroth_Math_For_ML`, and license-verified OA papers among the `25`, excluding `ACQUISITION_FAILED` unless cleanly re-acquired) + D14 V3 OA sources covering `Automata Theory`, `Compiler Design`, and `Information Security` into a new versioned V5.x corpus snapshot — after passing `archipelago/corpus/license_gate.py` (`PROHIBITED_TITLE_PATTERNS` blocking CLRS, Tanenbaum, Dragon Book, Silberschatz, Hopcroft, Sommerville, Stallings, Russell & Norvig, Pearson). Reconcile the `18` unmanifested sources cleanly into the manifest or quarantine.
- **Path B — Freeze V5 strictly to Existing `80` Ingested Sources:** Do not ingest any additional PDFs; reconcile manifest & `18` unmanifested sources around the `80`-source snapshot, retire all V1-lineage (`okf_graph.json`) and missing-source claims from V5 reporting, narrow multi-domain curriculum claims to covered domains, and treat D10 36Q (`0/36`) and Protected 50Q (`0/38`) as historical V1/V2 artifacts only (designing D15 `>= 160`-question evaluation solely over the cleared subset of the `80` sources).

### 3. Technical Consequences
- **Path A:** Requires running pinned extraction (post-`D14.11-B6`), generating fresh embeddings (`arctic_v5_safe_passages.npy` + missing `meta.json`), updating `corpus_manifest.json` / `SHA256SUMS.json` on a new HF candidate branch, and reconciling Kùzu candidate nodes (`CandidateConcept` / `EvidencePassage`). Eliminates the `43`-PDF dead-end in `api/library/data` reader vs search parity.
- **Path B:** Zero new PDF parsing; requires pruning/segregating the `43` uningested PDFs from active search claims and updating runtime manifests to report `80` sources cleanly.

### 4. Scientific Consequences
- **Path A:** Restores all `12` curriculum domains, recovers `26` OKF-referenced foundational AI/OS documents for genuine V5 passage grounding, and makes comparative/multi-hop queries over foundational LLM/RAG/OS works empirically testable on V5.
- **Path B:** Forces narrowing SIGIR 2027 domain & coverage claims away from `Compiler Design`, `Automata Theory`, `Information Security` and foundational Transformer/RAG/OSTEP benchmarks unless covered solely by a new 80-source query cohort.

### 5. Rights & Security Consequences
- Under both paths, `license_gate.py::PROHIBITED_TITLE_PATTERNS` strictly blocks all commercial textbooks and Pearson remains Option C (metadata-only, `0` full text). Path A must explicitly verify per-paper licence & URL provenance on all `25` arXiv/conference papers (`LeCun1998`, `Rumelhart1986` remain excluded unless verified) before ingestion.

### 6. Recommended Option
**RECOMMENDATION (NOT APPROVED): Path A (Controlled OA Ingestion + Missing-Domain OA Integration into a Versioned V5.x Candidate)** — combined with freezing historical `50Q` / `Day-6` as historical instruments and running `D15` on the newly qualified corpus. Path A satisfies SIGIR 12-domain coverage without touching commercial works. *(If timeline/compute budget dictates Path B instead, owner explicitly accepts narrowing domain claims in D16.)*

### 7. Exact Artifacts That Would Change
- `corpus_manifest.json`, `cumulative_passages.jsonl`, `fix01h_passage_processing_manifest.json`, `arctic_v5_safe_passages.npy` (+ `.meta.json`), HF candidate branch `sigir2027-verified-v5-2` (NOT `main` until final release), `provenance_v5.{json,md}`, and downstream Kùzu graph snapshot.

### 8. Reversibility
- **Reversible** if executed on a **new versioned candidate branch/directory** (`sigir2027-verified-v5-2`), keeping `0bd19a9b...`, `3aa89d88...`, `sigir2027-verified-v5-1`, and `cumulative_passages.jsonl` (`90262625...`) immutable.

### 9. Required Authorization
- Explicit Owner selection of **Path A** vs **Path B**, plus disposition sign-off on the `18` unmanifested sources and `2` missing-hash/failed-acquisition D14/V5 papers.

---

## Decision B — Canonical Domain Ontology (`5` Schemes, `20` Labels, `Distributed Systems`)

### 1. Current Evidence
- Five domain schemes disagree (`BATCH2_DOMAIN_ONTOLOGY_CROSSWALK.md`): `CANONICAL_DOMAINS` (`12`), `ACADEMIC_DOMAINS` (`12`, diverging on `Compilers & Languages`, `Automata & Computation`, `Mathematics for Computing`), V5 raw labels (`20`: `5` exact, `14` unapproved `PROPOSED_ALIAS`, `1` `NO_CANONICAL_DOMAIN` = `Distributed Systems` w/ `3` sources / `1,607` staged passages / `3,972` Kùzu concepts), OKF v2 (`14` w/ `282/631` fallback to `General Computer Science`), and ad-hoc code maps (`evidence_selection.py` collapsing Automata into `COMPILERS`; `04-start-new-chat.js:240` silent `'ai'` fallback). Three canonical domains have `0` V5 passages; four domains have `0` staged passages due to rights quarantine.

### 2. Available Alternatives
- **Option B1 (Recommended Canonical Key + Sub-Decision on `Distributed Systems`):** Standardize on `CANONICAL_DOMAINS` (`catalog_types.py`) as the single canonical key across corpus, graph, retrieval, UI, and eval; ratify the `14` `PROPOSED_ALIAS` entries in `provenance.py::DOMAIN_MAP` (retaining `raw_domain` alongside `canonical_domain`); split `DOMAIN_AUTOMATA` from `DOMAIN_COMPILERS` in `evidence_selection.py`; and replace remaining UI/route silent fallbacks with `"UNKNOWN"`. Choose explicitly for `Distributed Systems` (`1,607` staged passages):
  - **DS-Option 1:** Promote `Distributed Systems` as a **13th canonical domain** (and audit `LIPICS-DISC-2025-38` / `LIPICS-OPODIS-*` boundary labels).
  - **DS-Option 2:** Map `Distributed Systems` (uniformly or source-by-source) to `Computer Networks` / `Operating Systems` / `Data Structures & Algorithms` to keep a strict `12`-domain curriculum.
  - **DS-Option 3:** Isolate `Distributed Systems` as **`OUT_OF_CANONICAL_SCOPE`** (`canonical_domain = null`) excluded from 12-domain coverage claims while retained in provenance.
- **Option B2:** Adopt `ACADEMIC_DOMAINS` (`d14_schema.py`) string spellings everywhere instead of `CANONICAL_DOMAINS` (requires updating `license_gate.py` & `catalog_types.py`).

### 3. Technical Consequences
- Eliminates silent `Unknown -> AI & Machine Learning` distortion and 3-way string mismatches between backend corpus validation and frontend UI filters (`library.py`, `graph.py`, `04-start-new-chat.js`). Requires a shared domain registry synced cleanly across `archipelago/` and `host_inference/` (Vercel root isolation rule).

### 4. Scientific Consequences
- Prevents artificial domain inflation (`352` multi-domain concept name collisions cannot be disambiguated cleanly without a locked domain ontology) and keeps domain ablation/gap tables mathematically consistent (`12` vs `13` domains stated upfront).

### 5. Rights & Security Consequences
- Directly affects `license_gate.py:89` (`if spec.domain not in CANONICAL_DOMAINS -> reject`), preventing valid OA papers from being rejected or misrouted solely due to alias string drift.

### 6. Recommended Option
**RECOMMENDATION (NOT APPROVED): Option B1 (`CANONICAL_DOMAINS` key standard + ratify the `14` `PROPOSED_ALIAS` mappings preserving `raw_domain` + separate `DOMAIN_AUTOMATA`) + DS-Option 3 (`OUT_OF_CANONICAL_SCOPE` until explicit curriculum taxonomy choice) OR DS-Option 1 (`13th domain` if Distributed Systems papers remain headline evaluation targets).** Owner must pick DS-Option `1`, `2`, or `3` explicitly.

### 7. Exact Artifacts That Would Change
- `archipelago/release/provenance.py` (`DOMAIN_MAP` `approved=True`), `okf/graph/d14_schema.py`, `archipelago/corpus/catalog_types.py`, `host_inference/engine/evidence_selection.py`, `host_inference/engine/suggestions.py`, `host_inference/hostapp/routes/{library,graph,candidate_corpus}.py`, `host_inference/ui/{js/04-start-new-chat.js,library.html,academic_graph.html,fragments/chat-operations.html}`.

### 8. Reversibility
- **Reversible** in code & versioned mapping specs provided `raw_domain` is always preserved on every passage, concept, and manifest record.

### 9. Required Authorization
- Explicit Owner sign-off on: (1) `CANONICAL_DOMAINS` vs `ACADEMIC_DOMAINS` naming for the 3 divergent domains, (2) the `14` proposed aliases, and (3) `DS-Option 1 / 2 / 3` for `Distributed Systems`.

---

## Decision C — Passage Identity & Bibliographic Recovery (`17,900` Missing `document_id`, `65/75` Attribution)

### 1. Current Evidence
- `17,900 / 23,352` passages (`76.65%`) across `75 / 80` sources lack `document_id`, `section`, and `passage_sha256` (`531` `day01_papers` + `17,369` `UNKNOWN` origin), though **100%** carry `document_sha256`, `page`, `text_sha256`, and a `FIX01H` `pilot_passage_key` join.
- Attribution gap (`80` ingested): `65/80` missing `title`, `65/80` missing `source_url`, `75/80` missing `author` (only `5` `day01_base` books are complete; `10` LIPIcs papers have title+URL without author). `62/105` declared HF documents lack `OPEN_CORPUS_TITLES` entries.

### 2. Available Alternatives
- **Option C1 (Deterministic Verification Recovery):** Deterministically populate `document_id` ONLY via verified `(source_id, document_sha256)` match against immutable files in `Library_books`, and recover verified `title`, `author`, `edition`, `year`, `source_url` from authoritative publisher/DOI registries (Dagstuhl Drops API, ACL Anthology, SpringerLink, official OA colophons) pinned to file SHA-256 — leaving any unverifiable field explicitly `UNKNOWN` and permanently quarantining any passage whose `document_sha256` fails verification.
- **Option C2 (Quarantine-All Non-`day01_base`):** Quarantine all `17,900` passages missing `document_id` permanently, shrinking the usable corpus to only the `5` `day01_base` books (`5,452` raw passages; only `2,934` currently dev-staged across `LEVIN`+`KELLER`+`MIT`).

### 3. Technical Consequences
- **Option C1** unlocks deterministic `/api/page-view` routing and citation rendering across all verified sources cleanly without guessing. **Option C2** collapses coverage to discrete math/combinatorics (`2,934` staged passages).

### 4. Scientific Consequences
- **Option C1** enables multi-domain evaluation while guaranteeing every cited `[S#]` links deterministically to an exact audited document + PDF SHA-256 + physical page.

### 5. Rights & Security Consequences
- All CC-BY / CC-BY-SA licences (`23,352/23,352` passages) legally mandate author/title/URL/licence attribution; leaving `75/80` missing authors blocks lawful release even if internal policy holds are lifted. Neither option ever invents metadata.

### 6. Recommended Option
**RECOMMENDATION (NOT APPROVED): Option C1 (Hash-Verified Deterministic `document_id` + Publisher/DOI-Verified Bibliographic Recovery, Fail-Closed Quarantine on Unverified Records).**

### 7. Exact Artifacts That Would Change
- New versioned enrichment manifest & updated V5.x `cumulative_passages.jsonl`, `corpus_manifest.json`, `SOURCE_MASTER_REGISTRY.csv`, and `host_inference/engine/corpus_titles.py::OPEN_CORPUS_TITLES`.

### 8. Reversibility
- **Reversible** when written as a new additive versioned artifact/branch preserving raw V5 `cumulative_passages.jsonl` (`90262625...`) untouched.

### 9. Required Authorization
- Owner approval to run scripted DOI/Dagstuhl/ACL/PDF-colophon metadata verification against the pinned PDFs and backfill verified `document_id` + attribution fields on a new candidate corpus revision.

---

## Decision D — Rights & Serving Policy (`19` Unresolved Sources, Policy Holds & Pearson Option C)

### 1. Current Evidence
- `SOURCE_RIGHTS_AND_ATTRIBUTION_MATRIX.md` & `/tmp/batch2_ro_audit.json` establish five distinct layers:
  1. `80/80` (`23,352` passages) are `production_authorized=false`, `PROHIBITED_BY_CAMPAIGN_POLICY` (internal policy).
  2. `61` sources (`13,504` passages) are `DEV_STAGED_ONLY` (`53 PUBLISHER_TEXT_CONDITIONAL`, `7 GENERAL_TEXT_CONDITIONAL`, `1 HAILPERIN_DERIVATIVE_CONDITIONAL`).
  3. **`19` fully quarantined sources (`9,845` + `3` in `LEVIN-DMOI3-2021` = `9,848`)** carry real unresolved holds: **`14` `UNRESOLVED_SOURCE_SCOPE`** (`HILDEBRAND-OPTIMIZATION-BOOK1`, `WATT-ENG-DBDESIGN-2014` [conflicting `CC-BY-NC-SA-3.0`], `LIPICS-ECRTS-2025-15`, `LIPICS-SEA-2020-25`, + `10` Springer OA titles) and **`5` `MATERIAL_OR_EDITION_REVIEW`** (`ANGELOPOULOU-CORG-2022`, `ERICKSON-ALGORITHMS`, `HEFFERON-LINALG-4E`, `ODS-PSEUDOCODE`, `OPENINTRO-STATISTICS-4E`).
  4. `75/80` lack legal CC attribution (`author`/`title`/`URL`).
  5. `40` Pearson books have `0` ingested passages; live check recorded `SINGLEUSER` SSO + `/catalogue` `AccessDenied`.

### 2. Available Alternatives
- **Option D1 (Layered Remediation, Research-Only Scope First):**
  - Keep **public/production redistribution OFF** (`original_pdf_redistribution=PROHIBITED_BY_CAMPAIGN_POLICY`) and keep **Pearson strictly Option C** (ISBN-matched metadata & `/page/{n}` deep-links only, `0` full text).
  - Resolve targeted high-impact rights holds cleanly first (especially the `5` `MATERIAL_OR_EDITION_REVIEW` OA textbooks — `ERICKSON-ALGORITHMS`, `ODS-PSEUDOCODE`, `HEFFERON-LINALG-4E`, `OPENINTRO-STATISTICS-4E` — and the Springer CC-BY-4.0 `UNRESOLVED_SOURCE_SCOPE` exclusion pages) or replace quarantined sources with clean D14 V3 OA equivalents; quarantine `WATT-ENG-DBDESIGN-2014` (`CC-BY-NC-SA-3.0`) unless NC compliance is explicitly adjudicated.
  - Keep research/demo passage exposure restricted to attributed (`title+author+URL+license`) passages (`CONDITIONAL_TEXT_SCOPE_REVIEW` resolved) and authorized research accounts until owner explicitly approves any broader demo/serving policy.
- **Option D2 (Retire Quarantined `19` Sources Permanently):** Permanently exclude all `19` quarantined sources (`9,848` passages, emptying ML/AI/algorithms/data_structures unless Decision A Path A replaces them via D14 V3 OA sources) and operate strictly on attributed dev-staged CC-BY / CC-BY-SA passages.

### 3. Technical Consequences
- **Option D1** recovers algorithms (`ERICKSON-ALGORITHMS`), data structures (`ODS-PSEUDOCODE`), ML/AI (`SPRINGER-*`), linear algebra (`HEFFERON`), and statistics (`OPENINTRO`) once page exclusions / edition scopes are verified. **Option D2** requires Decision A Path A ingest to refill the 4 emptied domains.

### 4. Scientific Consequences
- Either D1 remediation or D2 replacement is mandatory so ML, AI, DSA, algorithms, linear algebra, and statistics do not remain zero-staged or empty in Kùzu.

### 5. Rights & Security Consequences
- Prevents CC-BY/SA breach (no unattributed excerpt serving), prevents accidental NC/ND violation (`WATT-ENG-DBDESIGN-2014`), keeps commercial Pearson text out of storage/embeddings (`license_gate.py`), and never conflates CC licensing with automatic project redistribution approval.

### 6. Recommended Option
**RECOMMENDATION (NOT APPROVED): Option D1 (Targeted Rights Resolution of `19`-Source Backlog + Strict Attribution Gate + Continued `PROHIBITED_BY_CAMPAIGN_POLICY` PDF Hold + Pearson Option C).** *(IfSpringer page-exclusion review proves ambiguous, fall back cleanly to Option D2 + D14 OA ML/AI replacements.)*

### 7. Exact Artifacts That Would Change
- `fix01h_source_processing_review_manifest`, `fix01h_passage_processing_manifest` (new versioned manifest, preserving `df71639e...` intact), `SOURCE_MASTER_REGISTRY.csv`, and `PassageRightsGate` config on authorized research env only.

### 8. Reversibility
- **Reversible** if versioned manifests are created additively and production serving remains `production_authorized=false`.

### 9. Required Authorization
- Explicit Owner/Principal-Investigator sign-off on: (1) acceptable license family rules (e.g., whether ShareAlike / NC sources are allowed in controlled research inference vs excluded), (2) prioritizing the `19`-source legal/edition review, and (3) any future research-demo serving policy transition (separate from production redistribution, which remains PROHIBITED).

---

## Decision E — Graph Validation & Human Gold Adjudication (`1,728` FIX07 / `78,828` Kùzu Pairs)

### 1. Current Evidence
- V5 Kùzu (`05b00dab...`) has `22,987` `CandidateConcept` nodes, `78,828` `CandidatePair` nodes, `945,936` structural `CANDIDATE_SLOT` edges (`0` semantic_verified, `0` graph_promotion_approved), `85,125` `PAIR_CONTEXT`, `36,560` `MENTIONED_IN`, and `11,540` `EvidencePassage` (`60` sources).
- FIX07 ledger (`67f5eadf...`) has `1,728` slots (`864` `STANDARD_PILOT_PENDING_QUALIFICATION` = `72` pairs, `576` `DEFER_DIAGNOSTIC_FLAG` = `48` pairs, `288` `DEFER_DRAFT_IDENTITY` = `24` pairs), `0` accepted. **`0/1,728`** FIX07 IDs match Kùzu `pair_key`/`slot_key`/`evidence_id` strings directly; by concept-ID join, only **`276/864`** Standard Pilot slots (`23/72` pairs) resolve to Kùzu `CandidatePair -> EvidencePassage` (`48` w/ `document_id` & attribution). Within Standard Pilot `REQUIRES` (`144` slots), **`0`** have NLI `>= 0.5` whereas **`31`** have CPL `>= 0.5`.
- OKF v1/v2 fixtures have **`0/64` and `0/130`** `doc_refs` in V5 ingested sources (`26` in declared `105`).

### 2. Available Alternatives
- **Option E1 (`GRAPH_VALIDATION_PROTOCOL.md` Staged Protocol — Recommended):**
  1. Keep `DEFER_DIAGNOSTIC_FLAG` (`576`), `DEFER_DRAFT_IDENTITY` (`288`), and `OKF v1/v2` locked/isolated.
  2. Resolve `FIX07.pilot_registry` (`E#####`) evidence pointers or join Kùzu `EvidencePassage` records strictly from verified source passages (`0` invented links).
  3. Execute **Stage A** double-blind + 3rd-adjudicator human annotation (`>= 2` domain-qualified annotators, Krippendorff's `alpha >= 0.70`) on a **300-slot stratified sample** from `STANDARD_PILOT_PENDING_QUALIFICATION` (`50` slots/relation across NLI/CPL high/mid/negative-control strata, covering the `72` pairs).
  4. If post-pilot power analysis requires `>= 300` **unique pairs**, run **Stage B** from the cleared Kùzu `78,828`-pair pool on disjoint calibration vs validation splits, with **pre-registered precision targets** and strict separation of `HUMAN_VERIFIED` vs `CALIBRATED_MODEL_ACCEPTED` edges in a new versioned ledger (never mutating FIX07 ledger in place).
- **Option E2 (Minimal Direct Human-Gold Pilot Only):** Annotate and promote ONLY direct human-verified edges (`HUMAN_VERIFIED`) without calibrating/scaling automated NLI/CPL acceptance to remaining pairs (eliminates model calibration error at the cost of smaller validated graph size).

### 3. Technical Consequences
- Resolves the broken `full_slot_evidence_mapping_verified=false` blocker, tests `V5ReadOnlyGraphAdapter` / `NAVIGATION_ALLOWED_RELATIONS` on genuinely qualified edges, and breaks the `36/36` graph-on vs graph-off deadlock prior to D15.

### 4. Scientific Consequences
- Establishes non-circular, pre-registered graph validity metrics (`alpha >= 0.70`, confusion matrices, stratified precision including `REQUIRES` CPL vs NLI behavior and negative controls), making Arm B vs Arm D comparisons scientifically defensible at SIGIR 2027.

### 5. Rights & Security Consequences
- Annotators see only rights-cleared / dev-staged passages with verified locators (`locator_status == PASS`), and any downstream serving remains gated on Decision C/D passage eligibility.

### 6. Recommended Option
**RECOMMENDATION (NOT APPROVED): Option E1 (`GRAPH_VALIDATION_PROTOCOL.md` Stage A 300-slot Standard Pilot first, followed by Stage B disjoint pair expansion + pre-registered calibration ONLY after pilot `alpha >= 0.70` and Decision A/C/D resolution).**

### 7. Exact Artifacts That Would Change
- Post-approval ONLY: new `docs/remediation/FIX07_STANDARD_PILOT_ANNOTATION_WORKSHEET` (with sealed key), human adjudication receipts, pre-registered calibration spec, and a **new versioned** graph promotion ledger + updated V5.x Kùzu copy (`05b00dab...` & `67f5eadf...` remain immutable snapshots).

### 8. Reversibility
- **Reversible** via versioned promotion ledger and immutable baseline Kùzu/FIX07 snapshots (`05b00dab...`, `67f5eadf...`), controlled runtime-side by `ARCHIPELAGO_V5_GRAPH_ENABLED` + `human_gold_qualified`.

### 9. Required Authorization
- Explicit Owner approval of `GRAPH_VALIDATION_PROTOCOL.md` (sampling frame, precision targets per relation, annotator assignment / domain-qualified staffing, and calibration vs human-gold split rule) before launching human annotation.

---

## Decision F — Security (`30` Confirmed Findings) & Deployment Parity (`archipelago-sigir`)

### 1. Current Evidence
- Cloudflare 4-phase security audit (`SECURITY_AUDIT_REPORT.json`) confirmed **30 pre-existing findings**: **12 HIGH (`P0`)**, **15 MEDIUM (`P1`)**, **3 LOW (`P2`)** (`0` secrets leaked in Batch 1). Notable P0 risks include unauthenticated `/data/catalogs/pearson_bookshelf.json` exposing institutional `subscription_id` (`AUTH-001`), missing durable session revocation/CSRF in `host_research` (`AUTH-002`, `AUTH-003`), DOM/Stored XSS in markdown/roadmap JS (`XSS-01`, `XSS-02`), scrubber/citation bypasses (`SCRUB-01`, `CITE-01`), and URL/path-traversal/SSRF (`FIND-001..005`).
- Live Vercel `https://archipelago-sigir.vercel.app/` (`dpl_GQYKdvMiGFPd76Sr675gLiP42v62`, `sigir1`/`archipelago-sigir`, `READY`) serves `release_sha = 10773fbeb9ec67fa855f8ad718fcd006b1288b1f` (`origin/main`), `631` OKF concepts, and `364` V4.3 passages alongside `105` V5 PDFs (`DIVERGENT / PARTIAL PARITY` vs `sigir/vercel-layout-v1` @ `2933733`). Local `.vercel/repo.json` points to legacy `403` project `prj_yVvxBExHYiLa67oqnABK2vW9FfCS`.

### 2. Available Alternatives
- **Option F1 (Staged Hardening Before Research Redeploy — Recommended):**
  1. Fix all **12 P0 (`HIGH`)** findings + high-risk **P1 (`MEDIUM`)** items (`SEC-001..004`, `AUTH-004..007`, `FIND-006..009`, `XSS-03`, `CSP-01`, `REDIR-01`) on `sigir/vercel-layout-v1` (during `D14.12-B`), scrubbing committed `subscription_id`s from git catalog JSON and moving Pearson config to server env/private storage.
  2. Owner enables HaveIBeenPwned leaked-password protection (`AUTH-008`) & durable session RPC migration verification on Supabase Staging (`edokbtmhztkhndmxetpy`) & Prod (`spllaastejfwclllfndp`).
  3. Re-link research preview CLI/CI cleanly to `sigir1/archipelago-sigir` (leaving `origin/session3-stable` untouched) ONLY after Batch 2/Phase B–D gates pass, then promote HF candidate `sigir2027-verified-v5-1` alongside deployment verification.
- **Option F2 (P0-Only Hotfix on Code, Defer Infrastructure):** Patch only P0 code routes while keeping Supabase auth settings, CSP `unsafe-inline`, and Pearson fallback config deferred (leaves `P1`/`P2` exposure open).

### 3. Technical Consequences
- Fixing `SCRUB-01` & `CITE-01` directly closes false-citation leaks required by Phase E/H; fixing `FIND-004` & `AUTH-007` closes Batch 1 `/api/page-view` edge interactions; fixing `AUTH-001` + `SEC-001..003` prevents institutional credential exposure before D17 demo publication.

### 4. Scientific Consequences
- Eliminating `SCRUB-01` streaming bypass ensures experimental faithfulness/abstention runs cannot silently emit ungrounded citations.

### 5. Rights & Security Consequences
- Prevents unauthorized institutional subscription ID leakage (`AUTH-001`, `SEC-001..003`) and XSS/CSRF/SSRF exploitation. **No DNS, WAF, firewall, auth, Supabase, credential, or Vercel deploy mutation occurs without owner authorization.**

### 6. Recommended Option
**RECOMMENDATION (NOT APPROVED): Option F1 (`P0 12 HIGH` + `P1 15 MEDIUM` + `P2 3 LOW` sequenced hardening per `BATCH2_SECURITY_PRIORITY_MATRIX.md`, Supabase admin `AUTH-008` enablement, followed by aligned `sigir1/archipelago-sigir` research deployment verification after D14.12-A/B).**

### 7. Exact Artifacts That Would Change
- Code targets listed in `BATCH2_SECURITY_PRIORITY_MATRIX.md`, `data/catalogs/pearson_bookshelf.json` (strip `subscription_id`), Supabase Auth setting on `spllaastejfwclllfndp` & `edokbtmhztkhndmxetpy`, local `.vercel/` link (to `sigir1/archipelago-sigir` ONLY), and future `host_inference/hf_revision.py` pin update upon HF promotion approval.

### 8. Reversibility
- Code hardening PRs are **git-reversible**; credential rotation (if triggered for exposed Pearson IDs in git history) & Vercel deploy snapshots have platform rollback.

### 9. Required Authorization
- Owner approval for: (1) executing P0/P1/P2 code fixes, (2) stripping/rotating Pearson `subscription_id` & `data/catalogs/pearson_bookshelf.json`, (3) applying Supabase Auth `AUTH-008` / durable session RPC migration, and (4) future re-linking/deploying `sigir1/archipelago-sigir` (explicitly excluding `origin/session3-stable`).

---

## Corrected 14-Step D14–D18 Execution Sequence

Full milestone details & methodological justifications reside in [BATCH2_EVALUATION_QUALIFICATION_REPORT.md](file:///home/pratay-karali/Desktop/archipelago/docs/remediation/BATCH2_EVALUATION_QUALIFICATION_REPORT.md):
1. Engineering & Release-Integrity Gates (Batch 1 + Owner Decisions A–F + P0 security)
2. `D14.11-B6`: Model & extraction qualification (`lib-qwen` / Qwen config pinned on `12`-passage manifest)
3. `D14.12-A`: Corpus alignment (`Decision A`), domain taxonomy (`Decision B`), `document_id`/attribution backfill (`Decision C`), rights/policy separation + Pearson Option C (`Decision D`)
4. `D14.12-B`: Runtime/inference integration (dense index + `.meta.json`, live intent/evidence signals `1–12`, closed-world scrubber, citation validation)
5. `D14.13`: D10 `36Q` deterministic regression ONLY (strictly separate from Day-6 `36Q`)
6. `D14.14`: Manual review ONLY after valid V5 answerability & evidence fixtures exist
7. `D14.15`: Replace nonexistent "24 unseen" with a new **24-item diagnostic gap-filling suite** covering absent/zero-rights domains post-remediation (non-inferential)
8. `D14-N`: 10-day literature & novelty audit (`CourseMapper`, `LectureBank`, `GraphRAGProv`, etc.)
9. **Graph Qualification & Human-Gold Validation BEFORE D15** (`GRAPH_VALIDATION_PROTOCOL.md`, `Decision E`; OKF isolated)
10. `D15`: Pre-registered experimental design (`D15_EXPERIMENTAL_DESIGN_DRAFT.md`), Arm C implementation, immutable `50Q` preserved separately, and new **planned `>= 160`-question stratified paired cohort** (`>= 40`/condition: supported, partial, conflicting, unsupported — subject to pilot & power analysis) + separate **40–60** external generalization cohort
11. `BIG TEST V2`: End-to-end qualified integration evaluation
12. `D16`: SIGIR `sigconf` manuscript grounded exclusively in frozen Steps 8–11 artifacts
13. `D17`: Live SIGIR Demo (`archipelago-sigir.vercel.app`) verification
14. `D18`: Submission, anonymization, CFP, and independent reproducibility audit
