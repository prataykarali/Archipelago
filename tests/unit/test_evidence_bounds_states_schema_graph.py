"""Unit tests for independent evidence states, edge schema and graph navigation.

These tests pin the behaviours that stop overclaiming:

*   absence cannot be asserted from an empty retrieval result;
*   a relationship is never validated merely because its endpoints are;
*   reverse navigation is derived, never stored as a duplicate edge;
*   faults are reported, never silently deleted.
"""

from __future__ import annotations

import pytest

from okf.evidence_bounds.graph import EvidenceQualifiedGraph
from okf.evidence_bounds.schema import (
    EvidenceClass,
    EvidenceQualifiedEdge,
    RelationshipType,
    RoleDirection,
    from_v5_record,
    to_v5_record,
    validate_edge,
)
from okf.evidence_bounds.states import (
    CoverageScope,
    EvidenceSpan,
    EvidenceState,
    HumanReviewStatus,
    ProvenanceKind,
    SemanticAssessment,
    SupportChannel,
    SupportRecord,
    absence_claim_is_warranted,
    derive_state,
)

pytestmark = pytest.mark.unit

SNAPSHOT = "snapshot_test"
VERIFIED_SPAN = EvidenceSpan(
    passage_id="p1",
    source_id="s1",
    span_text="a verified quote",
    quote_verified=True,
)
UNVERIFIED_SPAN = EvidenceSpan(
    passage_id="p1",
    source_id="s1",
    span_text="a quote nobody checked",
    quote_verified=False,
)


def _edge(
    *,
    edge_id: str = "e1",
    source: str = "a",
    target: str = "b",
    relationship_type: RelationshipType = RelationshipType.PREREQUISITE_OF,
    inferred: bool = False,
    spans: tuple[EvidenceSpan, ...] = (VERIFIED_SPAN,),
    review: HumanReviewStatus = HumanReviewStatus.PENDING_REVIEW,
    direction: RoleDirection = RoleDirection.SOURCE_TO_TARGET,
) -> EvidenceQualifiedEdge:
    return EvidenceQualifiedEdge(
        edge_id=edge_id,
        source_concept_id=source,
        target_concept_id=target,
        relationship_type=relationship_type,
        direction=direction,
        candidate_passage_ids=tuple(sorted({span.passage_id for span in spans})),
        supporting_spans=spans,
        extraction_method=(
            ProvenanceKind.MODEL_INFERRED if inferred else ProvenanceKind.SOURCE_EXPLICIT
        ),
        is_inferred=inferred,
        review_status=review,
        corpus_snapshot_id=SNAPSHOT,
    )


# -- states -----------------------------------------------------------------
def test_absence_claim_requires_corpus_complete() -> None:
    assert absence_claim_is_warranted(CoverageScope.CORPUS_COMPLETE) is True
    assert absence_claim_is_warranted(CoverageScope.SNAPSHOT_SEARCHED) is False
    assert absence_claim_is_warranted(CoverageScope.RETRIEVAL_ONLY) is False


def test_empty_retrieval_cannot_be_recorded_as_no_accepted_support() -> None:
    """The central guard: nothing retrieved + nothing assessed is NOT_ASSESSED."""
    with pytest.raises(ValueError, match="RETRIEVAL_ONLY"):
        SupportRecord(
            target_id="q1",
            channel=SupportChannel.QUERY,
            state=EvidenceState.NO_ACCEPTED_SUPPORT,
            coverage_scope=CoverageScope.RETRIEVAL_ONLY,
        )


def test_scoped_negative_is_allowed_once_something_assessed_it() -> None:
    record = SupportRecord(
        target_id="q1",
        channel=SupportChannel.QUERY,
        state=EvidenceState.NO_ACCEPTED_SUPPORT,
        semantic_assessment=SemanticAssessment.DOES_NOT_ENTAIL,
        coverage_scope=CoverageScope.RETRIEVAL_ONLY,
    )
    assert record.state is EvidenceState.NO_ACCEPTED_SUPPORT


