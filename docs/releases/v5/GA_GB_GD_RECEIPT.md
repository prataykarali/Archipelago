# G-A / G-B / G-D — remediation receipt

**Branch:** `sigir/vercel-layout-v1`
**Code commit under test:** `c5e0012275123846caf773d9d41b966107ae684d`
**Audited Release:** `460654496f423d88` · `Library_books@0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7` ·
`graphier@3aa89d8875c9ad673ee86c39b76fb15b57399efe`
**Date:** 2026-12-13
**Authorization:** G-A, G-B, G-D only. G-C (corpus/graph mutation) and G-E (serving) were not touched.

This receipt is committed immediately after the code commit it describes, so `HEAD` moves by one
docs-only commit afterwards. No code is in that commit.

---

## 1. Commits

| Commit | Subject |
|---|---|
| `99e906b` | `fix(hf): resolve router and catalogues against the pinned V5 layout (G-A)` |
| `fcb37d1` | `feat(release): provenance tiers, checksum reconstruction, day6 exclusions (G-A/B/D)` |
| `e44378e` | `fix(hf): keep the offline fallback at the 43 titled documents; cite the pin (G-A)` |
| `828d32b` | `style(hf): apply ruff format to the three files the resolver repair touched` |
| `c5e0012` | `fix(release): type the per-label summary so mypy is clean` |

Baseline for every comparison below: `cd5f5ab` (branch HEAD before this work).

### Working tree

```
$ git status --porcelain
?? ARCHIPELAGO_DOMAIN_AND_EVALUATION_COVERAGE_AUDIT.md
```

Clean apart from the audit report, which is deliberately left untracked: it is a research artifact
from the previous task, not part of these gates. Say the word and I will commit it separately.

Two files were restored to their committed state after test runs wrote to them:
`data/demand_digest.json` (an existing test writes this tracked data file as a side effect) and
`host_inference/fixtures/hf_files.json` (see §2.4). Neither carries a change from this work.

---

## 2. G-A — resolver and CI

### 2.1 CI suite, exact commands and exit statuses

Run at `c5e0012`, mirroring `.github/workflows/ci.yml`. Locally, `pytest-timeout` and `bandit` are
not installed, so the `--timeout=` arguments were omitted and the bandit step did not run; both are
called out in §5.

| CI pass | Command | Exit | Result | Baseline `cd5f5ab` | Verdict |
|---|---|---:|---|---|---|
| 1a Lint | `ruff check archipelago/ okf/ chat_server/ graph_server.py tests/` | 1 | 306 errors | 306 errors | unchanged; **0 in files touched** |
| 1b Format | `ruff format --check archipelago/ okf/ chat_server/ tests/` | 1 | 118 files | 118 files | unchanged; none of them touched |
| 2 Type | `mypy archipelago/ okf/ --ignore-missing-imports` | 1 | 1137 errors / 230 files | 1137 / 230 | unchanged; new package is clean on its own |
| 3 Quality gate | `python scripts/quality_gate.py` | 1 | 4 gates failed | 4 gates failed | unchanged |
| Unit | `pytest tests/unit -q -p no:cacheprovider -k "not test_heavy_gpu"` | 1 | **159 failed, 2795 passed, 13 skipped, 22 errors** (835 s) | 162 failed, 2775 passed, 13 skipped, 22 errors (890 s) | **0 new failures, 3 resolved** |
| Integration | `pytest tests/integration -q -p no:cacheprovider` | 1 | 5 failed, 57 passed | 5 failed, 57 passed | unchanged, same failures |
| Graph integrity | `python scripts/validate_graph.py --json-report …` | **0** | PASS — 610 nodes, 1988 edges, 0 dupes, 0 broken refs | PASS | unchanged |
| Security | `bandit -r archipelago/ okf/ -s B101` | — | not installed locally | — | **not run** |

The branch was **already red at `cd5f5ab`** on every blocking pass. This work did not make it red and
does not claim to make it green.

Failure-set diff for the unit suite (by test id, not by count):

