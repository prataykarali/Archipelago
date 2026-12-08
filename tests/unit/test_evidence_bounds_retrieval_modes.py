"""Unit tests for configurable retrieval modes (D14-N Workstream F).

Verifies the two behaviours the brief is most explicit about:

*   feature hashing must never be passed off as neural dense retrieval, so a dense
    mode without a genuine encoder must fail rather than degrade;
*   direct factual queries must not trigger graph expansion, while
    relationship-oriented queries may, within a bounded radius.
"""

from __future__ import annotations

import pytest

from archipelago.eval.retrieval_baselines import Passage
from archipelago.inference.evidence_bounds_retrieval import (
    DenseEncoderRequired,
    RetrievalMode,
    classify_query,
    decide_traversal,
    retrieve,
)
from okf.evidence_bounds.fixtures import fixed_graph
from okf.evidence_bounds.states import ConceptSupport

pytestmark = pytest.mark.unit


def _passages() -> list[Passage]:
    return [
        Passage(
            passage_id="pass_os_02",
            doc_id="doc_os",
            chunk_id="c2",
            page_number=2,
            section_title="Memory",
            text=(
                "Virtual memory divides the address space into pages. A page table maps "
                "virtual pages to physical frames. If a referenced page is not resident, "
                "a page fault occurs."
            ),
            content_sha256="hash-os-02",
        ),
        Passage(
            passage_id="pass_algo_01",
            doc_id="doc_algo",
            chunk_id="c9",
            page_number=9,
            section_title="Sorting",
            text="Merge sort recursively divides the input array and merges the sorted halves.",
            content_sha256="hash-algo-01",
        ),
    ]


def _concept_support() -> tuple[ConceptSupport, ...]:
    # The graph traversal path only needs concept identity, not evidence records.
    return ()


def test_dense_mode_without_encoder_raises() -> None:
    """A lexical surrogate is not neural dense retrieval."""
    with pytest.raises(DenseEncoderRequired):
        retrieve(
            mode=RetrievalMode.DENSE,
            query_text="why does a page fault occur",
            passages=_passages(),
            encoder=None,
        )


@pytest.mark.parametrize(
    "mode",
    [
        RetrievalMode.BM25_DENSE_RRF,
        RetrievalMode.HYBRID_GRAPH,
        RetrievalMode.HYBRID_EVIDENCE_QUALIFIED,
    ],
)
def test_every_dense_dependent_mode_requires_an_encoder(mode: RetrievalMode) -> None:
    with pytest.raises(DenseEncoderRequired):
        retrieve(mode=mode, query_text="page fault", passages=_passages(), encoder=None)


def test_bm25_mode_ranks_and_records_decisions() -> None:
    result = retrieve(
        mode=RetrievalMode.BM25,
        query_text="page table maps virtual pages to physical frames",
        passages=_passages(),
    )
    assert result.ranked, "BM25 must return candidates"
    assert result.ranked[0][0] == "pass_os_02", "the matching passage should rank first"

    decision = result.decision
    assert decision.mode is RetrievalMode.BM25
    assert decision.passage_candidates
    assert decision.context_token_budget > 0
    assert decision.latency_ms >= 0.0


def test_decision_record_contains_every_required_field() -> None:
    result = retrieve(mode=RetrievalMode.BM25, query_text="page fault", passages=_passages())
    rendered = result.decision.to_dict()
    for key in (
        "mode",
        "canonical_concept_candidates",
        "passage_candidates",
        "graph_traversal",
        "context_token_budget",
        "evidence_rejection_reasons",
        "answerability",
        "latency_ms",
    ):
        assert key in rendered, f"audit record is missing {key}"
    assert rendered["graph_traversal"]["expanded"] is False


def test_relationship_markers_are_detected() -> None:
    factual = classify_query("what is a page fault")
    relational = classify_query("what is a prerequisite of paging")
    assert factual.is_relationship_oriented is False
    assert relational.is_relationship_oriented is True
    assert "prerequisite" in relational.matched_markers


def test_direct_factual_query_does_not_expand_graph() -> None:
    traversal = decide_traversal(
        classify_query("what is a page fault"), RetrievalMode.HYBRID_EVIDENCE_QUALIFIED
    )
    assert traversal.expanded is False
    assert "direct factual" in traversal.reason


def test_non_graph_mode_never_expands() -> None:
    traversal = decide_traversal(
        classify_query("what is a prerequisite of paging"), RetrievalMode.BM25_DENSE_RRF
    )
    assert traversal.expanded is False
    assert "does not use graph assistance" in traversal.reason


def test_relationship_query_expands_within_bounded_radius() -> None:
    result = retrieve(
        mode=RetrievalMode.BM25,
        query_text="what is a prerequisite of a context switch",
        passages=_passages(),
        graph=fixed_graph(),
        concept_support=_concept_support(),
    )
    # BM25 mode itself never expands; expansion is asserted through decide_traversal.
    traversal = decide_traversal(
        classify_query("what is a prerequisite of a context switch"),
        RetrievalMode.HYBRID_GRAPH,
        radius=1,
    )
    from archipelago.inference.evidence_bounds_retrieval import expand_graph

    neighbours = expand_graph(fixed_graph(), ["c_process_control_block"], traversal)
    assert traversal.expanded is True
    assert "c_context_switch" in neighbours
    assert result.decision.traversal.expanded is False


def test_expansion_is_skipped_when_no_graph_is_supplied() -> None:
    from archipelago.inference.evidence_bounds_retrieval import expand_graph

    traversal = decide_traversal(
        classify_query("what is a prerequisite of paging"), RetrievalMode.HYBRID_GRAPH
    )
    assert expand_graph(None, ["c_x"], traversal) == ()
