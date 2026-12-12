"""Day 5 negative controls: hop count comes from the question, evidence from the corpus (§9).

None of these tests need a live graph, a network call or a provider. They assert the two
epistemic rules directly:

1. A hop is only "verified" when corpus evidence backs it. A stored graph edge alone is
   never proof of a scientific relationship.
2. The number of hops is a property of the question, not of how many documents or edges
   happened to be retrieved.
"""

from __future__ import annotations

from engine.multi_hop import (
    find_directed_and_undirected_path,
    required_hops_for_query,
    verify_path_evidence,
)


class FakeGraph:
    """Minimal graph shape: out/inn adjacency, nodes with sources, label()."""

    def __init__(self) -> None:
        self.out: dict[str, list[tuple[str, str]]] = {}
        self.inn: dict[str, list[tuple[str, str]]] = {}
        self.nodes: dict[str, dict[str, object]] = {}

    def label(self, node_id: str) -> str:
        return str((self.nodes.get(node_id) or {}).get("label") or node_id)

    def add_node(self, node_id: str, doc_ids: list[str]) -> None:
        self.nodes[node_id] = {
            "label": node_id.upper(),
            "sources": [{"doc_id": doc} for doc in doc_ids],
        }

    def add_edge(self, source: str, target: str, relation: str) -> None:
        self.out.setdefault(source, []).append((relation, target))
        self.inn.setdefault(target, []).append((relation, source))


def _chain_graph() -> FakeGraph:
    """a -> b -> c, where the whole chain is carried by ONE paper."""
    graph = FakeGraph()
    graph.add_node("a", ["paper_one.pdf"])
    graph.add_node("b", ["paper_one.pdf"])
    graph.add_node("c", ["paper_one.pdf"])
    graph.add_edge("a", "b", "REQUIRES")
    graph.add_edge("b", "c", "REQUIRES")
    return graph


def test_single_hop_with_many_citations_stays_one_hop() -> None:
    """Five citations must not become five hops."""
    graph = FakeGraph()
    for node in ("a", "b"):
        graph.add_node(node, ["p1.pdf", "p2.pdf", "p3.pdf", "p4.pdf", "p5.pdf"])
    graph.add_edge("a", "b", "RELATED")

    path = find_directed_and_undirected_path(graph, "a", "b", max_hops=3)
    assert path.is_connected
    assert len(path.hops) == 1, "a one-hop question must report exactly one hop"


def test_one_paper_can_carry_a_two_hop_chain() -> None:
    """A multi-hop answer may be evidenced by a single document."""
    graph = _chain_graph()
    path = find_directed_and_undirected_path(graph, "a", "c", max_hops=3)
    assert path.is_connected
    assert len(path.hops) == 2, "the question required two hops regardless of citation count"

    hops = verify_path_evidence(graph, path.hops)
    assert len(hops) == 2
    assert all(hop["edge_verified"] for hop in hops)
    assert all(hop["doc_ids"] == ["paper_one.pdf"] for hop in hops)


def test_reversed_edge_is_reported_as_reverse_not_forward_support() -> None:
    """A prerequisite traversed backwards must not read as forward support."""
    graph = FakeGraph()
    graph.add_node("advanced", ["p.pdf"])
    graph.add_node("prereq", ["p.pdf"])
    graph.add_edge("prereq", "advanced", "UNLOCKS")

    forward = find_directed_and_undirected_path(graph, "prereq", "advanced", max_hops=2)
    backward = find_directed_and_undirected_path(graph, "advanced", "prereq", max_hops=2)

    assert forward.hops[0].is_reverse is False
    assert backward.hops[0].is_reverse is True, "traversing a directed edge backwards must be tagged"

    forward_hops = verify_path_evidence(graph, forward.hops)
    backward_hops = verify_path_evidence(graph, backward.hops)
    assert forward_hops[0]["is_reverse"] is False
    assert backward_hops[0]["is_reverse"] is True


def test_edge_without_corpus_evidence_is_unverified() -> None:
    """A stored edge with no source documents is a graph claim, not established fact."""
    graph = FakeGraph()
    graph.add_node("orphan_a", [])
    graph.add_node("orphan_b", [])
    graph.add_edge("orphan_a", "orphan_b", "RELATED")

    path = find_directed_and_undirected_path(graph, "orphan_a", "orphan_b", max_hops=2)
    hops = verify_path_evidence(graph, path.hops)

    assert len(hops) == 1
    assert hops[0]["edge_verified"] is False
    assert hops[0]["evidence_status"] == "graph_edge_unverified"
    assert hops[0]["doc_ids"] == []


def test_per_endpoint_rule_verifies_a_hop_from_either_endpoint() -> None:
    """Documented RULE: a hop is verified when EITHER endpoint carries sources.

    This is weaker than edge-level verification: b's documents do not prove the
    b->c relation. The status name reflects that, and edge-level proof is an open item.
    """
    graph = FakeGraph()
    graph.add_node("a", ["p1.pdf"])
    graph.add_node("b", ["p1.pdf"])
    graph.add_node("c", [])  # no source records
    graph.add_edge("a", "b", "REQUIRES")
    graph.add_edge("b", "c", "RELATED")

    path = find_directed_and_undirected_path(graph, "a", "c", max_hops=3)
    hops = verify_path_evidence(graph, path.hops)

    assert len(hops) == 2
    assert hops[0]["edge_verified"] is True
    assert hops[1]["edge_verified"] is True, (
        "hop b->c is supported by b's source records; verification is per-endpoint"
    )


# ── question-derived hop depth (§9 critical distinction) ────────────────────

def test_definition_question_needs_one_hop() -> None:
    assert required_hops_for_query("What is LoRA?") == 1
    assert required_hops_for_query("Define a B+ tree") == 1


def test_relationship_question_needs_two_hops() -> None:
    assert required_hops_for_query("How are knowledge graphs related to RAG?") == 2
    assert required_hops_for_query("How does attention contribute to long-range modelling?") == 2


def test_comparison_question_needs_two_hops() -> None:
    assert required_hops_for_query("Compare RNNs, LSTMs and Transformers") == 2
    assert required_hops_for_query("What should I understand before learning diffusion models?") == 2


def test_hop_depth_is_independent_of_retrieval_volume() -> None:
    """The number of documents/citations must never change the required hop count."""
    graph = FakeGraph()
    for node in ("a", "b"):
        graph.add_node(node, ["p1.pdf", "p2.pdf", "p3.pdf", "p4.pdf", "p5.pdf"])
    graph.add_edge("a", "b", "RELATED")

    path = find_directed_and_undirected_path(graph, "a", "b", max_hops=3)
    hops = verify_path_evidence(graph, path.hops)

    assert required_hops_for_query("What is a B+ tree?") == 1
    assert len(path.hops) == 1
    assert len(hops[0]["doc_ids"]) == 5, "five sources still support exactly one hop"
