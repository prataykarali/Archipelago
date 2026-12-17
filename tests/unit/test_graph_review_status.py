"""F1 regression: the graph loader reads ``review_status`` and reports it honestly.

The loader must never count an unreviewed edge as accepted. Non-accepted edges
stay loadable as structure (traversal of the diagnostic fixture graph is
unchanged) but land in the pending-review ledger.
"""

from __future__ import annotations

import json
from pathlib import Path

from engine.graph import ACCEPTED_EDGE_REVIEW_STATUSES, LibraryGraph


def _write_graph(tmp_path: Path, edges: list[dict]) -> LibraryGraph:
    graph_path = tmp_path / "review_ledger_graph.json"
    graph_path.write_text(
        json.dumps(
            {
                "nodes": [
                    {"id": "concept_a", "label": "Concept A", "summary": "A."},
                    {"id": "concept_b", "label": "Concept B", "summary": "B."},
                    {"id": "concept_c", "label": "Concept C", "summary": "C."},
                    {"id": "concept_d", "label": "Concept D", "summary": "D."},
                ],
                "edges": edges,
            }
        ),
        encoding="utf-8",
    )
    return LibraryGraph(graph_path)


def test_accepted_edges_are_counted_as_accepted(tmp_path: Path) -> None:
    graph = _write_graph(
        tmp_path,
        [
            {
                "from_id": "concept_a",
                "to_id": "concept_b",
                "edge_type": "REQUIRES",
                "review_status": "ACCEPTED",
            }
        ],
    )
    assert graph.edge_review_counts["accepted"] == 1
    assert graph.edge_review_counts["pending"] == 0
    assert graph.edge_review_counts["quarantined"] == 0


def test_pending_and_missing_review_status_fail_closed_to_pending(tmp_path: Path) -> None:
    graph = _write_graph(
        tmp_path,
        [
            {
                "from_id": "concept_a",
                "to_id": "concept_b",
                "edge_type": "REQUIRES",
                "review_status": "PENDING_REVIEW",
            },
            {"from_id": "concept_b", "to_id": "concept_c", "edge_type": "RELATED"},
        ],
    )
    assert graph.edge_review_counts["accepted"] == 0
    assert graph.edge_review_counts["pending"] == 2
    assert graph.pending_review_edges == 2
    # Non-accepted edges remain loadable as structure.
    assert "concept_b" in graph.prereqs("concept_a", 1)
    assert ("concept_a", "concept_b", "REQUIRES") in graph.edge_records


def test_quarantined_edges_are_counted_not_accepted(tmp_path: Path) -> None:
    # A contradictory directional pair is quarantined by the semantic checks.
    graph = _write_graph(
        tmp_path,
        [
            {"from_id": "concept_a", "to_id": "concept_b", "edge_type": "REQUIRES"},
            {"from_id": "concept_a", "to_id": "concept_b", "edge_type": "UNLOCKS"},
        ],
    )
    assert len(graph.quarantined_edges) == 2
    assert graph.edge_review_counts["quarantined"] == 2
    assert graph.edge_review_counts["accepted"] == 0
    assert graph.edge_review_counts["pending"] == 0


def test_fixture_review_status_is_read_not_ignored(tmp_path: Path) -> None:
    """The loader must distinguish review statuses, not treat them as uniform."""
    assert ACCEPTED_EDGE_REVIEW_STATUSES
    graph = _write_graph(
        tmp_path,
        [
            {
                "from_id": "concept_a",
                "to_id": "concept_b",
                "edge_type": "REQUIRES",
                "review_status": "ACCEPTED",
            },
            {
                "from_id": "concept_c",
                "to_id": "concept_d",
                "edge_type": "REQUIRES",
                "review_status": "PENDING_REVIEW",
            },
        ],
    )
    assert graph.edge_review_counts == {"accepted": 1, "pending": 1, "quarantined": 0}
    # The ledger partitions every considered edge exactly once.
    assert (
        graph.edge_review_counts["accepted"]
        + graph.edge_review_counts["pending"]
        + graph.edge_review_counts["quarantined"]
        == 2
    )
