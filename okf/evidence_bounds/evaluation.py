"""Evaluation metrics for evidence-conditioned behaviour (D14-N Workstream G).

Scope note, stated plainly: these are metrics for *development fixtures*. Passing
them demonstrates that the implementation behaves as specified. It is **not**
scientific evidence that the mechanism improves learning, and it must not be
reported as a D15 result. Every record carries blank human-judgement fields so the
absence of human review is visible in the artifact rather than implied.

Retrieval metrics (Recall@k, MRR, nDCG@k) are deliberately **not** reimplemented
here. They already exist in ``archipelago.eval.retrieval_baselines`` and importing
that from ``okf`` would invert the layering rule (``archipelago -> okf`` only).
Those metrics are consumed on the application side.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from okf.evidence_bounds.policy import AnswerabilityDecision, NavigationOffer, PolicyOutcome
from okf.evidence_bounds.schema import EvidenceQualifiedEdge, RelationshipType, RoleDirection
from okf.evidence_bounds.states import EvidenceState

# English text averages roughly four characters per token; this is an estimate for
# budgeting comparisons, never a substitute for the tokenizer's own count.
CHARS_PER_TOKEN_ESTIMATE = 4


@dataclass(frozen=True)
class EvaluationRecord:
    """One outcome paired with its expectation and blank human fields."""

    condition_code: str
    expected: AnswerabilityDecision
    actual: AnswerabilityDecision
    offers_returned: int
    expected_no_recommendation: bool
    actual_no_recommendation: bool
    context_chars: int = 0
    human_reviewer_id: str = ""
    human_reviewed_at_utc: str = ""
    human_faithfulness: str = ""
    human_navigation_usefulness: str = ""
    human_notes: str = ""


def abstention_correctness(records: Sequence[EvaluationRecord]) -> dict[str, float | int]:
    """Fraction of conditions where the decision matched the specification."""
    total = len(records)
    if total == 0:
        return {"total": 0, "correct": 0, "accuracy": 0.0}
    correct = sum(1 for record in records if record.actual is record.expected)
    return {"total": total, "correct": correct, "accuracy": correct / total}


def abstention_error_breakdown(
    records: Sequence[EvaluationRecord],
) -> dict[str, int]:
    """Separate the two failure directions, which have very different costs.

    ``over_answered`` is the dangerous one: asserting substance without support.
    ``over_abstained`` is merely unhelpful.
    """
    over_answered = sum(
        1
        for record in records
        if record.expected is AnswerabilityDecision.ABSTAIN
        and record.actual is not AnswerabilityDecision.ABSTAIN
    )
    over_abstained = sum(
        1
        for record in records
        if record.expected is not AnswerabilityDecision.ABSTAIN
        and record.actual is AnswerabilityDecision.ABSTAIN
    )
    return {"over_answered": over_answered, "over_abstained": over_abstained}


def risk_coverage_curve(
    records: Sequence[EvaluationRecord],
) -> tuple[dict[str, float], ...]:
    """Risk-coverage points ordered by increasing coverage.

    Coverage is the share of conditions the system was willing to answer. Risk is
    the share of those answers that were wrong. A system that abstains on
    everything has zero risk and zero coverage, which is why both numbers are
    always reported together.
    """
    total = len(records)
    if total == 0:
        return ()
    answered = [record for record in records if record.actual is not AnswerabilityDecision.ABSTAIN]
    if not answered:
        return ({"coverage": 0.0, "risk": 0.0, "answered": 0},)
    wrong = sum(1 for record in answered if record.actual is not record.expected)
    return (
        {
            "coverage": len(answered) / total,
            "risk": wrong / len(answered),
            "answered": len(answered),
        },
    )


def supported_next_step_accuracy(
    offers: Sequence[NavigationOffer],
    expected_targets: Iterable[str],
) -> dict[str, float | int]:
    """How often a validated, evidence-supported next step matched expectation."""
    expected = set(expected_targets)
    validated = [offer for offer in offers if offer.validated_guidance]
    if not expected:
        return {"expected": 0, "validated_offers": len(validated), "hit_rate": 0.0}
    hits = sum(1 for offer in validated if offer.concept_id in expected)
    return {
        "expected": len(expected),
        "validated_offers": len(validated),
        "hit_rate": hits / len(expected),
    }


def navigation_task_completion(
    offers: Sequence[NavigationOffer],
    target_concept_id: str,
    *,
    k: int,
) -> bool:
    """Whether the required navigation target appears within the first ``k`` offers."""
    return any(offer.concept_id == target_concept_id for offer in offers[:k])


def relationship_precision(
    predicted: Sequence[EvidenceQualifiedEdge],
    gold: Iterable[tuple[str, str, RelationshipType]],
) -> dict[str, float | int]:
    """Precision of typed relationships, ignoring direction."""
    gold_set = set(gold)
    predicted_set = {
        (edge.source_concept_id, edge.target_concept_id, edge.relationship_type)
        for edge in predicted
    }
    if not predicted_set:
        return {"predicted": 0, "correct": 0, "precision": 0.0}
    correct = len(predicted_set & gold_set)
    return {
        "predicted": len(predicted_set),
        "correct": correct,
        "precision": correct / len(predicted_set),
    }


def direction_accuracy(
    predicted: Sequence[EvidenceQualifiedEdge],
    gold: Iterable[tuple[str, str, RelationshipType]],
) -> float:
    """Fraction of predicted edges stored in the correct semantic direction."""
    gold_set = set(gold)
    if not predicted:
        return 0.0
    correct = sum(
        1
        for edge in predicted
        if edge.direction is RoleDirection.SOURCE_TO_TARGET
        and (edge.source_concept_id, edge.target_concept_id, edge.relationship_type) in gold_set
    )
    return correct / len(predicted)


def claim_citation_support_rate(outcome: PolicyOutcome) -> dict[str, float | int]:
    """Share of asserted claims that carry at least one quote-verified span."""
    claims = outcome.supported_claims
    if not claims:
        return {"claims": 0, "with_verified_span": 0, "rate": 0.0}
    supported = sum(
        1 for claim in claims if any(span.quote_verified for span in claim.support.candidate_spans)
    )
    return {
        "claims": len(claims),
        "with_verified_span": supported,
        "rate": supported / len(claims),
    }


def answer_coverage(outcome: PolicyOutcome) -> float:
    """Share of the submitted claims the system was willing to assert."""
    total = len(outcome.supported_claims) + len(outcome.unsupported_claims)
    if total == 0:
        return 0.0
    return len(outcome.supported_claims) / total


def context_token_estimate(text: str) -> int:
    """Rough context budget in tokens, for comparing retrieval budgets only."""
    return len(text) // CHARS_PER_TOKEN_ESTIMATE


def evidence_state_histogram(records: Sequence[EvaluationRecord]) -> Mapping[str, int]:
    """Count of decisions, useful for spotting a policy that never abstains."""
    counts: dict[str, int] = {decision.value: 0 for decision in AnswerabilityDecision}
    for record in records:
        counts[record.actual.value] += 1
    return counts


def every_state_is_reachable_code_review() -> dict[str, str]:
    """Documentation helper: which evidence state each fixture is meant to exercise.

    Deliberately returns a mapping rather than asserting anything. It exists so a
    reader can check coverage of the five states without grepping fixtures.
    """
    return {
        EvidenceState.DIRECT_SUPPORT.value: "conditions A",
        EvidenceState.PARTIAL_SUPPORT.value: "conditions C",
        EvidenceState.CONFLICTING_EVIDENCE.value: "conditions G",
        EvidenceState.NO_ACCEPTED_SUPPORT.value: "conditions D, F",
        EvidenceState.NOT_ASSESSED.value: "conditions B, E, H",
    }


@dataclass(frozen=True)
class FixtureEvaluationSummary:
    """Aggregate over all conditions. Human fields stay blank by construction."""

    records: tuple[EvaluationRecord, ...] = ()
    state_histogram: Mapping[str, int] = field(default_factory=dict)

    def decision_accuracy(self) -> float:
        return float(abstention_correctness(self.records)["accuracy"])
