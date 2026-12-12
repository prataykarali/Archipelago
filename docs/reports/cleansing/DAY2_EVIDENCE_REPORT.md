# Day 1c + Day 2 Evidence Report — corpus, domains, catalog truth

**Commits:** `8965ea4` (code) · `f3b59f1` (Day 1 gate + report) · branch `sigir/vercel-layout-v1`
**Verdict:** Day 1 code complete (gate green, client bound added). **Day 2 partially complete** — the
fabricated catalogs are gone and coverage is now *measured*, but full corpus integration is blocked by a
rights gate that is not mine to open. Nothing below is claimed as verified unless a command produced it.

---

## 1. Premise correction (this changes the requirement reading)

The "5-domain truncation" is **not** a bug in the usual sense.

| Fact | Evidence |
|---|---|
| The bounded corpus `corpus_v4_3_minimum_retest_candidate` really contains **7 documents / 364 passages / 5 domains** | `docs/reports/d14/D14_10_V4_3_FINAL_CORPUS_MANIFEST_NEW_V1.json:2-16` |
| The 5-domain limitation comes from a **version-prefix gate** (`corpus_v4_3_`) plus a hard-coded 5-entry `DOMAIN_KEYS` map | `hostapp/routes/candidate_corpus.py:8,25-32` |
| The V5 corpus is **23,352 passages**, but the FIX01H rights gate allows **0 of them in production** and blocks 9,848 in dev | `BIG_TEST_V2_VERIFIED_V5_REPORT.md:22-23` |
| In the current runtime configuration the gate is inactive (`corpus_version=None`), so the **legacy** catalog serves, and it shows **12 domains**, not 5 | audit output below |

**Consequence:** deleting the gate (as the original Day 2 draft said) would not reveal more domains — it
would silently serve legacy content. It is retained (OD-4). Activating V5 first would expose quarantined
text. Neither is acceptable, so the honest Day 2 deliverable is *removal of fabricated data + measurement*.

---

## 2. Measured coverage (the Day 2 gate)

`scripts/audit_corpus_coverage.py` — reads the real routes, then the real dataset:

```
dataset      : Prataykarali/Library_books
revision     : 0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7
served status: HTTP 200
corpus       : none (legacy path)
served docs  : 110
served domains (12): Operating Systems, Database Systems, Data Structures & Algorithms,
                     Computer Networks, Compilers & Languages, Automata & Computation,
                     Mathematics for Computing, Probability & Statistics, Information Security,
                     AI & Machine Learning, Software Engineering, Computer Architecture
candidate    : version=None verified=False records=None
dataset PDFs : 186

represented : 43/136
missing     : 93
served-but-not-in-dataset : 67
```

**Exit code 2 — gap, by design.** Two findings worth the owner's attention:

1. **67 served documents do not exist in the dataset.** That is a live §3 closed-world violation
   (Pearson catalogue-only rows, D14 registry entries, stubs). Day 3's registry work is what fixes it.
2. **93 dataset documents are not served**, because V5 is rights-blocked.

Artifact: `docs/reports/cleansing/corpus_coverage_audit.json`.

---

## 3. What changed

### Day 1c — unbounded pre-send auth (§6)
`08-send-message.js` awaited `archipelagoVerifyChatSession()` with no timeout while holding
`archipelagoChatAuthChecking = true` and an armed `AbortController` — a slow auth round-trip left the
composer in "Checking session…" with nothing to recover it. Now bounded by
`PRE_SEND_AUTH_TIMEOUT_MS = 8000` via `Promise.race`; a timeout surfaces as a visible, recoverable
sign-in prompt. Mirrored to `ui/chat`.

### Day 2 — fabricated data removed (§2, §3, §13)
| Removed / changed | Why |
|---|---|
| `CATALOG_55` (55 hardcoded documents) + its export, the `05-display-books.js` seed, the `expose.js` binding | Those 55 entries exist in no dataset. They are exactly the "books outside Library_books" §3 forbids. |
| `DEFAULT_KNOWLEDGE_AREAS` (6 hardcoded areas) + 3 use sites | Requirement: display only domains that exist in the data. The card now renders API-derived areas or none. |
| `DOMAIN_KEYS[domain]` hard index (`:73`) | Raised `KeyError` for any domain outside the 5 bounded ones. |
| `DOMAIN_KEYS.get(domain, "ai")` (`:51`) | Silently filed unknown domains under AI. Now a deterministic slug via `_domain_key()`. |
| `evidence_scope: "5 domains with bounded passages…"` | The count is data-derived; the claim is no longer hard-coded. |
| `f"{domain} — {count} passages"` | Corpus wording, no "passage". |

Both UI trees edited identically (parity test `test_d11_b_ux_frontend.py:19-36,59-66` enforces byte equality).

---

## 4. Verification run

| Check | Result |
|---|---|
| Unit tests — `test_d11_b_ux_frontend`, `test_d11_b_ux_backend`, `test_d14_ux_followups` | **34 passed** |
| UI parity, 5 changed files, both trees | **SAME** |
| `node --check` on changed modules | OK |
| `py_compile` on changed Python | OK |
| Credential scan on new artifacts | no secrets |
| Regression smoke — 3 live messages | 3/3 `[STREAM_START]` + `[STREAM_DONE]`, 4.9–11 KB |
| `/api/catalog/all` after changes | 110 docs, 12 domains, no `CATALOG_55` |
| `/api/chat/suggestions` | 12 knowledge areas, no "passages" wording |

`tests/unit/test_three_bugs_fix.py` was **not** run: it imports `archipelago.inference` → `torch`, which is
not installed in the lean venv. Not a regression — a missing optional dependency.

---

## 5. Remaining blockers (Day 2 cannot close these alone)

1. **V5 activation is rights-gated.** `production_allowlist = 0`; activating it would expose quarantined
   passages. Needs an owner/rights decision, not code.
2. **67 out-of-dataset documents are still served.** Fixing them is Day 3 (registry + Pearson Option C).
3. **Browser leg still not executed** — no Playwright run; client-side error handling and §14 video
   continuity remain unverified.
4. **Quality gate still red** on pre-existing lint/format debt and 3 unrelated size overruns.
   No debt was ratcheted this round.
5. **`keploy` / Cloudflare audit skill** — still not used; no claim is made about them.
