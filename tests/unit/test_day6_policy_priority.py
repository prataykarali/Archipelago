"""Day 6 §10/§12 — the mode policy selects the correct row.

Point 33 of Appendix A is "policy selects correct mode". That is only checkable row by row,
so this file asserts each of the 12 priorities positively **and** five cases where a
lower-priority predicate must not win. The negatives are the ones that fail if somebody
reorders the table or loosens a predicate.
"""

from __future__ import annotations

from engine.intent_modes import (
    MODE_TITLES,
    NUMBERED_TEMPLATE_MODES,
    EvidenceProfile,
    ResponseMode,
    has_numbered_template,
    mode_title,
)
from engine.response_policy import FALLBACK, RULES, Rule, decide
import pytest

# --- the table itself -------------------------------------------------------------------


def test_table_has_exactly_twelve_rows_with_contiguous_priorities() -> None:
    """§10 defines 12 modes; a missing or duplicated row would silently disable a mode."""
    assert len(RULES) == 12
    assert [rule.priority for rule in RULES] == list(range(1, 13))


def test_every_mode_is_reachable_by_exactly_one_row() -> None:
    modes = [rule.mode for rule in RULES]
    assert len(set(modes)) == 12, f"duplicate mode in table: {modes}"
    assert set(modes) == set(ResponseMode), "the table must cover all 12 modes"


def test_rules_run_in_ascending_priority() -> None:
    priorities = [rule.priority for rule in RULES]
    assert priorities == sorted(priorities)


def test_every_rule_states_a_rationale() -> None:
    """A blank rationale makes the trace unexplainable, which defeats carrying it at all."""
    for rule in RULES:
        assert rule.rationale.strip(), f"rule {rule.priority} has no rationale"


# --- positives: one per priority --------------------------------------------------------

POSITIVE_CASES: list[tuple[int, ResponseMode, EvidenceProfile]] = [
    (1, ResponseMode.CLARIFICATION, EvidenceProfile(ambiguity_readings=2, verified_citations=0)),
    (2, ResponseMode.CONFLICT, EvidenceProfile(has_conflict=True, verified_citations=2)),
    (
        3,
        ResponseMode.ABSTENTION,
        EvidenceProfile(verified_citations=0, adjacent_verified=0),
    ),
    (
        4,
        ResponseMode.QUALIFIED_EXPLORATION,
        EvidenceProfile(verified_citations=0, adjacent_verified=2),
    ),
    (
        5,
        ResponseMode.PARTIAL_SUPPORT,
        EvidenceProfile(verified_citations=2, supported_subclaims=1, unsupported_subclaims=1),
    ),
    (
        6,
        ResponseMode.RELATIONSHIP,
        EvidenceProfile(verified_citations=2, verified_hops=1, asks_relationship=True),
    ),
    (
        7,
        ResponseMode.PREREQUISITE,
        EvidenceProfile(verified_citations=2, verified_hops=2, asks_prerequisite=True),
    ),
    (
        8,
        ResponseMode.CROSS_DOCUMENT,
        EvidenceProfile(verified_citations=3, document_count=2, per_paper_claims=True),
    ),
    (
        9,
        ResponseMode.COMPARATIVE,
        EvidenceProfile(verified_citations=3, entity_count=2, asks_comparison=True),
    ),
    # Rows 10 and 11 are mechanism-first: §11 gives T2 to "how does this work", which is a
    # more specific reading than a hop count, and multi-hop questions announce themselves
    # ("trace", "leads to"), which the ask-flag excludes.
    (10, ResponseMode.MECHANISM, EvidenceProfile(verified_citations=1, asks_mechanism=True)),
    (11, ResponseMode.MULTI_HOP, EvidenceProfile(verified_citations=3, verified_hops=2)),
    (12, ResponseMode.FACTUAL_SINGLE, EvidenceProfile(verified_citations=1)),
]


@pytest.mark.parametrize(("priority", "expected", "profile"), POSITIVE_CASES)
def test_priority_row_selects_its_mode(
    priority: int, expected: ResponseMode, profile: EvidenceProfile
) -> None:
    decision = decide(profile)
    # The number in the test case documents the row at the time it was written; the table is
    # the source of truth, so assert against the rule that owns this mode. Hard-coding the
    # literal made every reordering a two-file edit and told us nothing about correctness.
    owning_rule = rule_for_mode(expected)
    assert owning_rule is not None, f"no rule owns {expected}"
    assert decision.mode is expected, f"row {priority} produced {decision.mode}"
    assert decision.rule_priority == owning_rule.priority
    assert decision.rationale == owning_rule.rationale


def rule_for_mode(mode: ResponseMode) -> Rule | None:
    """The row that owns a mode — looked up, never hard-coded."""
    for rule in RULES:
        if rule.mode is mode:
            return rule
    return None


