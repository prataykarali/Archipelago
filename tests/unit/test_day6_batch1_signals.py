"""Batch 1 signal tests: the contract, both producers, and the policy hand-off.

The tests are grouped by the claim they defend:

* the contract must never let an unreadable or unvalidated signal act;
* each producer must return the *right* non-present status, because ABSENT, FALSE and
  INSUFFICIENT are different facts and the whole failure being repaired was their collapse
  into one ``False``;
* the policy must reach mode 12 / mode 10 on a validated signal and must not reach them on
  an unvalidated one — that second half is the anti-fabrication guard.
"""

from __future__ import annotations

from engine.intent_modes import (
    EvidenceProfile,
    IntentCategory,
    profile_from_payload,
)
from engine.response_policy import decide
from engine.signal_contract import (
    EvidenceSignals,
    Signal,
    SignalBasis,
    SignalStatus,
    SignalValidation,
    absent,
    unknown,
)
from engine.signal_producers import detect_ambiguity, detect_conflict
import pytest


def _source(doc: str, text: str) -> dict[str, object]:
    return {"doc_id": doc, "text_passage": text}


# --- A. the contract ---------------------------------------------------------------


def test_statuses_are_distinct_facts() -> None:
    values = {s.value for s in SignalStatus}
    assert values == {"present", "absent", "false", "insufficient", "unknown"}


@pytest.mark.parametrize(
    ("status", "validation"),
    [
        (SignalStatus.PRESENT, SignalValidation.VALIDATED),
        (SignalStatus.PRESENT, SignalValidation.UNVALIDATED),
        (SignalStatus.ABSENT, SignalValidation.VALIDATED),
        (SignalStatus.FALSE, SignalValidation.VALIDATED),
        (SignalStatus.INSUFFICIENT, SignalValidation.UNVALIDATED),
        (SignalStatus.UNKNOWN, SignalValidation.NOT_APPLICABLE),
    ],
)
def test_only_present_and_validated_is_actionable(
    status: SignalStatus, validation: SignalValidation
) -> None:
    signal = Signal(
        name="x",
        status=status,
        basis=SignalBasis.EVIDENCE,
        origin="test",
        validation=validation,
        rationale="r",
    )
    assert signal.is_actionable() is (
        status is SignalStatus.PRESENT and validation is SignalValidation.VALIDATED
    )


def test_payload_round_trip_preserves_every_field() -> None:
    original = Signal(
        name="conflict",
        status=SignalStatus.PRESENT,
        basis=SignalBasis.EVIDENCE,
        origin="engine.signal_producers.detect_conflict",
        validation=SignalValidation.VALIDATED,
        rationale="same condition",
        value={"metric": "accuracy"},
        refs=("papers/a", "papers/b"),
    )
    restored = Signal.from_payload("conflict", original.to_payload())
    assert restored.status is original.status
    assert restored.validation is original.validation
    assert restored.basis is original.basis
    assert restored.origin == original.origin
    assert restored.refs == original.refs
    assert restored.is_actionable() is True


@pytest.mark.parametrize("garbage", [None, "", 7, [], {"status": "banana"}])
def test_unreadable_round_trip_cannot_act(garbage: object) -> None:
    restored = Signal.from_payload("ambiguity", garbage)
    assert restored.status is SignalStatus.UNKNOWN
    assert restored.is_actionable() is False


def test_absent_is_not_false() -> None:
    assert absent("x", "t", "screened", basis=SignalBasis.EVIDENCE).status is SignalStatus.ABSENT
    assert unknown("y", "t").status is SignalStatus.UNKNOWN


def test_evidence_signals_parse_tolerates_missing_container() -> None:
    signals = EvidenceSignals.parse({})
    assert signals.ambiguity.status is SignalStatus.UNKNOWN
    assert signals.conflict.is_actionable() is False


# --- B1. ambiguity producer --------------------------------------------------------


def test_specific_question_is_not_ambiguous() -> None:
    signal = detect_ambiguity("What is a B+ tree?", ["B+ tree", "decision tree"])
    assert signal.status is SignalStatus.ABSENT
    assert signal.basis is SignalBasis.INTENT


