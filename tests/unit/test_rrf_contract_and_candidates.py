"""RRF input-contract correctness and missing-evidence candidate policy.

Part 1 pins reciprocal rank fusion against hand-calculated reference scores using
the standard formula ``1 / (k + rank)`` with 1-based ranks. It also pins the exact
contract violation that produced the reported rank-4 anomaly.

Part 2 pins the four candidate dispositions so that an unevidenced relationship is
preserved for audit but cannot reach the graph as authoritative guidance.
"""

from __future__ import annotations

import json

import pytest

from archipelago.eval.retrieval_baselines import DEFAULT_RRF_K, rrf_fuse
from okf.evidence_bounds.validation import (
    CandidateDisposition,
    IngestionConfig,
    validate_raw_extraction,
)

pytestmark = pytest.mark.unit

K = DEFAULT_RRF_K
CONFIG = IngestionConfig(
    corpus_snapshot_id="snapshot_rrf_test",
    source_id="src_dev",
    extraction_utc="2026-11-29T00:00:00+00:00",
)
PASSAGE_ID = "pass_os_02"
PASSAGE_TEXT = "Virtual memory divides the address space into pages. A page fault occurs."


# -- Part 1: reciprocal rank fusion ----------------------------------------
def test_rrf_matches_hand_calculated_reference_scores() -> None:
    """RRF(d) = sum_r 1 / (k + rank_r(d)), ranks 1-based."""
    ranking_a = [("d1", 1.0), ("d2", 0.5), ("d3", 0.1)]
    ranking_b = [("d2", 9.0), ("d1", 5.0)]

    fused = dict(rrf_fuse([ranking_a, ranking_b], k=K, top_k=10))

    assert fused["d1"] == pytest.approx(1 / (K + 1) + 1 / (K + 2))
    assert fused["d2"] == pytest.approx(1 / (K + 2) + 1 / (K + 1))
    assert fused["d3"] == pytest.approx(1 / (K + 3))

    # Equal scores are broken deterministically by passage id, not by input order.
    order = [pid for pid, _ in rrf_fuse([ranking_a, ranking_b], k=K, top_k=10)]
    assert order[:2] == ["d1", "d2"]


def test_rrf_rank_two_twice_does_not_automatically_win() -> None:
    """A real RRF property, contrary to my earlier assumption.

    ``target`` is 2nd in both lists: 2/(k+2) = 0.0322581.
    ``x`` is 1st in one and 3rd in the other: 1/(k+1) + 1/(k+3) = 0.0322664.

    So a rank-1 plus rank-3 pair *out-scores* a rank-2 plus rank-2 pair by about
    8e-6. Fusion is not a promise that consistent-but-lower placement wins, and the
    earlier report's claim that the target "should have been rank 2" was an
    assumption rather than arithmetic.
    """
    ranking_a = [("x", 1.0), ("target", 0.9), ("y", 0.8), ("z", 0.7)]
    ranking_b = [("y", 1.0), ("target", 0.9), ("x", 0.8), ("z", 0.7)]

    fused = dict(rrf_fuse([ranking_a, ranking_b], k=K, top_k=4))

    assert fused["target"] == pytest.approx(2 / (K + 2))
    assert fused["x"] == pytest.approx(1 / (K + 1) + 1 / (K + 3))
    assert fused["x"] > fused["target"], "rank-1 plus rank-3 edges out rank-2 twice"
    # y holds the mirror positions of x, so it ties rather than losing.
    assert fused["y"] == pytest.approx(fused["x"])
    assert fused["target"] > fused["z"], "target still beats rank-4 twice"

    order = [pid for pid, _ in rrf_fuse([ranking_a, ranking_b], k=K, top_k=4)]
    assert order[:2] == ["x", "y"], "tie broken by passage id"
    assert order[2] == "target"


def test_rrf_score_is_ignored_only_rank_matters() -> None:
    """Magnitudes must not influence fusion; otherwise it is not RRF."""
    small = [("a", 0.01), ("b", 0.005)]
    large = [("a", 1000.0), ("b", 500.0)]
    assert rrf_fuse([small], k=K, top_k=2) == rrf_fuse([large], k=K, top_k=2)


def test_rrf_deduplicates_within_a_single_ranking() -> None:
    ranking = [("dup", 1.0), ("other", 0.5), ("dup", 0.1)]
    fused = dict(rrf_fuse([ranking], k=K, top_k=5))
    assert fused["dup"] == pytest.approx(1 / (K + 1)), "earliest rank must be preserved"
    assert fused["other"] == pytest.approx(1 / (K + 2))


