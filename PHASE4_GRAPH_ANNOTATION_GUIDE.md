# PHASE 4 GRAPH ANNOTATION GUIDE (`REV-A-2026`, `REV-B-2026`, `ADJ-2026`)

Use strictly with [HUMAN_TESTING_GRAPH_SET.csv](file:///home/pratay-karali/Desktop/archipelago/HUMAN_TESTING_GRAPH_SET.csv) (`864` blinded items across `12` batches of `72` items).

## 1. Mandatory Two-Step Gated Rubric (Anti-World-Knowledge Rule)

Do **not** mark an edge entailed simply because it is true in Computer Science!
- **Step 1 (`step1_passage_only_entailment`: `YES` | `NO`):** Using **only** `passage_text` (no external memory), does this excerpt explicitly state or directly entail `(head_concept) -> candidate_relation -> (tail_concept)` in `candidate_direction`?
- **Step 2 (`step2_domain_validity`: `YES` | `NO` | `UNCLEAR`):** Independently, is the relationship factually valid in Computer Science/Math? (An edge can ONLY be promoted if **both** Step 1 and Step 2 are `YES`!)

## 2. Eight Mandatory Human Labels (`human_label`)

| Label | Definition & Distinction Rules |
|---|---|
| `ENTAILED_STATED_DIRECTION` | `passage_text` explicitly supports `head -> rel -> tail` in the given direction. |
| `ENTAILED_REVERSE_ONLY` | `passage_text` entails the reverse (`tail -> rel -> head`), NOT stated direction. |
| `RELATED_NOT_ENTAILED` | Concepts co-occur or are topically associated without supporting the specific typed relation (do NOT use `RELATED_TO` as a catch-all!). |
| `CONTRADICTED` | `passage_text` explicitly contradicts or negates the stated relationship. |
| `INSUFFICIENT_EVIDENCE` | Relevant domain concepts appear, but evidence is too partial/vague to establish entailment. |
| `IRRELEVANT_EVIDENCE` | Witness passage does not discuss the relationship between these concepts. |
| `AMBIGUOUS` | Polysemy or missing disambiguation prevents a single clear interpretation. |
| `CANNOT_ASSESS` | Corrupted text, missing math context, or incomprehensible fragment (`justification` required). |

**Relation-Type Boundaries:** `REQUIRES` (strict prerequisite dependency: understanding/executing A depends on B), `ENABLES` (converse dependency), `USES` (functional application/tool usage), `PART_OF` (structural containment/meronymy), `CONTRASTS_WITH` & `RELATED_TO` (**symmetric** — marked `is_symmetric_relation=YES`; verify lexical symmetry consistently).

**Required Fields Per Row:** `step1_passage_only_entailment`, `step2_domain_validity`, `human_label`, `supporting_span` (verbatim substring from `passage_text`), `direction_judgement` (`A_TO_B` | `B_TO_A` | `SYMMETRIC` | `NONE`), `justification` (1–2 concise sentences), `confidence` (`1`–`5`), `reviewer_id` (`REV-A-2026` or `REV-B-2026`), `annotation_timestamp_utc` (ISO-8601 UTC).