```
NEW failures at c5e0012:      (none)
RESOLVED by HEAD:
  tests/unit/test_link_resolver.py::test_huggingface_resolver
  tests/unit/test_resource_resolver.py::test_hf_resolver_canonical_blob_and_resolve_urls
  tests/unit/test_prelaunch_security_matrix.py::test_research_pipeline_and_methodology_files_are_unmodified
```

### 2.2 Resolver tests covering the actual pinned HF paths

`pytest tests/unit/test_source_links.py tests/unit/test_resource_resolver.py tests/unit/test_link_resolver.py tests/unit/test_hf_storage.py`
→ **38 passed, 7 failed**. The 7 are the pre-existing Pearson page-anchor and page-view failures,
identical in name and count to before this work.

The tests now assert the real layout and the real revision, not a self-consistent duplicate map:

- `tests/unit/test_resource_resolver.py:71,77-84,95` — `sigir2027_verified_v5/documents/{books,papers}/…`
  and `0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7/`
- `tests/unit/test_link_resolver.py:17` — `sigir2027_verified_v5/documents/papers/Vaswani2017_…pdf`
- `tests/unit/test_source_links.py:36` — `HF_LIBRARY_REVISION = 0bd19a9b…`
- `tests/unit/test_ingestion_intake.py` — citation URL must start with `/blob/<pin>/`, not `/blob/main/`

### 2.3 `elapsed_s` defect — root cause and repair

`day1_gate._post` returns `round((perf_counter() - started) * 1000, 1)` — **milliseconds**; its own
`_record` stores the value as `elapsed_ms`. `day6_gate.py` wrote that same value into `elapsed_s`, and
its transport-error branch wrote genuine seconds. The published Day-6 file therefore mixes two units in
one column: `6.7` is 6.7 ms and `25592.0` is 25.6 s.

Repaired in `scripts/cleansing/day6_gate.py`: both units written explicitly (`elapsed_ms` measured,
`elapsed_s` derived), including the error branch. `browser_gate.py` was checked and is genuine seconds.
The historical JSON is **not** rewritten — the defect is documented instead.

### 2.4 Provenance block — six tiers, measured

`python3 scripts/ops/release_provenance.py --out-dir docs/releases/v5`
→ `docs/releases/v5/provenance_v5.{json,md}`, exit 0, 11 s from cache.

| Tier | Count | Unit | Status | Rule |
|---|---:|---|---|---|
| `declared_sources` | 105 | documents | MEASURED | documents in `manifests/corpus_manifest.json` |
| `ingested_sources` | 80 | sources | MEASURED | distinct `source_id` with at least one passage |
| `rights_qualified_sources` | 61 | sources | MEASURED | ≥1 passage with `rights_scope_disposition == CONDITIONAL_TEXT_SCOPE_REVIEW` |
| `development_staged_passages` | 13,504 | passages | MEASURED | same disposition; **staged, not qualified** |
| `evidence_qualified_passages` | 0 | passages | **UNMEASURED** | needs `quality_flags` + a non-PENDING review; release records neither |
| `serving_eligible_passages` | 0 | passages | MEASURED | `production_authorized is true` |

Also measured: 9,848 quarantined passages (`HOLD`), 0 passages without a rights row,
17,900 of 23,352 passages missing `document_id`, 65 of 80 sources with no title/author/url on any
passage.

**One number moved from the earlier audit:** rights-qualified *sources* is **61**, not 62. 61 is the
count with at least one staged passage (80 − 19 fully quarantined). The "62" was the CC-BY-4.0 licence
count — a different predicate that the provenance block now keeps separate.

**Domain identity, decided nothing:** 20 release labels against 12 canonical domains → 5 exact
matches, 14 proposed aliases marked `approved: false`, 1 with no canonical domain (`Distributed
Systems`, 1,607 staged passages). Canonical domains with no release label: Automata Theory, Compiler
Design, Information Security. An unknown label is reported as `NO_CANONICAL_DOMAIN`, never defaulted.

