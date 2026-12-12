# Day 3 Evidence Report — closed-world library (§3, §4, §5)

**Commit:** `aa2ae44` · branch `sigir/vercel-layout-v1`
**Verdict:** §3 **achieved and measured** (67 → 0 out-of-dataset documents). §4 **near-identical**
(two surfaces differ by 8 dataset-backed documents). §5 **preserved** (all 40 Pearson entries eligible
and navigable). Coverage remains rights-blocked at 43/136.

---

## 1. The headline number

| | Before Day 3 | After Day 3 |
|---|---:|---:|
| Documents served by `/api/catalog/all` | **110** | **83** |
| Documents **not** in `Library_books` | **67** | **0** |
| Links that resolve | not measured | **83 / 83** |
| Domains displayed | 12 | 12 |

`scripts/audit_corpus_coverage.py` now prints, verbatim:

```
  represented  : 43/136
  missing      : 93
  served-but-not-in-dataset: 0

CLOSED WORLD OK — every served document is dataset-backed (40 via ISBN catalogue records).
COVERAGE INCOMPLETE (exit 2) — 93 dataset document(s) are not served.
```

The two verdicts are deliberately separated: "did we invent anything" is now **0**; "is the whole
dataset served" is still **93 short** because V5 is rights-blocked.

---

## 2. Pearson and OD-2 Option C — the decision that made this possible

Option C says: *a Pearson catalogue entry is eligible only when a corresponding ISBN-matched record
exists in `Library_books`.*

That sounded impossible, because the dataset's PDF inventory carries no ISBN metadata. But the dataset
was checked directly (`GET /api/datasets/Prataykarali/Library_books/tree/0bd19a9b?recursive=true`):

```
total files: 524      non-PDF files: 338
catalogs/pearson_bookshelf.json     ← present in the dataset
pearson_public.json                 ← present in the dataset
sigir2027_verified_v5: 117 files
```

So the dataset **does** contain an ISBN-bearing catalogue record. Option C is therefore implementable
literally — and it simultaneously satisfies §5 (Pearson navigation must keep working).

| Rule as implemented | Result |
|---|---|
| `normalize_isbn()` (strip prefix/hyphens, accept only 10/13, `x`→`X`) | 40 ISBNs indexed |
| Entry eligible only if ISBN present in dataset shelf record | 40 / 40 |
| Edition identity must match (id **or** slug) | 40 / 40 |
| Excluded as `pearson_unverified` | **0** |

A Pearson entry with a missing/duplicate/mismatched ISBN is now rejected with a reason code, so the
guarantee is enforced rather than assumed.

---

## 3. Where the 67 came from (now proven, not guessed)

| Source | Docs | Fate |
|---|---:|---|
| Pearson catalogue shelf | 40 | **kept** — ISBN-verified against the dataset |
| HF open-access paths | 43 | **kept** — basenames exist in the dataset tree |
| D14 registry, origin `d14_oa_acquisition` | 27 | **excluded** — no dataset record |
| D14 registry, origin `baseline_v2_hf_cache` | 41 | already deduped against HF basenames |

`110 = 40 + 43 + 27`; `67 = 40 + 27`. After the rule: `83 = 40 + 43`, excluded `27`.

---

## 4. Two surfaces, one rule (§4)

| Surface | Route | Count |
|---|---|---:|
| Stack of Books | `/api/catalog/all` | 83 |
| Library page shelf | `/api/library/data` | 91 |

**Residual delta: 8 documents**, present on the Library page but not in Stack of Books. Direction check:
`catalog − shelf = 0`, `shelf − catalog = 8`. All 8 are dataset-backed, so this is **not** a §3
violation — it is the catalog's basename dedupe being slightly more aggressive than the shelf builder.
Tracked as §4 residual, not claimed as complete.

---

## 5. Verification

| Check | Result |
|---|---|
| `verify_library_links.py` | **83/83 resolve** |
| `audit_corpus_coverage.py` | closed world OK; coverage 43/136 (exit 2, rights-blocked) |
| `test_d10_s3_source_redirect.py` | 3 passed (`total >= 80` still true at 83, 12 domains) |
| `test_d11_b_ux_backend.py` | 21 passed |
| `test_hosted_library_koha_bridge.py` | 2 passed |
| `test_reader_gateway.py` | 7 passed, 3 **pre-existing** failures |
| `py_compile` on changed Python | OK |

### Pre-existing failures, proven not mine

I stashed the entire Day 3 change set (`git stash push -u`) and re-ran the failing selection on the
clean tree. **The same 6 tests failed identically**, so none of them are regressions:

1. `test_d14_reader_provenance::test_reader_and_catalog_routes_enforce_d14_contract`
2. `test_cross_system_integrity::test_pearson_book_resolution_and_page_linking` — expects `#book/<id>/page/35`, URL has no page fragment
3. `test_cross_system_integrity::test_discovery_orchestrator_multi_provider_flow` — network-dependent (`request_failed`)
4. `test_reader_gateway::test_reader_ui_serves_html` — expects `pdfjsLib`
5. `test_reader_gateway::test_reader_gateway_pearson_book_opens_new_tab` — expects `page/10`
6. `test_reader_gateway::test_reading_routes_are_open_to_anonymous_visitors` — expects `pdfjsLib`

These are real, pre-existing defects worth their own ticket — especially #2 and #5, which mean the
**Pearson page deep-link is currently broken** regardless of this work.

---

## 6. Changed files

| File | Change |
|---|---|
| `host_inference/library_registry.py` | **new** — dataset inventory, ISBN normalisation, Pearson eligibility |
| `host_inference/hostapp/routes/library.py` | closed-world filter on both `catalog_all` and `library_data`; additive `excluded` counts |
| `scripts/verify_library_links.py` | **new** — resolves every `open_url` |
| `scripts/audit_corpus_coverage.py` | separates closed-world from coverage; ISBN-backed Pearson counted as dataset-backed |
| `docs/reports/cleansing/{corpus_coverage_audit,library_link_verification}.json` | evidence |
| `host_inference/cache/dataset_inventory.json` | runtime cache (git-ignored) |

---

## 7. Remaining after Day 3

1. **Coverage 43/136** — needs the FIX01H rights decision (production allowlist = 0). Owner-gated.
2. **§4 residual 8-document delta** between catalog and library shelf.
3. **Pearson deep-link page fragment is broken** (pre-existing failures #2 and #5). Not caused here,
   but it means "clicking a resource opens its exact page" is still not true for Pearson paging.
4. **Open-access profile is not filtered** — the filter is applied only when `open_only` is false, so
   the open-access view still lists D14 documents. Deliberate, documented (OPEN-3).
5. Browser leg still not executed; §14 video untouched; §8 panels untouched.