def test_derive_state_precedence() -> None:
    # human review outranks everything
    assert (
        derive_state(
            candidate_span_count=0,
            semantic_assessment=SemanticAssessment.DOES_NOT_ENTAIL,
            human_review=HumanReviewStatus.REVIEWED_SUPPORTED,
            coverage_scope=CoverageScope.RETRIEVAL_ONLY,
        )
        is EvidenceState.DIRECT_SUPPORT
    )
    # conflict is never averaged away
    assert (
        derive_state(
            candidate_span_count=3,
            semantic_assessment=SemanticAssessment.ENTAILS,
            human_review=HumanReviewStatus.PENDING_REVIEW,
            coverage_scope=CoverageScope.SNAPSHOT_SEARCHED,
            contradictory_span_count=2,
        )
        is EvidenceState.CONFLICTING_EVIDENCE
    )
    # nothing found, corpus fully searched
    assert (
        derive_state(
            candidate_span_count=0,
            semantic_assessment=SemanticAssessment.NOT_ASSESSED,
            human_review=HumanReviewStatus.PENDING_REVIEW,
            coverage_scope=CoverageScope.CORPUS_COMPLETE,
        )
        is EvidenceState.NO_ACCEPTED_SUPPORT
    )
    # nothing found, only retrieval searched -> NOT_ASSESSED
    assert (
        derive_state(
            candidate_span_count=0,
            semantic_assessment=SemanticAssessment.NOT_ASSESSED,
            human_review=HumanReviewStatus.PENDING_REVIEW,
            coverage_scope=CoverageScope.RETRIEVAL_ONLY,
        )
        is EvidenceState.NOT_ASSESSED
    )


def test_automated_matching_is_not_entailment() -> None:
    """A verified quote still defaults to NOT_ASSESSED until something judges it."""
    record = SupportRecord(
        target_id="c1",
        channel=SupportChannel.CONCEPT_DEFINITION,
        state=EvidenceState.NOT_ASSESSED,
        candidate_spans=(VERIFIED_SPAN,),
    )
    assert record.candidate_spans[0].quote_verified is True
    assert record.semantic_assessment is SemanticAssessment.NOT_ASSESSED


# -- schema -----------------------------------------------------------------
def test_evidence_class_distinguishes_the_four_provenance_classes() -> None:
    assert _edge(inferred=False).evidence_class is EvidenceClass.SOURCE_EXPLICIT
    assert _edge(inferred=True).evidence_class is EvidenceClass.MODEL_INFERRED
    assert (
        _edge(inferred=True, review=HumanReviewStatus.REVIEWED_SUPPORTED).evidence_class
        is EvidenceClass.INDEPENDENTLY_REVIEWED_PEDAGOGICAL
    )
    assert (
        _edge(inferred=False, spans=(UNVERIFIED_SPAN,)).evidence_class
        is EvidenceClass.NO_ESTABLISHED_EVIDENCE
    )


def test_model_inferred_edge_is_never_validated_guidance() -> None:
    """Source support does not establish pedagogical prerequisite validity."""
    assert _edge(inferred=True).is_validated_guidance is False
    assert _edge(inferred=False).is_validated_guidance is True
    assert _edge(review=HumanReviewStatus.REVIEWED_SUPPORTED).is_validated_guidance is True


def test_validate_edge_detects_structural_faults() -> None:
    assert validate_edge(_edge()) == []

    assert any("self-loop" in problem for problem in validate_edge(_edge(source="a", target="a")))
    assert any(
        "single stored convention" in problem
        for problem in validate_edge(_edge(direction=RoleDirection.UNDIRECTED))
    )
    # is_inferred=True with an explicitly source-extracted method is incoherent.
    # The _edge helper derives method from `inferred`, so build this one directly.
    contradiction = validate_edge(
        EvidenceQualifiedEdge(
            edge_id="eC",
            source_concept_id="a",
            target_concept_id="b",
            relationship_type=RelationshipType.PREREQUISITE_OF,
            direction=RoleDirection.SOURCE_TO_TARGET,
            candidate_passage_ids=("p1",),
            supporting_spans=(VERIFIED_SPAN,),
            extraction_method=ProvenanceKind.SOURCE_EXPLICIT,
            is_inferred=True,
            corpus_snapshot_id=SNAPSHOT,
        )
    )
    assert any("contradiction" in problem for problem in contradiction)

    orphan_span = EvidenceSpan(passage_id="p9", source_id="s1", span_text="x", quote_verified=True)
    mixed = EvidenceQualifiedEdge(
        edge_id="e9",
        source_concept_id="a",
        target_concept_id="b",
        relationship_type=RelationshipType.PREREQUISITE_OF,
        direction=RoleDirection.SOURCE_TO_TARGET,
        candidate_passage_ids=("p1",),
        supporting_spans=(orphan_span,),
        extraction_method=ProvenanceKind.MODEL_INFERRED,
        is_inferred=True,
        corpus_snapshot_id=SNAPSHOT,
    )
    assert any("not listed in candidate_passage_ids" in problem for problem in validate_edge(mixed))


