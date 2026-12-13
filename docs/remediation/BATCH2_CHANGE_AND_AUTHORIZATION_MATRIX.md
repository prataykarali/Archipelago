# Batch 2 Change & Authorization Matrix

- **Date:** 2026-12-13 (UTC+05:30)
- **Research Branch:** `sigir/vercel-layout-v1` @ `2933733` (before Batch 2 docs commit)
- **Status:** `GOVERNANCE & AUTHORIZATION LEDGER — ZERO MUTATIONS EXECUTED IN BATCH 2`

---

## 1. Change Impact & Authorization Matrix (Decisions A–F)

| Decision ID | Scope Summary | Specific Target Artifacts (ONLY Upon Approval) | Reversibility & Rollback Anchor | Blocking Pre-Conditions | Current Owner Sign-Off |
|---|---|---|---|---|---|
| **Decision A** *(Path A vs B)* | Corpus Alignment (`105` declared, `43` declared-only, `18` unmanifested) | `corpus_manifest.json`, `cumulative_passages.jsonl`, `fix01h_passage_processing_manifest.json`, `arctic_v5_safe_passages.npy` (+ new `.meta.json`), new HF candidate branch `sigir2027-verified-v5-2` | **Reversible** on new versioned HF branch (`main` @ `0bd19a9b...` / `3aa89d88...`, `sigir2027-verified-v5-1` @ `1a6fb1f4...` / `57b2e793...` preserved) | `license_gate.py` commercial filter intact; Pearson strictly Option C (`0` full text); `D14.11-B6` pinned extraction if Path A runs | `PENDING OWNER APPROVAL` (`Path A` / `Path B`) |
| **Decision B** *(Taxonomy + DS)* | Domain Ontology Unification (`12` vs `18` vs `20` labels + `Distributed Systems`) | `provenance.py` (`DOMAIN_MAP`), `catalog_types.py`, `d14_schema.py`, `evidence_selection.py`, `suggestions.py`, `routes/{library,graph,candidate_corpus}.py`, `ui/js/04-start-new-chat.js`, `library.html`, `academic_graph.html`, `chat-operations.html` | **Git-reversible** (`raw_domain` retained on every passage/node) | Explicit Owner choice between `DS-Option 1` (13th domain), `DS-Option 2` (map to Net/OS/DSA), or `DS-Option 3` (`OUT_OF_CANONICAL_SCOPE`); confirm 3 divergent `CANONICAL_DOMAINS` vs `ACADEMIC_DOMAINS` spellings | `PENDING OWNER APPROVAL` (`B1` + `DS-Option 1/2/3`) |
| **Decision C** *(Identity + Attrib)* | Backfill `17,900` `document_id` + `65/75` CC attribution + `62` HF titles | New versioned `cumulative_passages.jsonl`, `corpus_manifest.json`, `SOURCE_MASTER_REGISTRY.csv`, `host_inference/engine/corpus_titles.py` (`OPEN_CORPUS_TITLES`) | **Reversible** (additive versioned artifact; raw V5 preserved; untraceable rows remain quarantined) | Verified SHA-256 / DOI / Dagstuhl / ACL Anthology / colophon verification — zero guessing allowed | `PENDING OWNER APPROVAL` |
| **Decision D** *(Rights + Serving)* | Separate Policy Hold (`80/80`), `19` Unresolved Rights, Attribution & Pearson Option C | New versioned `fix01h_source_processing_review_manifest` & `fix01h_passage_processing_manifest`, `SOURCE_MASTER_REGISTRY.csv`, research-env `PassageRightsGate` config | **Reversible** (`df71639e...` & `PROHIBITED_BY_CAMPAIGN_POLICY` PDF lock preserved) | Legal/edition review of `14 UNRESOLVED_SOURCE_SCOPE` + `5 MATERIAL_OR_EDITION_REVIEW`; CC-BY/SA attribution complete before any text exposure; Pearson strictly Option C | `PENDING OWNER APPROVAL` |
| **Decision E** *(Graph Gold Pilot)* | Stratified Human Adjudication (`STANDARD_PILOT_PENDING_QUALIFICATION` `864` / `72` pairs first) | New human adjudication worksheet + sealed key, pre-registered calibration spec, new versioned promotion ledger + V5.x Kùzu copy (runtime behind `ARCHIPELAGO_V5_GRAPH_ENABLED` + `human_gold_qualified`) | **Reversible** (`05b00dab...` & `67f5eadf...` & `OKF v1/v2` untouched) | Reconcile `FIX07.pilot_registry` (`E#####`) to verified `EvidencePassage` IDs; `>=2` domain annotators + 3rd adjudicator; lock `alpha >= 0.70` & precision targets before inspecting yield; Decisions C/D passage clearance | `PENDING OWNER APPROVAL` |
| **Decision F** *(Security + Vercel)* | Remediate `30` Cloudflare Findings (`12H`, `15M`, `3L`) & Align `archipelago-sigir` | Python/JS security patches (`BATCH2_SECURITY_PRIORITY_MATRIX.md`), strip `subscription_id` from `data/catalogs/pearson_bookshelf.json`, Supabase Auth `AUTH-008` & RPC verification, re-link `.vercel/` to `sigir1/archipelago-sigir`, later `hf_revision.py` pin promotion | **Git- & Vercel-snapshot reversible** (`origin/session3-stable` untouched; credential rotation if Pearson UUID compromised) | Explicit Owner authorization for Pearson catalog scrub/rotation, Supabase Prod/Staging Auth toggles, and any Vercel preview/prod re-link or deploy | `PENDING OWNER APPROVAL` |