# --- negatives: a lower-priority predicate must not win --------------------------------


def test_conflict_without_verified_evidence_abstains_rather_than_conflicts() -> None:
    """Pri 2 requires citations; an unverified "conflict" is not a conflict, it is no evidence."""
    decision = decide(EvidenceProfile(has_conflict=True, verified_citations=0))
    assert decision.mode is ResponseMode.ABSTENTION
    assert decision.rule_priority == 3


def test_ambiguity_with_verified_evidence_does_not_ask_for_clarification() -> None:
    """Something is verified, so the question is answerable — clarification would be evasive."""
    decision = decide(EvidenceProfile(ambiguity_readings=3, verified_citations=1))
    assert decision.mode is not ResponseMode.CLARIFICATION
    assert decision.mode is ResponseMode.FACTUAL_SINGLE


def test_relationship_intent_without_a_verified_edge_is_not_a_relationship_answer() -> None:
    decision = decide(
        EvidenceProfile(verified_citations=1, verified_hops=0, asks_relationship=True)
    )
    assert decision.mode is ResponseMode.FACTUAL_SINGLE


def test_prerequisite_with_a_single_hop_is_not_a_chain() -> None:
    """One edge is not a prerequisite chain; pri 7 needs verified_hops >= 2."""
    decision = decide(
        EvidenceProfile(verified_citations=2, verified_hops=1, asks_prerequisite=True)
    )
    assert decision.mode is not ResponseMode.PREREQUISITE
    assert decision.rule_priority == 12


def test_cross_document_needs_more_than_one_document_and_paper_level_claims() -> None:
    single_doc = decide(
        EvidenceProfile(verified_citations=2, document_count=1, per_paper_claims=True)
    )
    assert single_doc.mode is not ResponseMode.CROSS_DOCUMENT

    no_paper_claims = decide(
        EvidenceProfile(verified_citations=2, document_count=3, per_paper_claims=False)
    )
    assert no_paper_claims.mode is not ResponseMode.CROSS_DOCUMENT


def test_comparative_needs_two_entities_not_just_the_intent() -> None:
    decision = decide(EvidenceProfile(verified_citations=2, entity_count=1, asks_comparison=True))
    assert decision.mode is not ResponseMode.COMPARATIVE


# --- ordering guarantees that the negatives do not cover --------------------------------


def test_conflict_outranks_partial_support() -> None:
    profile = EvidenceProfile(
        has_conflict=True,
        verified_citations=2,
        supported_subclaims=1,
        unsupported_subclaims=1,
    )
    assert decide(profile).mode is ResponseMode.CONFLICT


def test_qualified_exploration_outranks_multi_hop_when_nothing_answers_the_ask() -> None:
    """A hop chain about an adjacent concept must not masquerade as an answer to the ask."""
    profile = EvidenceProfile(verified_citations=0, adjacent_verified=1, verified_hops=3)
    decision = decide(profile)
    assert decision.mode is ResponseMode.QUALIFIED_EXPLORATION
    assert decision.rule_priority == 4


def test_prerequisite_outranks_multi_hop() -> None:
    profile = EvidenceProfile(verified_citations=2, verified_hops=2, asks_prerequisite=True)
    assert decide(profile).mode is ResponseMode.PREREQUISITE


def test_decision_is_deterministic_for_the_same_profile() -> None:
    profile = EvidenceProfile(verified_citations=3, verified_hops=2)
    assert decide(profile) == decide(profile)


# --- vocabulary invariants --------------------------------------------------------------


def test_fallback_is_marked_as_outside_the_table() -> None:
    assert FALLBACK.priority == 99
    assert all(rule.priority != FALLBACK.priority for rule in RULES)
    assert FALLBACK.mode is ResponseMode.ABSTENTION


def test_all_twelve_modes_have_titles() -> None:
    assert set(MODE_TITLES) == set(ResponseMode)
    assert all(title.strip() for title in MODE_TITLES.values())


def test_modes_seven_and_twelve_carry_no_numbered_template() -> None:
    """§10 gives modes 7 and 12 structure, not a template number."""
    assert not has_numbered_template(ResponseMode.PREREQUISITE)
    assert not has_numbered_template(ResponseMode.CLARIFICATION)
    assert len(NUMBERED_TEMPLATE_MODES) == 10


def test_mode_title_tolerates_an_int_from_a_deserialised_payload() -> None:
    assert mode_title(ResponseMode.CONFLICT) == "Conflicting sources"
    assert mode_title(1) == "Single verified fact"  # type: ignore[arg-type]
    assert mode_title(99) == "Unknown mode"  # type: ignore[arg-type]
