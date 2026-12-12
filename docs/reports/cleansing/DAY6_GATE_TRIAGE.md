# Day 6 gate — triage of the 29 mismatches

**Run:** 2026-12-12 18:23 · `POST /api/chat` · 36 golden queries · live providers
**Result:** **7/36 matched**, 29 mismatched, 0 missing from payload, 0 transport errors.
Raw rows: `day6_golden_queries.json`. Full table: `day6_golden_queries.md`.

The gate did its job: it found that the mode system, as wired, does **not** behave the way the
closed-book tests say it does. The offline suite is green (102 passes) and the live set is 19 %.
Both are true. The difference is the evidence profile.

## What the data shows

| Observed mode | Count | Expected modes served |
|---|---:|---|
| 1 (factual single) | 9 | 1, 2, 4, 7, 12 |
| 3 (multi-hop synthesis) | 16 | 2, 3, 4, 5, 6, 7, 9, 10 |
| 11 (abstention) | 8 | 1, 5, 8, 10, 12 |
| **5, 6, 9, 10, 12** | **0** | — |

Four *consecutive* priorities produce **zero** selections across 36 live questions: partial
support (9 → mode 9), relationship edges (6 → mode 6), prerequisite chains (7 → mode 7),
conflict (2 → mode 10), ambiguity (1 → mode 12). Modes 2, 4, 6, 7, 9, 10, 12 are **unreachable on
live traffic**.

## Diagnosis

`profile_from_payload()` derives the profile from what `answer()` already has: citation count,
verified-full-text flag, and `required_hops`. Those three are real and were measured. The top six
predicates need signals that the payload **does not carry at all**:

| Predicate | Signal needed | Present in live payload? |
|---|---|---|
| ambiguity ≥2 readings | ambiguity detection | **no** — always absent → mode 12 never fires |
| conflict among verified sources | `source_conflicts` output bound to payload | **no** — → mode 10 never fires |
| partial support | per-sub-claim support verdicts | **no** — → mode 9 never fires |
| prerequisite intent + chain | prerequisite intent + chain evidence | **no** — → mode 7 never fires |
| relationship intent + verified edge | `edge_verified` (Day 5 landed it) + intent | **no** — → mode 6 never fires |
| comparative intent + ≥2 entities | entity extraction from the question | **no** — → mode 4 never fires |

Because the adapter reports "no ambiguity, no conflict, no partial, no relation, no comparative"
for every question, evaluation falls through to the numeric predicates (hops, then claim count),
which is exactly the flat 1 / 3 / 11 distribution observed.

Two consequences, both mine to own:

1. **The golden set was written against the spec's idealized profile, not the deployed one.** The
   `evidence` blocks in `golden_queries.yaml` describe signals the engine cannot emit. That makes
   the offline replay tautological in the way I claimed it was not: it passes because I hand it
   profiles no live turn produces. Writing the expectation in the file (which I defended as the
   "inspectable" choice) does not help when the expectation is unreachable.
2. **Point 33 is not evidenced.** "Policy selects correct mode" is evidenced only if a live turn
   lands the mode the policy says it should. 7/36 is a `FAIL` under the acceptance rule, not a
   partial pass. Points 22/23/29–32 inherit that: the *fields* ship, the *behaviour* does not.

## Why not simply edit the golden set

Deriving expectations from observed behaviour would turn 36/36 into theatre. The correct fix is to
make the signals real, or to declare the modes unimplemented.

## Options for the owner

| Option | Work | Consequence |
|---|---|---|
| **A — Emit the missing signals** | Stage 2 must produce ambiguity, conflict, partial-support, relation, and comparative verdicts and put them in the payload; adapter consumes them | Only path that makes points 22/23/29–33 genuinely true. Largest effort; touches retrieval, not just the policy |
| **B — Narrow the claim** | Keep the table, document modes 2/4/6/7/9/10/12 as **implemented but unreachable**, golden set reduced to the reachable predicates, point 33 restated | Honest, small effort, but the 12-mode requirement (§10) is then not met |
| **C — Leave as found** | Gate stays red with this document attached | Nothing false ships, but Day 6 is not closed |

**Recommendation: A**, sequenced behind the conflict and ambiguity detectors that already exist in
skeleton form (`source_conflicts.py`, `intent.py`) — the policy is sound, its inputs are missing.

## What is genuinely proven

- `response_mode`, `response_mode_title`, `response_template_id`, `policy_priority`,
  `policy_rationale`, `scrub` **do reach the browser payload** — inherited by `stream_chat` via
  `payload = result["payload"]`, 36/36 payloads carried a mode, none missing.
- The priority table is deterministic and first-match-wins (30 offline tests).
- T1–T10 closure holds structurally (19 tests).
- §1 corruption is measured at **0 in generated prose**.

Not proven: that a live question reaches the mode the table intends. That is point 33, and it is
open.
