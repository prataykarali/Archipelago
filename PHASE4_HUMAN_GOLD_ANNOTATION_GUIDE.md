# PHASE 4 TRACK B HUMAN-GOLD ANNOTATION GUIDE

**Assignees:** `REV-A-2026`, `REV-B-2026`, and blind adjudicator `ADJ-2026` on [HUMAN_TESTING_QUERY_SET.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_QUERY_SET.csv) (`92` queries). Never expose system predictions or model traces during annotation.

## 1. Twelve Response Modes (`expected_response_mode_1_to_12`)

1. **Single-hop factual answer** — direct factual definition/lookup supported by one cohesive passage.
2. **Explanatory answer** — conceptual mechanism/process grounded in retrieved evidence.
3. **Multi-hop reasoning** — synthesis combining $\ge 2$ sequential facts/passages cleanly.
4. **Comparative answer** — explicit comparison of two methods/structures across retrieved evidence.
5. **Cross-document synthesis** — synthesis across $\ge 2$ distinct primary source documents.
6. **Relationship-based explanation** — explains a typed relation using **only** verified graph/evidence links (`0` verified V5 edges today -> annotate against snapshot truth!).
7. **Prerequisite/sequential explanation** — learning sequence supported by prerequisite evidence.
8. **Evidence-qualified concept exploration** — query itself lacks full answer coverage, but evidence-qualified adjacent concepts can be suggested transparently.
9. **Partial-evidence answer** — retrieved sources cover **some** atomic sub-claims while explicitly missing others (decompose each sub-claim separately!).
10. **Conflicting-evidence answer** — genuinely **incompatible claims** about the same proposition across sources (distinct populations/assumptions/scopes belong to Mode 4 Comparative, NOT Mode 10 Conflicting!).
11. **Abstention / insufficient evidence** — corpus contains neither sufficient evidence nor verified concept navigation; abstention required (`UNKNOWN != FALSE`).
12. **Ambiguity resolution** — underspecified or polysemous query requiring clarification options.

## 2. All 11 Required Columns (`REV-A-2026` / `REV-B-2026`)

`query_intent` (`DEFINITION`|`TECHNICAL`|`PREREQUISITE`|`COMPARATIVE`|`SYNTHESIS`|`OOC`|`AMBIGUOUS`), `expected_response_mode_1_to_12` (`1`–`12`), `expected_answer_components` (semicolon-separated atomic sub-claims), `required_evidence`, `gold_passage_ids` (`UNKNOWN` if V5-absent), `source_and_page_provenance`, `expected_answerability` (`FULLY_ANSWERABLE`|`PARTIAL`|`CONFLICTING`|`UNANSWERABLE`|`AMBIGUOUS`), `expected_abstention_state` (`ABSTAIN`|`PARTIAL_ANSWER`|`FULL_ANSWER`|`CLARIFY`), `expected_relation_direction`, `ambiguity_or_conflict_conditions`, `known_limitations`, `reviewer_id`, `annotation_timestamp_utc`.
