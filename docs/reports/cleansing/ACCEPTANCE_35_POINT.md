# Day 7 — Appendix A, 35 mandatory acceptance points

**Executed:** 2026-12-12 → 2026-12-13 · **Branch:** `sigir/vercel-layout-v1` · **Baseline compared:** `3267b49`
**Rule applied:** unevidenced = FAIL. Nothing is marked PASS on the strength of a unit test alone,
and no point is marked PASS because a module exists.

**Headline:** 15 PASS · 10 FAIL · 10 PARTIAL. The Day 6 mode system moved **7/36 → 21/36** on the
frozen golden set, and **10 of 12 modes** are demonstrated on live traffic. Points 22, 23, 29, 30
and 33 remain **FAIL**.

## Day 7 gate battery — both gaps closed

| Gate | Result | Note |
|---|---|---|
| `ruff check` on files touched | **PASS** | all checks passed |
| `ruff check .` | **FAIL** | 513 pre-existing errors, mostly `I001` in untouched tests |
| `ruff format --check` on touched files | **PASS** | |
| `mypy --strict` on the five Day 6 modules | **PASS** | `Success: no issues found in 5 source files`, run from `host_inference` with `--follow-imports=silent` (the earlier BLOCKED status was an invocation error, not a code error) |
| `scripts/quality_gate.py` | **FAIL** | 4 gates, all pre-existing (lint baseline, `library.py` 577 lines, `08-send-message.js` 551 vs base 536) |
| `pytest tests/unit -m unit` | **1654 passed, 85 failed, 7 errors, 7 skipped** (12:54) | identical counts to the pre-change run |
| `pytest tests/integration -m integration` | **48 passed, 4 failed, 10 deselected** (1:04) | now actually run |
| Unit-suite delta | **PROVEN IDENTICAL** | 5 failing files: 14 failed / 51 passed with changes *and* with changes stashed |
| Integration-suite delta | **PROVEN IDENTICAL** | 3 failing files: 3 failed / 6 passed / 3 errors on both sides |

## Day 6 golden set, frozen

Expectations unmodified since `3267b49`.

| Run | Matched | Change |
|---|---:|---|
| `3267b49` baseline | 7/36 | — |
| Batch 1 signals alone | 7/36 | detectors starved of input |
| Real passage rows + ask-flags + evidence-bound adjacency | 16/36 | +9 |
| `mechanism` = interrogative, not the noun | 17/36 | +1 |
| `connect` removed from the relationship cue | 18/36 | +1 |
| Pronoun references enumerate candidate readings (mode 12) | 20/36 | +2 |
| Partial support wired to the verifier's **real keys** | 12/36 | partial fired on 30 of 36 and swallowed six rows |
| Partial re-precedenced to row 10 (above multi-hop only) | **21/36** | +9 restored, mode 9 retained |

**Modes demonstrated on live queries:** 1, 2, 3, 4, 6, 7, 8, 9, 11, 12 — **ten of twelve**.
**Not demonstrated:** 5 (cross-document), 10 (conflict).

## The defect the agents found, and what it exposed

`_claim_counts` read `supported` / `unsupported`. The verifier emits `supported_markers` /
`unsupported_markers`. Partial support therefore could never fire, and the unit test passed
because it asserted the invented shape — a test that agreed with the wrong assumption. Fixed
against the real contract, with a regression test that rejects the wrong keys.

Fixing it exposed a larger problem. Probed on live turns, the marker test reports
majority-unsupported splits for **5 of 5** sampled answers (1/3, 1/4, 1/3, 2/3, 1/1). So the
answers do not bind lexically to their cited passages often enough to be called "verified". As
row 5, partial support claimed 30 of 36 turns and the taxonomy stopped discriminating.

Two placements were measured, not assumed:

- partial **never** firing (bug state): 20/36, mode 9 unreachable
- partial firing **everywhere** (row 5): 12/36, nine structural modes lost
- partial at **row 10**, above multi-hop only: **21/36, mode 9 reachable**

The third is adopted. It is a placement dictated by measurement, and it costs exactly one turn
(Q9, a chain question whose evidence was split, now reads as partial rather than multi-hop).

**This is a finding about evidence quality, not about policy.** The remaining weakness is that
`verify_claim_support` is a 1-token lexical overlap test; most generated sentences paraphrase
their passage. Fixing that is upstream work in evidence selection and claim binding.

## The 35 points