def test_missing_document_is_simply_absent_not_zero_weighted() -> None:
    fused = dict(rrf_fuse([[("only_a", 1.0)], [("only_b", 1.0)]], k=K, top_k=5))
    assert fused["only_a"] == pytest.approx(1 / (K + 1))
    assert fused["only_b"] == pytest.approx(1 / (K + 1))


def test_list_entries_are_stringified_and_never_match_tuples() -> None:
    """The exact contract violation behind the reported rank-4 anomaly.

    A JSON round-trip turns ``(id, score)`` tuples into lists. ``rrf_fuse`` reads a
    non-tuple entry with ``str(entry)``, so the passage id becomes the stringified
    whole pair and never matches its tuple counterpart. Callers must pass tuples.
    """
    as_tuples = [("p1", 0.9), ("p_target", 0.8)]
    as_lists = [["p1", 0.9], ["p_target", 0.8]]

    fused_ids = [pid for pid, _ in rrf_fuse([as_lists], k=K, top_k=10)]
    assert "p_target" not in fused_ids
    assert all(pid.startswith("[") for pid in fused_ids)

    assert [pid for pid, _ in rrf_fuse([as_tuples], k=K, top_k=10)] == ["p1", "p_target"]


def test_rrf_rejects_non_positive_constant() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        rrf_fuse([[("a", 1.0)]], k=0, top_k=1)


# -- Part 2: candidate dispositions ----------------------------------------
def _concept() -> dict[str, object]:
    return {
        "concept_id": "c_a",
        "concept_name": "Page Table",
        "definition": "maps pages to frames",
        "definition_provenance": "source_extracted",
        "definition_evidence_candidates": [
            {"evidence_text": "Virtual memory", "evidence_span": "Virtual memory"}
        ],
        "concept_type": "definition",
        "difficulty": "foundational",
        "source_extracted": True,
        "review_status": "PENDING_REVIEW",
    }


def _relationship(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "relationship_id": "r1",
        "source_concept_id": "c_a",
        "target_concept_id": "c_b",
        "relationship_type": "part_of",
        "direction": "source_to_target",
        "extraction_method": "llm_inferred",
        "is_inferred": True,
        "evidence_candidates": [{"evidence_text": "page fault", "evidence_span": "page fault"}],
        "source_extracted": False,
        "review_status": "PENDING_REVIEW",
    }
    base.update(overrides)
    return base


def _run(relationships: list[dict[str, object]]):
    raw = json.dumps(
        {
            "passage_id": PASSAGE_ID,
            "concepts": [
                _concept(),
                {**_concept(), "concept_id": "c_b", "concept_name": "Page Fault"},
            ],
            "relationships": relationships,
        }
    )
    return validate_raw_extraction(
        raw,
        passage_id=PASSAGE_ID,
        passage_text=PASSAGE_TEXT,
        known_concepts=(),
        config=CONFIG,
    )


def test_unevidenced_relationship_is_preserved_but_kept_out_of_the_graph() -> None:
    outcome = _run([_relationship(evidence_candidates=[])])
    assert outcome.accepted is True, outcome.reasons
    assert outcome.edges == (), "an unevidenced candidate must not become a graph edge"
    assert len(outcome.candidates) == 1
    record = outcome.candidates[0]
    assert record.disposition is CandidateDisposition.AWAITING_EVIDENCE
    assert record.raw["relationship_id"] == "r1", "the raw candidate must be inspectable"


def test_supported_relationship_is_recorded_as_supported() -> None:
    outcome = _run([_relationship()])
    assert len(outcome.edges) == 1
    assert outcome.candidates[0].disposition is CandidateDisposition.SUPPORTED


def test_reversed_direction_and_unresolved_endpoint_are_distinct_dispositions() -> None:
    reversed_outcome = _run(
        [_relationship(relationship_type="prerequisite", direction="target_to_source")]
    )
    assert reversed_outcome.candidates[0].disposition is CandidateDisposition.INVALID_MODEL_OUTPUT

    unresolved_outcome = _run([_relationship(target_concept_id="c_absent")])
    assert (
        unresolved_outcome.candidates[0].disposition is CandidateDisposition.QUARANTINED_UNRESOLVED
    )


def test_unevidenced_candidate_does_not_block_acceptance_but_is_counted() -> None:
    outcome = _run([_relationship(evidence_candidates=[]), _relationship(relationship_id="r2")])
    assert outcome.accepted is True, outcome.reasons
    assert outcome.evidence_missing_count == 1
    dispositions = [candidate.disposition for candidate in outcome.candidates]
    assert CandidateDisposition.AWAITING_EVIDENCE in dispositions
    assert CandidateDisposition.SUPPORTED in dispositions