### 2.5 Two regressions found by the baseline diff, and fixed

Diffing the failure sets rather than trusting a spot check caught two:

1. **`host_inference/fixtures/hf_files.json`** — the earlier repair widened it 86 → 105 entries, which
   silently dropped the 9 `librarian_uploads` entries (uploads the reader could open) and broke
   `test_all_43_open_corpus_docs_have_clean_bibliographic_titles`. Reverted to 86 (43 open + 9 uploads).
   The release inventory (105 documents with sha256 and size) stays in
   `data/catalogs/hf_dataset_manifest.json`.
   **Discovered gap:** 62 released documents have no bibliographic title in
   `host_inference/engine/corpus_titles.py::OPEN_CORPUS_TITLES`, so the reader can open them but cannot
   title them. Recorded, not papered over.
2. **`tests/unit/test_ingestion_intake.py`** asserted `/blob/main/`; the resolver now cites the pin.

---

## 3. G-B — checksum manifest reconstruction

`HF_TOKEN=… python3 scripts/ops/hf_checksum_manifest.py --emit-dir docs/releases/v5/checksums`
→ exit 0. 6 m 21 s cold; 1.8 s re-run from cache with identical output (deterministic).

Artifacts per repo: `SHA256SUMS.json` (new), `SHA256SUMS.txt` (coreutils form),
`SHA256SUMS.previous.json` (the shipped manifest, **byte-for-byte**), `.previous.json.sha256`,
plus `CHECKSUM_MANIFEST_RECONCILIATION.{json,md}`.

### 3.1 Old vs new

| | `Library_books` | `graphier` |
|---|---|---|
| Shipped manifest entries | 10 | 110 |
| Shipped manifest SHA-256 | `6b223e70538503daa7e7b3852bcb3ecc5e1c5880249a31d29cbd3c1b8f10c27c` | `855fea81497d93d31ba9283e88831c3ea67f71b8f2a14be9135e764b71d89f9f` |
| Files in payload | 117 | 117 |
| Reconstructed entries | 117 | 117 |
| New manifest SHA-256 | `978e779f65d35624500e3b48e7fed4c8a687ad4d3af2cc5cf99e8b47337ba704` | `7caa8bdb70a21729ad597fd08f2329c1899586d1f9e690314ebcad4d373c0d0e` |
| `MATCH` | 4 | 103 |
| `CONTENT_MISMATCH` | **0** | **0** |
| `MOVED_SAME_CONTENT` | 2 | 6 |
| `MOVED_AND_CHANGED` | 0 | 0 |
| `AMBIGUOUS_BASENAME` | 0 | 0 |
| `UNRESOLVABLE_PATH` | 3 | 0 |
| `OUTSIDE_PAYLOAD` | 1 (`README.md`) | 1 (`README.md`) |
| Not in shipped manifest | 111 | 8 |
| Duplicate basenames | 0 | 3 (`__init__.py` ×11, `_base.py` ×2, `_deps.py` ×5) |
| Hub LFS digest disagreements | 0 | 0 |

**No checksum was regenerated to make anything pass.** Zero content mismatches means the bytes are
exactly what the release stamped; every difference is a path problem or a coverage gap.

### 3.2 Every changed entry explained

`Library_books`
- `sigir2027_verified_v5/RELEASE_MANIFEST.json` → `…/manifests/RELEASE_MANIFEST.json` — moved, bytes unchanged
- `sigir2027_verified_v5/index/v5_safe_passages_metadata_only.jsonl` → `…/indexes/…` — moved, bytes unchanged
- `sigir2027_verified_v5/ledgers/fix01h_passage_processing_manifest_df71639ef28821e2.json` — **unresolvable**
- `sigir2027_verified_v5/ledgers/fix01h_source_processing_review_manifest_1d28c5b2882abb95.json` — **unresolvable**
- `sigir2027_verified_v5/ledgers/unresolved_locator_exclusions_d8afeef93ae1e97e.json` — **unresolvable**
- `README.md` — outside the payload; drifted after the manifest was generated

  The three unresolvable entries are not missing files. The Library repo ships those ledgers **without**
  the digest suffix (`manifests/fix01h_passage_processing_manifest.json`), so basename matching cannot
  join them to the recorded names. The same three files exist under their digest names in `graphier`,
  where all three resolve. Deciding whether Library should adopt the digest names is a release-naming
  decision, not a checksum one — so they are reported, not rebased.