---

## 2. Batch 2 Prohibited Actions Compliance Check (`16 / 16` Enforced)

| # | Prohibited Action (Batch 2 Boundary) | Batch 2 Status | Verification Basis |
|---:|---|---|---|
| 1 | Promote any of the `1,728` FIX07 slots | **NOT DONE** (`0` promoted) | No Kùzu/ledger scripts modified or run R/W |
| 2 | Change any Kùzu semantic-verification or promotion flags | **NOT DONE** (`945,936` `False`) | All Kùzu queries run strictly `read_only=True` |
| 3 | Rewrite the original FIX07 ledger | **NOT DONE** (`67f5eadf...` intact) | Read-only HF download verified |
| 4 | Modify frozen 36Q (`D10`, `Day-6`) or 50Q question text or labels | **NOT DONE** | SHA-256 re-verified in Step 3 |
| 5 | Change algorithmic qrels into synthetic human gold | **NOT DONE** (`0/50`, `0/731`) | `qrels.tsv` & `passage_qrels.json` SHA-256 unchanged |
| 6 | Merge OKF graphs into V5 | **NOT DONE** | `okf_graph*.json` SHA-256 unchanged & isolated |
| 7 | Ingest Pearson full text | **NOT DONE** (`0` passages) | Option C enforced (`0` Pearson code/data changes) |
| 8 | Lift source-rights holds | **NOT DONE** (`9,848` HOLD, `0` serving-elig.) | `fix01h` manifests untouched |
| 9 | Modify pinned HF `main` or `sigir2027-layout-v1` revisions | **NOT DONE** (`0bd19a9b...`, `3aa89d88...`) | Re-verified in `/tmp/batch2_candidate_verifier.json` (`PASS`) |
| 10 | Upload or promote candidate HF branch (`sigir2027-verified-v5-1`) | **NOT DONE** (`1a6fb1f4...`, `57b2e793...` read-only) | Zero HF commits / `hf_revision.py` untouched |
| 11 | Deploy to Vercel | **NOT DONE** | Only `vercel inspect --json` & `GET /api/health` |
| 12 | Modify `origin/session3-stable` | **NOT DONE** (`4c8f6e90...`) | Verified via `git rev-parse origin/session3-stable` |
| 13 | Modify production Supabase or security configuration | **NOT DONE** | Zero SQL/Auth mutations; read-only inspection only |
| 14 | Claim the graph improves retrieval or answer quality | **NOT DONE** | Reported `0` accepted edges & `36/36` parity |
| 15 | Claim the current system is scientifically validated | **NOT DONE** | Marked `NOT SCIENTIFICALLY VALIDATED` |
| 16 | Generate manuscript performance numbers from unqualified data | **NOT DONE** | Zero fabricated or unqualified benchmark numbers |

---

## 3. Master Authorization Sign-Off Record (Owner Use Only)

- **Decision A (Corpus Alignment):** `[ ] Approve Path A (OA Ingest)`  |  `[ ] Approve Path B (Freeze 80 Sources)`
- **Decision B (Domain Ontology & `Distributed Systems`):** `[ ] Approve B1 + DS-Option 1 (13th)`  |  `[ ] Approve B1 + DS-Option 2 (Map)`  |  `[ ] Approve B1 + DS-Option 3 (Isolate)`  |  `[ ] Approve B2`
- **Decision C (Passage ID & Attribution):** `[ ] Approve Option C1 (Verified Recovery + Fail-Closed)`  |  `[ ] Approve Option C2 (Quarantine Non-Day01)`
- **Decision D (Rights & Policy Separation):** `[ ] Approve Option D1 (Targeted Rights Resolution + Option C)`  |  `[ ] Approve Option D2 (Retire 19 + OA Replace)`
- **Decision E (Graph Adjudication Pilot):** `[ ] Approve Option E1 (Stage A 300-slot Standard Pilot)`  |  `[ ] Approve Option E2 (Direct Gold Only)`
- **Decision F (Security & Parity Hardening):** `[ ] Approve Option F1 (Full P0/P1/P2 + Later Parity Sync)`  |  `[ ] Approve Option F2 (P0 Code Only)`
- **Candidate HF Branch Promotion (`sigir2027-verified-v5-1`):** `[ ] Hold`  |  `[ ] Authorize promotion to main + host_inference/hf_revision.py`
