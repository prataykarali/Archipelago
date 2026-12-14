# ARCHIPELAGO SIGIR 2027 — HUMAN-TESTING HANDOVER PACKAGE

**Target Snapshot:** V5 Release `460654496f423d88` (`Library_books@0bd19a9b`, `graphier@3aa89d88`) | Branch `sigir/vercel-layout-v1`  
**Overall Package Status:** **CONDITIONALLY READY** for **human annotation (Track A + Track B)**; **NOT READY** for scientific effectiveness claims, edge promotion, or V5 public answer serving until Track A/B complete, Owner Decisions A–D are resolved, and authenticated live preview endpoints are tested.

## Package Index (10 Required Files)

1. [HUMAN_TESTING_HANDOVER.md](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_HANDOVER.md) (this document)
2. [HUMAN_TESTING_PROTOCOL.md](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_PROTOCOL.md)
3. [HUMAN_TESTING_ANNOTATION_GUIDE.md](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_ANNOTATION_GUIDE.md)
4. [HUMAN_TESTING_QUERY_SET.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_QUERY_SET.csv) (`92` blinded non-protected queries; **0 Protected 50Q items**)
5. [HUMAN_TESTING_GRAPH_SET.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_GRAPH_SET.csv) (`864` blinded `STANDARD_PILOT_PENDING_QUALIFICATION` slots across `72` pairs)
6. [HUMAN_TESTING_SOURCE_EVIDENCE.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_SOURCE_EVIDENCE.csv) (`231` resolved FIX05/07 witness passages with identity & rights metadata)
7. [HUMAN_TESTING_ADJUDICATION_TEMPLATE.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_ADJUDICATION_TEMPLATE.csv) (blank third-reviewer `ADJ-2026` resolution sheet)
8. [HUMAN_TESTING_BLINDING_MANIFEST.json](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_BLINDING_MANIFEST.json) (`seed=20270401/20270402`, connected-component disjoint split key)
9. [HUMAN_TESTING_READINESS_RECEIPT.json](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_READINESS_RECEIPT.json) (all 15 acceptance criteria + baseline hashes + test receipts)
10. [HUMAN_TESTING_LIMITATIONS.md](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_LIMITATIONS.md) (mandatory disclosures)

## A. What Reviewers Are Testing

- **Track A (`864` graph candidate slots):** Graph relation entailment (`REQUIRES`, `ENABLES`, `USES`, `PART_OF`, `CONTRASTS_WITH`, `RELATED_TO`), directionality, passage-only entailment vs CS domain validity, and witness provenance quality.
- **Track B (`92` non-protected diagnostic queries):** Query interpretation, 12-mode response selection, answer correctness, atomic citation entailment, passage provenance, evidence sufficiency, abstention correctness, ambiguity handling, conflict vs comparative handling, partial-evidence handling, and user-facing explanation quality.
- *Track separation:* Track A validates candidate graph edges only; it NEVER establishes that end-to-end chat Q&A answers correctly.

## B. What Reviewers Must NEVER Assume

- A retrieved passage is **not** automatically supporting evidence.
- A `CandidateConcept` (`22,987`) is **not** a canonicalized or verified concept (`0` verified).
- A `CandidatePair` (`78,828`) or structural `CANDIDATE_SLOT` (`945,936`) is **not** a validated relationship (`0` accepted edges).
- A URL or citation link is **not** proof of textual entailment.
- High NLI/CPL model scores are **not** ground truth (strictly blinded from reviewer files).
- HTTP `200` / streaming output / working UI is **not** scientific validation.

## C. Pseudonymous Reviewer Workflow (No PII)

Use strictly pseudonymous IDs **`REV-A-2026`**, **`REV-B-2026`**, and independent blind adjudicator **`ADJ-2026`**. Never record real names, emails, or personal contact details inside CSVs, JSON receipts, logs, or commits. See [HUMAN_TESTING_PROTOCOL.md](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_PROTOCOL.md).

## D. Reproducibility Commands

```bash
# 1. Re-verify Phase 3 & Phase 4 data integrity + frozen SHA-256 hashes (non-mutating):
/usr/bin/python3 scripts/reproduce_phase3_verification.py --check-only
/usr/bin/python3 scripts/phase4_build_data_packages.py --check-only
/usr/bin/python3 scripts/phase4_eval_metrics.py validate-handover

# 2. Validate Protected 50Q remains locked & check leakage status:
/usr/bin/python3 tests/evaluation/qualify_50q.py

# 3. After Reviewers A & B complete copies of HUMAN_TESTING_GRAPH_SET.csv / HUMAN_TESTING_QUERY_SET.csv:
/usr/bin/python3 scripts/phase4_eval_metrics.py score-track-a --rev-a <rev_a_graph.csv> --rev-b <rev_b_graph.csv>
/usr/bin/python3 scripts/phase4_eval_metrics.py score-track-b --gold <adj_query_gold.csv> --pred <system_runs.csv>
```

## E. Mandatory Limitations Disclosure

Read [HUMAN_TESTING_LIMITATIONS.md](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_LIMITATIONS.md) in full before starting annotation (`53.8%` of dev-staged passages lack pinned PDF SHA matches, `0` accepted semantic edges, `0` serving-eligible V5 passages, `cmp`/`aut`/`sec` empty in V5, attribution/rights gaps, live authenticated endpoints untested).