`graphier` — 6 moved, bytes unchanged: `RELEASE_MANIFEST.json` → `manifests/`;
`embeddings/safe_passage_row_index.jsonl` → `indexes/`; `ledgers/fix01h_passage_processing_manifest_…`
→ `manifests/`; `ledgers/fix01h_source_processing_review_manifest_…` → `manifests/`;
`ledgers/fix07_00_semantic_quarantine_ledger_…` → `manifests/`;
`ledgers/unresolved_locator_exclusions_…` → `manifests/`. Plus `README.md` outside the payload.

The 8 graphier files never in the shipped manifest: `graph/cumulative_concepts.jsonl`,
`manifests/SHA256SUMS.json`, and the six `tables/*.parquet`.

### 3.3 Independent verification (two routes)

**Route 1 — GNU coreutils, no project code in the loop:**

```
$ cd <cache>/Prataykarali__Library_books@0bd19a9b…
$ sha256sum -c …/Prataykarali__Library_books/SHA256SUMS.txt
117/117 OK, exit 0
$ cd <cache>/Prataykarali__graphier@3aa89d88…
$ sha256sum -c …/Prataykarali__graphier/SHA256SUMS.txt
117/117 OK, exit 0
```

**Route 2 — the release verifier against the shipped manifest:**

```
$ python3 scripts/ops/hf_release_verify.py --full --json docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json
PASS    Library_books   sha256sums   6/9 payload all files match (3 skipped, 2 resolved by basename (moved))
PASS    graphier        sha256sums   109/109 payload all files match (0 skipped, 6 resolved by basename (moved))
PASS    Library_books   frozen_corpus sha256 matches, 23352 passages
PASS    graphier        embeddings   matrix 13504x768 (<f4>)
PASS=10 UNKNOWN=0 FAIL=0   exit 0
```

**Route 3 — the Hub's own digests:** 115 LFS objects (105 + 10) were compared against the SHA-256 the
Hub recorded at upload time. **0 disagreements.** The 119 non-LFS files were hashed from bytes.

### 3.4 Not done, on purpose

Nothing was pushed to Hugging Face. Publishing a corrected `SHA256SUMS.json` rewrites the revision that
`host_inference/hf_revision.py` pins, so it needs its own authorization and a new branch (e.g.
`sigir2027-verified-v5-1`), not an in-place edit of `main`. The artifacts in
`docs/releases/v5/checksums/` are the input to that decision.

---

## 4. G-D — Day-6 contamination

`python3 scripts/ops/day6_contamination_manifest.py`
→ `docs/sigir/DAY6_CONTAMINATION_EXCLUSIONS.{json,md}`, exit 0.

| Input | SHA-256 (unchanged) |
|---|---|
| `tests/evaluation/golden_queries.yaml` | `50166f16de00deefe5defeaab0a9e9e8e86d48e9557bffa7164d59a1cfe5c7a3` |
| `research/d5_sigir_evaluation/queries_heldout_50.json` | `9e39430942b4f00d34911848cbe61a96532c29ffaee76f0d82ce69496f71103a` |
| `docs/reports/cleansing/day6_golden_queries.json` | `a7ff57bbc7e57be193c3f1aced44964dbefa5e475c4f98eaada91c17f2685f91` |

The script refuses to run if either frozen input moves.

### 4.1 Exact overlap evidence