def test_underspecified_reference_with_two_candidates_is_ambiguous() -> None:
    signal = detect_ambiguity("Explain the tree.", ["B+ tree", "decision tree"])
    assert signal.status is SignalStatus.PRESENT
    assert signal.is_actionable() is True
    assert signal.value is not None and len(signal.value["readings"]) == 2


def test_two_candidates_but_bound_evidence_resolves_it() -> None:
    signal = detect_ambiguity(
        "Explain the tree.",
        ["B+ tree", "decision tree"],
        disambiguating=["B+ tree"],
    )
    assert signal.status is SignalStatus.FALSE
    assert signal.is_actionable() is False


def test_single_candidate_is_not_ambiguity() -> None:
    signal = detect_ambiguity("Explain the tree.", ["B+ tree"])
    assert signal.status is SignalStatus.FALSE


def test_no_candidate_is_insufficient_not_ambiguous() -> None:
    signal = detect_ambiguity("Explain the widget.", ["B+ tree"])
    assert signal.status is SignalStatus.INSUFFICIENT
    assert signal.is_actionable() is False


def test_pronoun_reference_is_underspecified() -> None:
    signal = detect_ambiguity("What does it cost?", ["paging", "paging cost"])
    assert signal.status in {SignalStatus.PRESENT, SignalStatus.INSUFFICIENT, SignalStatus.FALSE}
    assert signal.basis is SignalBasis.INTENT


def test_empty_query_is_unknown() -> None:
    assert detect_ambiguity("   ").status is SignalStatus.UNKNOWN


# --- B2. conflict producer ---------------------------------------------------------


def test_no_sources_is_unknown_not_absent() -> None:
    assert detect_conflict([]).status is SignalStatus.UNKNOWN


def test_sources_without_opposing_claims_is_absent() -> None:
    signal = detect_conflict([_source("papers/a", "Attention improves throughput.")])
    assert signal.status is SignalStatus.ABSENT
    assert signal.is_actionable() is False


def test_opposing_claims_under_same_condition_conflict() -> None:
    signal = detect_conflict(
        [
            _source("papers/a", "On ImageNet this model increases accuracy."),
            _source("papers/b", "On ImageNet the baseline decreases accuracy."),
        ]
    )
    assert signal.status is SignalStatus.PRESENT
    assert signal.is_actionable() is True
    assert signal.value is not None and signal.value["condition"] == "imagenet"


def test_opposing_claims_under_different_conditions_are_not_a_conflict() -> None:
    """The guard the owner asked for: two results, not a contradiction."""
    signal = detect_conflict(
        [
            _source("papers/a", "On ImageNet this model increases accuracy."),
            _source("papers/b", "On SST-2 the baseline decreases accuracy."),
        ]
    )
    assert signal.status is SignalStatus.FALSE
    assert signal.is_actionable() is False
    assert "two\nresults" not in signal.rationale.lower()
    assert "not a contradiction" in signal.rationale


def test_opposing_claims_without_named_condition_are_insufficient() -> None:
    signal = detect_conflict(
        [
            _source("papers/a", "Our method increases accuracy substantially."),
            _source("papers/b", "The baseline decreases accuracy overall."),
        ]
    )
    assert signal.status is SignalStatus.INSUFFICIENT
    assert signal.is_actionable() is False


def test_non_paper_sources_are_not_compared() -> None:
    signal = detect_conflict(
        [
            _source("books/a", "Increases accuracy on ImageNet."),
            _source("books/b", "Decreases accuracy on ImageNet."),
        ]
    )
    assert signal.status is SignalStatus.ABSENT


# --- C. policy hand-off ------------------------------------------------------------


def _payload(signals: EvidenceSignals, citations: int = 0) -> dict[str, object]:
    return {
        "signals": signals.to_payload(),
        "citations": [{"doc_id": f"papers/{i}"} for i in range(citations)],
        "verified_citation_count": citations,
    }


