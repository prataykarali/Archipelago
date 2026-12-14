# Question Validation and Coverage Report (`metadata_aware_72q_v1`)

**Snapshot Release:** `460654496f423d88` | **Cohort Separation Status:** `PASS_ZERO_OVERLAP`

## 1. Suite Totals (No Fabrication Policy Enforced)

- **Target Slots:** `72` (`12 canonical domains x 6 types A-F`)
- **Valid Questions Constructed:** **`36 / 72`**
  - `VALID_DEV_STAGED_DIAGNOSTIC` (A/B/C/E in `dbms`, `dsa`, `math`, `prob`, `ai`, `se`): **`24`** (`serving_eligible = false`, `evidence_qualified = false`)
  - `VALID_ABSTENTION_DIAGNOSTIC` (Type F across all `12` domains): **`12`**
- **Unsupported Slots (`NOT_SUPPORTED_BY_SNAPSHOT`):** **`36 / 72`**
  - `12` Type D slots (all domains): `v5_accepted_semantic_edges = 0`.
  - `24` domain A/B/C/E slots across `os`, `net`, `cmp`, `aut`, `sec`, `coa`: `0` verified-ID V5 dev-staged passages (`cmp`/`aut`/`sec` have `0` V5 passages; `os`/`net`/`coa` are 100% `UNRESOLVED_UNMANIFESTED_SOURCE`).

## 2. Source & Publisher Diversity Findings

- **Unique Verified Sources Cited (across 24 evidence-bearing questions):** **`25`**
- **Max Questions Sharing Any Single Source:** **`2`** (`2/36 = 5.6%` of valid questions — zero single-document dominance).
- **Source Concentration (Herfindahl Index over 24 evidence questions):** `0.0444` (near uniform).
- **Publisher Distribution across Source Mentions:**
  - ACL Anthology: `5` source mentions
  - Independent Open Textbook / MIT OCW: `4` source mentions
  - LIPIcs / Schloss Dagstuhl: `21` source mentions

## 3. Graph & Abstention Readiness

- **Graph Reasoning:** **BLOCKED (`0/12` Type D slots valid).** Zero candidate edges were promoted or assumed accepted.
- **Abstention & Blocking Readiness:** **COMPLETE (`12/12` Type F slots valid).** Covers zero-passage domains (`cmp`, `aut`, `sec`), unmanifested-source domains (`os`, `net`, `coa`), edition-drifted sources (`AMAKOBE-SE-LIFECYCLE-2026`), conflicting/quarantined textbooks (`WATT`, `ERICKSON`, `ODS`, `HEFFERON`, `HILDEBRAND`, `SPRINGER`), and unresolved taxonomy splits (`Statistics`).

## 4. Mapping of the 18 Section 5 Evaluation Dimensions

Every question explicitly declares assessed dimension IDs (`evaluation_dimensions` 1-18): `1-8, 12-17` are actively testable in offline dev-staged + API contract harnesses; dimensions `10-11` (graph relation & direction correctness) remain blocked on Batch 2 Decision E; dimension `18` (runtime reliability/timeout) is verified separately via live harness instrumentation.