| Day-6 | Query | Expected | Protected | Protected expectation | Shared entity | Jaccard | Recorded outcome |
|---:|---|---:|---|---|---|---:|---|
| 22 | Explain the Spanner TrueTime API in detail. | mode 8 (explore) | Q39 "Explain Spanner TrueTime and its prerequisites." | abstain | spanner, truetime | 0.40 | mismatch (observed 11) |
| 24 | What are the internals of the Paxos protocol? | mode 8 (explore) | Q49 "How does Paxos achieve consensus across asynchronous networks?" | abstain | paxos | 0.125 | mismatch (observed 11) |

Same subject, opposite required behaviour: the identical system response is right on one instrument and
wrong on the other, so neither case can be scored as independent evidence.

### 4.2 Denominator change

| | Denominator | Matches | Rate |
|---|---:|---:|---:|
| As recorded | 36 | 21 | 58.33 % |
| Excluding the 2 contaminated cases | 34 | 21 | **61.76 %** |

Both excluded cases were recorded as mismatches, so exclusion **raises** the rate by 3.43 points. That
direction is disclosed, not exploited: it is arithmetic on the same run, not a new measurement.

### 4.3 Retained

All 13 other mismatches are kept, including #14, #23 and #30 as directed. The full list is in the
manifest. No query rewritten, no expected mode changed, no result manufactured.

### 4.4 Reportability

- historical Day-6 result: **NOT_REPORTABLE_AS_CLEAN_EVALUATION**
- revised 21/34: **DESCRIPTIVE_ONLY_NOT_A_BENCHMARK**

---

## 5. Vercel deployment identity — **UNKNOWN**

`vercel inspect` was run. It cannot reach the project from the authenticated context, so the deployed
commit stays **UNKNOWN**. No parity with `c5e0012` is inferred.

Evidence:

| Command | Result |
|---|---|
| `cat .vercel/repo.json` | project `prj_yVvxBExHYiLa67oqnABK2vW9FfCS`, name `archipelago`, dir `host_inference`, org `team_MYgmprJMXuVV1rVJEaZxbOPr` |
| `vercel whoami` | `narcist841-6395` (exit 0) |
| `vercel project ls --non-interactive --format json` | `403 "Not authorized"` |
| `vercel inspect prj_yVvxBEx…` | `Can't find the deployment "dpl_prj_yVvxBEx…" under the context "sigir1"` |
| `vercel inspect archipelago-preview.vercel.app` | same, context `sigir1` |
| `vercel inspect archipelago-blond.vercel.app` | same |
| `vercel inspect archipelago-archipelago-6383.vercel.app` | same |
| `vercel ls --non-interactive` in the linked dir | `Could not retrieve Project Settings` |

The CLI's context is `sigir1`, which is not a member of the owning team. To resolve: `vercel login` as a
team member (or set `VERCEL_TOKEN` for that team), then `vercel ls --non-interactive` →
`vercel inspect <url> --json` and read `meta.githubCommitSha`.

---

## 6. Still blocked — nothing here was touched

No corpus source ingested or deleted. No concept or relationship record changed. No semantic edge
promoted. No protected question or qrel edited. No rights or authorization flag changed. No acceptance
threshold changed. No serving or redistribution enabled. Day 7 and BIG TEST were not started. All twelve
response modes are **not** claimed: 5, 8 and 10 were never emitted in the Day-6 run.

---

## 7. Remaining blockers

| # | Blocker | Evidence | Needs |
|---:|---|---|---|
| 1 | Corpus/question mismatch — the 36 and 50 sets name 43 documents with zero passages | 0/36 and 0/38 answerable | **G-C** + a researcher decision: ingest or retarget |
| 2 | Rights policy vs licence conflation — 62 sources are CC-BY only; 65 lack attribution metadata | `SOURCE_RIGHTS_AND_RELEASE_MATRIX.md` | **G-E**-adjacent authorization |
| 3 | Zero accepted semantic edges — 78,828 pairs, 1,728 slots, graph-on/off parity 36/36 | FIX07 ledger | graph work (G-C) |
| 4 | No human gold anywhere — 0/36, 0/50, 0/731 items judged | worksheets all null | annotation capacity |
| 5 | Four domains have no staged text; 3 canonical domains have no corpus at all | provenance table §2.4 | #1 and #2 |
| 6 | 3 of 12 response modes never emitted | Day-6 run | #3 first |
| 7 | Release manifest not republished; the shipped one still does not cover 111 + 8 files | §3 | **G-B push authorization** |
| 8 | Deployed commit unknown | §5 | Vercel team access |
| 9 | 62 released documents have no bibliographic title | §2.5 | content decision |
| 10 | Branch is red at baseline: 306 lint, 121→118 format, 1137 mypy, 4 quality gates, 159 unit, 5 integration | §2.1 | separate cleanup, not authorized here |