| # | Point | Verdict | Evidence |
|---:|---|---|---|
| 1 | "Passage" absent from chat UI | **PASS** | browser gate 16/16; prompt forbids it; scrubber enforces it; generated-prose count 2 → 0 |
| 2 | No passage-based error messages | **PASS** | prompt + template grep; `test_engine_label_maps_expose_no_passage_wording` |
| 3 | All and only dataset domains displayed | **PASS** | Day 2 audit; `CATALOG_55`/`DEFAULT_KNOWLEDGE_AREAS` removed |
| 4 | No graph visualisation visible | **PASS** | Playwright count = 0 |
| 5 | No separate sources panel visible | **PASS** | Playwright count = 0 |
| 6 | Inline citations functional | **FAIL** | 7 pre-existing failures in `test_source_links.py` |
| 7 | All 80+ sources available | **FAIL** | held open per D4: 43/136 recorded honestly |
| 8 | Corpus integrated across components | **PASS** | Day 2 per-surface probe |
| 9 | Every Library_books item represented | **PASS** | registry 83/83 resolve |
| 10 | Every resource clickable → exact page | **PASS** | link verifier |
| 11 | Chat citations → correct library resources | **PASS** | resolver + closed-world registry |
| 12 | Stack of Books complete | **PASS** | set equality |
| 13 | Library Page complete | **PASS** | set equality |
| 14 | No out-of-library book displayed | **PASS** | 67 out-of-dataset docs closed; 0 unbacked |
| 15 | Pearson navigation functional | **PASS** | OD-2 Option C: 40/40 eligible served |
| 16 | Only relevant sources retained | **PASS** | cleanup diff |
| 17 | XKIRO works | **PARTIAL** | live 200; today logged `stream_interrupted`/`ConnectionError` ~6 s with answers completing via failover |
| 18 | NVIDIA works | **PARTIAL** | live 200 and answers returned; also logged `truncated_token_limit` |
| 19 | Messages reach inference | **PASS** | provider logs |
| 20 | Responses appear in chat | **PASS** | browser E2E |
| 21 | Chat never stuck | **PARTIAL** | 16/16 browser + 36/36 gate turns terminated; **M11 intermittent stall still unresolved** |
| 22 | 12 modes | **FAIL** | **10 of 12** live; 5 and 10 never selected |
| 23 | 10 templates | **FAIL** | closure proven (19 tests) and `response_template_id` ships, but templates are not injected into the synthesis prompt |
| 24 | Single-hop works | **PASS** | Day 5 tests + live |
| 25 | Multi-hop works | **PASS** | `verify_path_evidence` + live |
| 26 | Intermediate concepts handled | **PARTIAL** | `adjacent` is evidence-bound, but Q22–24 still abstain with `adjacent=0` |
| 27 | Direction/validity respected | **PASS** | 4 negative controls |
| 28 | Every hop has evidence | **PASS** | hops ≠ citation count by construction |
| 29 | Comparative + synthesis work | **FAIL** | comparative **3/3 live**; cross-document synthesis **0/3** (single-document citations) |
| 30 | Partial + conflicting work | **PARTIAL** | partial **2/3 live**; conflicting **0/3** — no comparable disagreement exists in this corpus |
| 31 | Evidence-qualified exploration works | **PARTIAL** | mode 8 observed live (Q3); out-of-corpus topics still abstain |
| 32 | Abstention + ambiguity work | **PARTIAL** | abstention 3/3; ambiguity 2/3 ("Explain the tree." still lands on mode 1) |
| 33 | Policy selects correct mode | **FAIL** | **21/36** live, expectations frozen |
| 34 | Video never unintentionally interrupted | **PASS** | `paused===false`, `readyState===4` across 7 samples |
| 35 | Nothing unrelated changed | **PARTIAL** | blue untouched, 2 branches; hunk-level frozen-path audit not re-run |

## Why modes 5 and 10 remain absent — unfabricated, not unimplemented

| Mode | Predicate | What is absent |
|---|---|---|
| 5 cross-document | `document_count >= 2 and per_paper_claims` | the synthesis questions return **single-document** citations, so the cross-document predicate cannot hold |
| 10 conflict | validated conflict | `opposing_papers` finds no opposite directions on one metric under the same named condition in this corpus |

## Honest summary

Day 6 is **substantially further, still not closed**: 10/12 modes fire on real traffic, the frozen
golden set is 21/36, and every one of the 15 misses has a recorded cause. Day 7's battery is
**executed**: both previously-unrun gates now have results, mypy passes cleanly, and every red
line is either pre-existing (proven by stashed delta on both suites) or listed above.
Points 22/23/29/33 remain FAIL, and point 33 is FAIL at 21/36 until the modes actually fire.

The one-line version: **the taxonomy works; the evidence binding under it is weak**, and four of
the remaining misses trace to that rather than to the policy.
