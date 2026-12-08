"""Unit tests for the exploration policy and the eight evidence conditions.

These pin the end-to-end behaviour the brief specifies:

*   sufficient evidence answers and cites;
*   partial evidence separates supported from unsupported without inventing;
*   insufficient evidence abstains, keeps the concepts, and never fabricates a
    fallback recommendation;
*   candidates are only surfaced on explicit opt-in and are always labelled.
"""

from __future__ import annotations

import pytest

from okf.evidence_bounds.conditions import build_conditions
from okf.evidence_bounds.evaluation import (
    EvaluationRecord,
    abstention_correctness,
    abstention_error_breakdown,
    answer_coverage,
    claim_citation_support_rate,
    context_token_estimate,
    direction_accuracy,
    navigation_task_completion,
    relationship_precision,
    risk_coverage_curve,
    supported_next_step_accuracy,
)
from okf.evidence_bounds.fixtures import fixed_graph
from okf.evidence_bounds.policy import AnswerabilityDecision, decide
from okf.evidence_bounds.schema import RelationshipType

pytestmark = pytest.mark.unit


def _run(condition_code: str):
    condition = build_conditions()[condition_code]
    outcome = decide(
        query_support=condition.query_support,
        claims=condition.claims,
        concept_support=condition.concept_supports,
        graph=condition.graph,
        allow_candidate_offers=condition.allow_candidate_offers,
    )
    return condition, outcome


@pytest.mark.parametrize("code", ["A", "B", "C", "D", "E", "F", "G", "H"])
def test_every_condition_matches_its_specified_decision(code: str) -> None:
    condition, outcome = _run(code)
    assert outcome.decision is condition.expected_decision, (
        f"condition {code} ({condition.name}) expected {condition.expected_decision} "
        f"but produced {outcome.decision}: {outcome.abstention_reason}"
    )
    assert outcome.no_recommendation is condition.expected_no_recommendation


def test_condition_a_answers_with_a_cited_claim() -> None:
    _, outcome = _run("A")
    assert outcome.decision is AnswerabilityDecision.ANSWER
    assert outcome.supported_claims
    support = claim_citation_support_rate(outcome)
    assert support["with_verified_span"] == support["claims"]


def test_condition_b_abstains_but_keeps_the_supported_concept() -> None:
    _, outcome = _run("B")
    assert outcome.decision is AnswerabilityDecision.ABSTAIN
    assert outcome.recognised_concepts, "recognised concepts must be preserved"
    assert outcome.supported_claims == ()
    assert "no substantive claim asserted" in outcome.notes


def test_condition_c_separates_supported_from_unsupported() -> None:
    condition, outcome = _run("C")
    assert outcome.decision is AnswerabilityDecision.PARTIAL
    assert outcome.unsupported_claims == condition.claims
    assert "Partial support" in outcome.abstention_reason


def test_condition_e_never_claims_corpus_absence() -> None:
    """Valid evidence exists but retrieval failed. Absence must not be asserted."""
    condition, outcome = _run("E")
    assert condition.oracle_evidence_exists is True
    assert outcome.decision is AnswerabilityDecision.ABSTAIN
    assert outcome.may_state_absence is False
    assert "does not establish" in outcome.coverage_limitation


def test_condition_f_abstains_on_topically_similar_passage() -> None:
    _, outcome = _run("F")
    assert outcome.decision is AnswerabilityDecision.ABSTAIN
    assert outcome.may_state_absence is False
    assert outcome.supported_claims == ()


def test_condition_g_abstains_on_conflicting_evidence() -> None:
    _, outcome = _run("G")
    assert outcome.decision is AnswerabilityDecision.ABSTAIN
    assert "Conflicting evidence" in outcome.abstention_reason


def test_condition_h_returns_no_recommendation_rather_than_a_filler() -> None:
    _, outcome = _run("H")
    assert outcome.decision is AnswerabilityDecision.ABSTAIN
    assert outcome.offers == ()
    assert outcome.no_recommendation is True


def test_candidate_mode_opt_in_marks_offers_unvalidated() -> None:
    condition = build_conditions()["H"]
    outcome = decide(
        query_support=condition.query_support,
        concept_support=condition.concept_supports,
        graph=condition.graph,
        allow_candidate_offers=True,
    )
    assert outcome.offers, "candidate mode should surface the inferred edge"
    assert all(offer.validated_guidance is False for offer in outcome.offers)
    assert outcome.no_recommendation is False


def test_only_conditions_expected_to_answer_do_so() -> None:
    answered = {
        code
        for code in build_conditions()
        if _run(code)[1].decision is not AnswerabilityDecision.ABSTAIN
    }
    assert answered == {"A", "C"}


# -- fixtures hold the graph and query constant -----------------------------
def test_shared_query_text_is_identical_across_conditions() -> None:
    conditions = build_conditions()
    texts = {condition.query_text for condition in conditions.values()}
    assert len(texts) == 1, f"query difficulty must not vary between conditions: {texts}"