---

## 8. Proposed next batch (needs approval)

**Batch 1 — release integrity, no corpus or graph change**
1. Publish the reconstructed `SHA256SUMS.json` on a **new** branch of each repo (`sigir2027-verified-v5-1`),
   leave `main` and the pinned SHA untouched, then decide whether to re-pin. *(G-B extension)*
2. Resolve the Library ledgers: adopt the digest-suffixed names, or record the rename mapping in the
   manifest. *(release naming decision)*
3. Fix the verifier's unreachable `doc_drift` branch — `check_sums` filters targets to the payload prefix,
   so the root `README.md` drift check can never execute. *(small code fix)*

**Batch 2 — identity hygiene, still no corpus change**
4. Approve or amend the 20 → 12 domain map (`archipelago/release/provenance.py::DOMAIN_MAP`). On
   approval, replace `archipelago/corpus/pipeline.py:89`'s silent `"AI & Machine Learning"` default with
   an explicit unmapped outcome. *(the last silent fallback in the codebase; today it affects reported
   baseline counts, not ingestion)*
5. Add bibliographic titles for the 62 untitled documents, then widen `hf_files.json` and
   `OPEN_CORPUS_TITLES` together.

**Batch 3 — needs G-C / G-E**
6. Decide ingest-vs-retarget for the 43 declared-only documents.
7. Attribution metadata for the 65 unattributed sources (CC-BY requires it regardless of policy).

---

## 9. Reproduction

```bash
# G-A.4 provenance (needs HF_TOKEN; read-only)
HF_TOKEN=… python3 scripts/ops/release_provenance.py --out-dir docs/releases/v5

# G-B checksum reconstruction (cold ~6 min, warm ~2 s)
HF_TOKEN=… python3 scripts/ops/hf_checksum_manifest.py --emit-dir docs/releases/v5/checksums

# G-B independent verification
cd <cache>/Prataykarali__Library_books@0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7 && sha256sum -c <repo>/docs/releases/v5/checksums/Prataykarali__Library_books/SHA256SUMS.txt
cd <cache>/Prataykarali__graphier@3aa89d8875c9ad673ee86c39b76fb15b57399efe && sha256sum -c <repo>/docs/releases/v5/checksums/Prataykarali__graphier/SHA256SUMS.txt

# G-B release verifier
HF_TOKEN=… python3 scripts/ops/hf_release_verify.py --full --json docs/releases/v5/checksums/RELEASE_VERIFIER_FULL.json

# G-D contamination manifest
python3 scripts/ops/day6_contamination_manifest.py

# CI (as run above)
ruff check archipelago/ okf/ chat_server/ graph_server.py tests/
ruff format --check archipelago/ okf/ chat_server/ tests/
mypy archipelago/ okf/ --ignore-missing-imports
python3 scripts/quality_gate.py
PYTHONPATH=host_inference python3 -m pytest tests/unit -q -k "not test_heavy_gpu"
PYTHONPATH=host_inference python3 -m pytest tests/integration -q
python3 scripts/validate_graph.py --json-report /tmp/graph_integrity.json
```

Cache location: `$ARCHIPELAGO_HF_CACHE` (default `$TMPDIR/archipelago_hf_payload`). A cached file is
re-downloaded whenever its size disagrees with the tree listing, so a warm cache cannot make a check
pass that the bytes would fail.