def test_downstream_is_inverted_explicitly_not_silently() -> None:
    record = {
        "relationship_id": "r1",
        "source_concept_id": "dependent",
        "target_concept_id": "prerequisite",
        "relationship_type": "downstream",
        "direction": "source_to_target",
        "extraction_method": "llm_inferred",
        "is_inferred": True,
        "evidence_candidates": [{"evidence_text": "quote", "evidence_span": "quote"}],
        "corpus_snapshot_id": SNAPSHOT,
    }
    edge = from_v5_record(record)
    assert edge.relationship_type is RelationshipType.PREREQUISITE_OF
    assert edge.source_concept_id == "prerequisite"
    assert edge.target_concept_id == "dependent"


def test_v5_round_trip_preserves_type_and_inference() -> None:
    edge = _edge(relationship_type=RelationshipType.PART_OF, inferred=True)
    rendered = to_v5_record(edge)
    assert rendered["relationship_type"] == "part_of"
    assert rendered["is_inferred"] is True
    assert rendered["extraction_method"] == "llm_inferred"
    restored = from_v5_record(rendered)
    assert restored.relationship_type is RelationshipType.PART_OF
    assert restored.is_inferred is True


# -- graph ------------------------------------------------------------------
def test_reverse_view_is_derived_and_does_not_add_edges() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [_edge(edge_id="e1", source="a", target="b")], known_concept_ids=["a", "b"]
    )
    view = graph.reverse_view()
    assert "b" in view
    assert view["b"][0].edge_id == "e1"
    assert graph.edges == tuple(sorted(graph.edges, key=lambda e: e.edge_id))
    assert len(graph.edges) == 1, "deriving a view must not create a mirrored edge"


def test_dependents_of_derives_navigation_without_duplicates() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [
            _edge(edge_id="e1", source="prereq", target="dep", inferred=True),
        ],
        known_concept_ids=["prereq", "dep"],
    )
    validated = graph.dependents_of("prereq")
    assert validated == (), "a model-inferred prerequisite is not validated guidance"
    candidates = graph.dependents_of("prereq", include_unvalidated=True)
    assert [edge.edge_id for edge in candidates] == ["e1"]


def test_traversal_is_bounded_and_deterministic() -> None:
    edges = [
        _edge(edge_id="e1", source="a", target="b"),
        _edge(edge_id="e2", source="b", target="c"),
        _edge(edge_id="e3", source="c", target="a"),
    ]
    graph = EvidenceQualifiedGraph.from_edges(edges, known_concept_ids=["a", "b", "c"])

    first = graph.traverse("a", max_depth=3)
    second = graph.traverse("a", max_depth=3)
    assert first == second, "traversal must be deterministic"

    shallow = graph.traverse("a", max_depth=1)
    assert all(len(path.steps) == 1 for path in shallow)
    assert graph.traverse("a", max_depth=0) == ()


def test_direction_inconsistency_is_detected_not_deleted() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [
            _edge(edge_id="e1", source="a", target="b", inferred=True),
            _edge(edge_id="e2", source="b", target="a", inferred=True),
        ],
        known_concept_ids=["a", "b"],
    )
    report = graph.integrity_report()
    assert len(report.direction_inconsistencies) == 1
    assert len(graph.edges) == 2, "both edges must survive detection"


def test_prerequisite_cycle_is_reported() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [
            _edge(edge_id="e1", source="a", target="b", inferred=True),
            _edge(edge_id="e2", source="b", target="a", inferred=True),
        ],
        known_concept_ids=["a", "b"],
    )
    cycles = graph.prerequisite_cycles()
    assert cycles, "a two-node prerequisite cycle must be found"
    assert set(cycles[0].concept_ids) == {"a", "b"}


def test_symmetric_types_are_not_direction_inconsistencies() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [
            _edge(
                edge_id="e1",
                source="a",
                target="b",
                relationship_type=RelationshipType.RELATED_TO,
                inferred=True,
            ),
            _edge(
                edge_id="e2",
                source="b",
                target="a",
                relationship_type=RelationshipType.RELATED_TO,
                inferred=True,
            ),
        ],
        known_concept_ids=["a", "b"],
    )
    assert graph.direction_inconsistencies() == ()


def test_dangling_endpoints_are_reported() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [_edge(edge_id="e1", source="a", target="ghost", inferred=True)],
        known_concept_ids=["a"],
    )
    dangling = graph.dangling_endpoints()
    assert dangling == (("ghost", "e1"),)
    assert not graph.integrity_report().is_clean


def test_clean_graph_reports_clean() -> None:
    graph = EvidenceQualifiedGraph.from_edges(
        [_edge(edge_id="e1", source="a", target="b")], known_concept_ids=["a", "b"]
    )
    assert graph.integrity_report().is_clean is True