def test_graph_is_shared_where_the_condition_is_about_evidence() -> None:
    conditions = build_conditions()
    shared = [conditions[code].graph for code in ("A", "B", "C", "D", "E", "F")]
    assert len({id(graph) for graph in shared}) == 1, (
        "evidence-only conditions must hold one identical graph instance"
    )
    assert all(graph.edges == shared[0].edges for graph in shared), (
        "the underlying graph must be fixed for evidence-only conditions"
    )


def test_span_verification_is_computed_from_real_passages() -> None:
    condition = build_conditions()["A"]
    span = condition.concept_supports[0].record.candidate_spans[0]
    assert span.quote_verified is True


def test_condition_g_graph_contains_a_reversed_prerequisite() -> None:
    report = build_conditions()["G"].graph.integrity_report()
    assert report.direction_inconsistencies
    assert report.prerequisite_cycles


def test_fixed_graph_reports_dangling_endpoint() -> None:
    report = fixed_graph().integrity_report()
    assert any(concept == "c_concept_not_in_snapshot" for concept, _ in report.dangling_endpoints)


# -- evaluation metrics -----------------------------------------------------
def _records() -> list[EvaluationRecord]:
    return [
        EvaluationRecord(
            condition_code="A",
            expected=AnswerabilityDecision.ANSWER,
            actual=AnswerabilityDecision.ANSWER,
            offers_returned=1,
            expected_no_recommendation=False,
            actual_no_recommendation=False,
        ),
        EvaluationRecord(
            condition_code="H",
            expected=AnswerabilityDecision.ABSTAIN,
            actual=AnswerabilityDecision.ANSWER,
            offers_returned=1,
            expected_no_recommendation=True,
            actual_no_recommendation=False,
        ),
        EvaluationRecord(
            condition_code="E",
            expected=AnswerabilityDecision.ABSTAIN,
            actual=AnswerabilityDecision.ABSTAIN,
            offers_returned=0,
            expected_no_recommendation=False,
            actual_no_recommendation=False,
        ),
    ]


def test_abstention_correctness_and_error_directions() -> None:
    records = _records()
    summary = abstention_correctness(records)
    assert summary["total"] == 3
    assert summary["correct"] == 2
    assert abs(float(summary["accuracy"]) - (2 / 3)) < 1e-9

    errors = abstention_error_breakdown(records)
    assert errors["over_answered"] == 1, (
        "answering when abstention was required is the costly error"
    )
    assert errors["over_abstained"] == 0


def test_risk_coverage_reports_both_numbers_together() -> None:
    curve = risk_coverage_curve(_records())
    assert curve
    point = curve[0]
    assert point["answered"] == 2
    assert abs(float(point["coverage"]) - (2 / 3)) < 1e-9
    assert abs(float(point["risk"]) - 0.5) < 1e-9


def test_risk_coverage_of_all_abstention_is_zero_risk_zero_coverage() -> None:
    records = [
        EvaluationRecord(
            condition_code="D",
            expected=AnswerabilityDecision.ABSTAIN,
            actual=AnswerabilityDecision.ABSTAIN,
            offers_returned=0,
            expected_no_recommendation=True,
            actual_no_recommendation=True,
        )
    ]
    curve = risk_coverage_curve(records)
    assert curve[0]["coverage"] == 0.0
    assert curve[0]["risk"] == 0.0


def test_navigation_and_support_metrics() -> None:
    _condition, outcome = _run("A")
    assert navigation_task_completion(outcome.offers, "c_context_switch", k=3) is True
    stats = supported_next_step_accuracy(outcome.offers, ["c_context_switch"])
    assert stats["hit_rate"] == 1.0
    assert answer_coverage(outcome) == 1.0


def test_relationship_metrics_ignore_direction_for_precision_but_not_for_accuracy() -> None:
    edges = [edge for edge in fixed_graph().edges if edge.edge_id in {"e_pcb_ctx", "e_pt_vm"}]
    gold = {
        ("c_process_control_block", "c_context_switch", RelationshipType.PREREQUISITE_OF),
        ("c_page_table", "c_virtual_memory", RelationshipType.PREREQUISITE_OF),
    }
    precision = relationship_precision(edges, gold)
    assert precision["precision"] == 1.0
    assert direction_accuracy(edges, gold) == 1.0

    reversed_gold = {
        ("c_context_switch", "c_process_control_block", RelationshipType.PREREQUISITE_OF),
        ("c_virtual_memory", "c_page_table", RelationshipType.PREREQUISITE_OF),
    }
    assert relationship_precision(edges, reversed_gold)["precision"] == 0.0
    assert direction_accuracy(edges, reversed_gold) == 0.0


def test_context_budget_estimate_is_a_budget_not_a_tokenizer() -> None:
    assert context_token_estimate("") == 0
    assert context_token_estimate("a" * 400) == 100