def _signals(ambiguity: Signal, conflict: Signal) -> EvidenceSignals:
    return EvidenceSignals(ambiguity=ambiguity, conflict=conflict)


def test_validated_ambiguity_reaches_the_profile_and_selects_clarification() -> None:
    signals = _signals(
        detect_ambiguity("Explain the tree.", ["B+ tree", "decision tree"]),
        unknown("conflict", "test"),
    )
    profile = profile_from_payload(_payload(signals), hops=0, intent="concept_learning")
    assert profile.ambiguity_readings == 2
    assert decide(profile).mode == 12


def test_unvalidated_ambiguity_does_not_select_clarification() -> None:
    signals = _signals(
        detect_ambiguity("Explain the widget.", ["B+ tree"]),
        unknown("conflict", "test"),
    )
    profile = profile_from_payload(_payload(signals), hops=0, intent="concept_learning")
    assert profile.ambiguity_readings == 0
    assert decide(profile).mode != 12


def test_validated_conflict_selects_conflict_mode() -> None:
    signals = _signals(
        unknown("ambiguity", "test"),
        detect_conflict(
            [
                _source("papers/a", "On ImageNet this model increases accuracy."),
                _source("papers/b", "On ImageNet the baseline decreases accuracy."),
            ]
        ),
    )
    profile = profile_from_payload(
        _payload(signals, citations=2), hops=1, intent="concept_learning"
    )
    assert profile.has_conflict is True
    assert decide(profile).mode == 10


def test_conflict_false_does_not_select_conflict_mode_even_with_legacy_key() -> None:
    """An unvalidated pair must not claw a mode back through the pre-existing boolean."""
    signals = _signals(
        unknown("ambiguity", "test"),
        detect_conflict(
            [
                _source("papers/a", "On ImageNet this model increases accuracy."),
                _source("papers/b", "On SST-2 the baseline decreases accuracy."),
            ]
        ),
    )
    payload = _payload(signals, citations=2)
    payload["source_conflicts"] = [{"legacy": "truthy"}]
    profile = profile_from_payload(payload, hops=1, intent="concept_learning")
    assert profile.has_conflict is False
    assert decide(profile).mode != 10


def test_profile_without_signals_keeps_previous_behaviour() -> None:
    profile = profile_from_payload(
        {"citations": [], "source_conflicts": [{"legacy": "truthy"}]},
        hops=0,
        intent="concept_learning",
    )
    assert profile.has_conflict is True


def test_conflict_outranks_ambiguity_when_sources_are_cited() -> None:
    """Recorded, not endorsed: row 2 fires ahead of row 1 once citations exist.

    The table's ambiguity predicate is deliberately narrow — two readings with nothing to
    disambiguate them. Add cited sources and conflict wins, so a genuinely ambiguous
    question is answered as a disagreement. That is the current first-match-wins behaviour
    and this test pins it; whether row 1 should be unconditional is an open design question
    for the owner, not something Batch 1 may change silently.
    """
    signals = _signals(
        detect_ambiguity("Explain the tree.", ["B+ tree", "decision tree"]),
        detect_conflict(
            [
                _source("papers/a", "On ImageNet this model increases accuracy."),
                _source("papers/b", "On ImageNet the baseline decreases accuracy."),
            ]
        ),
    )
    profile = profile_from_payload(
        _payload(signals, citations=2), hops=1, intent="concept_learning"
    )
    assert isinstance(profile, EvidenceProfile)
    assert profile.ambiguity_readings == 2
    assert profile.has_conflict is True
    assert decide(profile).mode == 10


def test_ambiguity_wins_only_with_no_citations_to_disambiguate_it() -> None:
    signals = _signals(
        detect_ambiguity("Explain the tree.", ["B+ tree", "decision tree"]),
        unknown("conflict", "test"),
    )
    profile = profile_from_payload(
        _payload(signals, citations=0), hops=0, intent="concept_learning"
    )
    assert decide(profile).mode == 12
    assert profile.intent is IntentCategory.CONCEPT_LEARNING
