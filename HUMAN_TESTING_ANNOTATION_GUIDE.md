# HUMAN TESTING ANNOTATION GUIDE (Combined Track A & Track B Reference)

This guide consolidates [PHASE4_GRAPH_ANNOTATION_GUIDE.md](file:///home/pratay-karali/Desktop/archipelago/PHASE4_GRAPH_ANNOTATION_GUIDE.md) and [PHASE4_HUMAN_GOLD_ANNOTATION_GUIDE.md](file:///home/pratay-karali/Desktop/archipelago/PHASE4_HUMAN_GOLD_ANNOTATION_GUIDE.md) so reviewers have one complete reference.

## Track A — Candidate Graph Relationships (`HUMAN_TESTING_GRAPH_SET.csv`)

1. **Two-Step Gated Entailment Rule:**
   - First rate `step1_passage_only_entailment` (`YES`/`NO`): does `passage_text` *alone* (no CS textbook memory!) explicitly support `(head_concept) -> candidate_relation -> (tail_concept)` in `candidate_direction`?
   - Next rate `step2_domain_validity` (`YES`/`NO`/`UNCLEAR`): is it scientifically true in CS/Math?
   - Both must be `YES` for any future edge promotion.
2. **Eight Allowed `human_label` Values:** `ENTAILED_STATED_DIRECTION`, `ENTAILED_REVERSE_ONLY`, `RELATED_NOT_ENTAILED`, `CONTRADICTED`, `INSUFFICIENT_EVIDENCE`, `IRRELEVANT_EVIDENCE`, `AMBIGUOUS`, `CANNOT_ASSESS`.
3. **Symmetric Predicates:** `CONTRASTS_WITH` and `RELATED_TO` (`is_symmetric_relation=YES`) must be judged symmetrically across `A_to_B` and `B_to_A`; do **not** treat `RELATED_TO` as a fallback for weak co-occurrence.
4. **Provenance Flag Check:** Inspect `source_identity_status` and `rights_state` (many witness passages derive from `UNRESOLVED_EDITION_DRIFT` or `UNRESOLVED_UNMANIFESTED_SOURCE` sources—record concerns in `justification`).

## Track B — Query Gold & 12-Mode Evaluation (`HUMAN_TESTING_QUERY_SET.csv`)

1. **Snapshot-Locked Oracle:** Ground every judgment to the snapshot IDs listed (`corpus_sha256`, `graph_sha256`), not idealized future coverage.
2. **12 Response Modes (`1`–`12`):** Single-hop factual (`1`), Explanatory (`2`), Multi-hop (`3`), Comparative (`4`), Cross-document synthesis (`5`), Relationship-based (`6`), Prerequisite/sequential (`7`), Evidence-qualified concept exploration (`8`), Partial-evidence (`9`), Conflicting-evidence (`10`), Abstention / insufficient evidence (`11`), Ambiguity resolution (`12`).
3. **Critical Distinctions:**
   - **Mode 10 (`Conflicting`) vs Mode 4 (`Comparative`):** True conflict requires incompatible claims about the *same* proposition under matching assumptions; comparing different methods/datasets is Mode 4.
   - **Mode 9 (`Partial`):** List atomic sub-claims in `expected_answer_components` so each sub-claim is evaluated separately.
   - **Unknown != False (`Mode 11`):** Abstain whenever snapshot evidence is missing (`0` accepted V5 edges -> Graph-dependent `Mode 6`/`Mode 7` claims cannot cite verified V5 graph paths!).
