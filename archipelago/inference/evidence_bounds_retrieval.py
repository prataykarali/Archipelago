"""Configurable retrieval modes with optional evidence-qualified graph assistance.

D14-N Workstream F (G4).

This module is the *application* side of the feature. It imports ``okf`` (legal:
``archipelago -> okf``) and reuses the existing retrieval primitives from
``archipelago.eval.retrieval_baselines`` — BM25, dense, and reciprocal rank
fusion. Nothing is reimplemented.

Two claims this module refuses to make:

*   **Feature hashing is not neural dense retrieval.** :class:`DenseRetriever` is
    only used when a real encoder is supplied. If none is supplied the dense modes
    raise rather than silently degrading to a lexical surrogate.
*   **Graph expansion is not automatically helpful.** Direct factual queries do
    not trigger traversal; only relationship-oriented queries may, and then only
    within a bounded radius.

Every call records the full decision trail required for an auditable comparison:
mode, concept candidates, passage candidates, traversal decisions, context budget,
evidence rejection reasons, the answerability decision, and latency.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
import time
from typing import Any

from archipelago.eval.retrieval_baselines import (
    DEFAULT_BM25_B,
    DEFAULT_BM25_K1,
    DEFAULT_RRF_K,
    BM25Retriever,
    Passage,
    rrf_fuse,
)
from okf.evidence_bounds.graph import DEFAULT_MAX_DEPTH, EvidenceQualifiedGraph
from okf.evidence_bounds.policy import AnswerabilityDecision, PolicyOutcome, decide
from okf.evidence_bounds.schema import RelationshipType
from okf.evidence_bounds.states import ConceptSupport, QuerySupport

DEFAULT_TOP_K = 10
DEFAULT_GRAPH_RADIUS = 1
NS_PER_MS = 1_000_000


class RetrievalMode(StrEnum):
    """The five configurable modes. Ordered by increasing assistance."""

    BM25 = "bm25"
    DENSE = "dense"
    BM25_DENSE_RRF = "bm25_dense_rrf"
    HYBRID_GRAPH = "hybrid_graph"
    HYBRID_EVIDENCE_QUALIFIED = "hybrid_evidence_qualified"


#: Modes that require a genuine neural encoder.
DENSE_MODES: frozenset[RetrievalMode] = frozenset(
    {
        RetrievalMode.DENSE,
        RetrievalMode.BM25_DENSE_RRF,
        RetrievalMode.HYBRID_GRAPH,
        RetrievalMode.HYBRID_EVIDENCE_QUALIFIED,
    }
)

#: Modes that may expand through the concept graph.
GRAPH_MODES: frozenset[RetrievalMode] = frozenset(
    {RetrievalMode.HYBRID_GRAPH, RetrievalMode.HYBRID_EVIDENCE_QUALIFIED}
)

RELATIONSHIP_QUERY_MARKERS: tuple[str, ...] = (
    "prerequisite",
    "before",
    "leads to",
    "depends on",
    "related",
    "unlocks",
    "contrast",
)

CANONICAL_RELATION_TYPES: tuple[RelationshipType, ...] = (
    RelationshipType.PREREQUISITE_OF,
    RelationshipType.RELATED_TO,
)


class DenseEncoderRequired(RuntimeError):
    """Raised when a dense mode is requested without a real encoder."""


@dataclass(frozen=True)
class QueryFeatures:
    """Cheap, deterministic query classification used to decide graph expansion."""

    query_text: str
    is_relationship_oriented: bool
    matched_markers: tuple[str, ...] = ()


@dataclass(frozen=True)
class GraphTraversalDecision:
    """One traversal decision, including the refusal to traverse."""

    expanded: bool
    reason: str
    radius: int = 0
    visited_concepts: tuple[str, ...] = ()


@dataclass(frozen=True)
class RetrievalDecision:
    """The audit record for a single retrieval call."""

    mode: RetrievalMode
    query_text: str
    canonical_concept_candidates: tuple[str, ...] = ()
    passage_candidates: tuple[str, ...] = ()
    traversal: GraphTraversalDecision = GraphTraversalDecision(
        expanded=False, reason="not evaluated"
    )
    context_token_budget: int = 0
    evidence_rejection_reasons: tuple[str, ...] = ()
    answerability: AnswerabilityDecision = AnswerabilityDecision.ABSTAIN
    latency_ms: float = 0.0
    notes: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": str(self.mode),
            "query_text": self.query_text,
            "canonical_concept_candidates": list(self.canonical_concept_candidates),
            "passage_candidates": list(self.passage_candidates),
            "graph_traversal": {
                "expanded": self.traversal.expanded,
                "reason": self.traversal.reason,
                "radius": self.traversal.radius,
                "visited_concepts": list(self.traversal.visited_concepts),
            },
            "context_token_budget": self.context_token_budget,
            "evidence_rejection_reasons": list(self.evidence_rejection_reasons),
            "answerability": str(self.answerability),
            "latency_ms": self.latency_ms,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class RetrievalResult:
    """Ranked passages plus the decision that produced them."""

    decision: RetrievalDecision
    ranked: tuple[tuple[str, float], ...] = ()


def classify_query(query_text: str) -> QueryFeatures:
    """Detect relationship-oriented phrasing without calling a model."""
    lowered = query_text.casefold()
    matched = tuple(marker for marker in RELATIONSHIP_QUERY_MARKERS if marker in lowered)
    return QueryFeatures(
        query_text=query_text,
        is_relationship_oriented=bool(matched),
        matched_markers=matched,
    )


def decide_traversal(
    features: QueryFeatures,
    mode: RetrievalMode,
    *,
    radius: int = DEFAULT_GRAPH_RADIUS,
) -> GraphTraversalDecision:
    """Decide whether to expand the graph, and justify the answer either way."""
    if mode not in GRAPH_MODES:
        return GraphTraversalDecision(
            expanded=False, reason=f"mode {mode} does not use graph assistance"
        )
    if not features.is_relationship_oriented:
        return GraphTraversalDecision(
            expanded=False,
            reason="direct factual query; graph expansion would add context without need",
        )
    return GraphTraversalDecision(
        expanded=True,
        reason=f"relationship-oriented query ({', '.join(features.matched_markers)}); "
        f"bounded traversal radius {radius}",
        radius=radius,
    )


def expand_graph(
    graph: EvidenceQualifiedGraph | None,
    concept_ids: Sequence[str],
    traversal: GraphTraversalDecision,
    *,
    include_unvalidated: bool = False,
) -> tuple[str, ...]:
    """Collect neighbour concept ids along validated ordering edges."""
    if graph is None or not traversal.expanded:
        return ()
    visited: set[str] = set()
    for concept_id in concept_ids:
        for edge in graph.outgoing(
            concept_id,
            types=CANONICAL_RELATION_TYPES,
            include_unvalidated=include_unvalidated,
        ):
            visited.add(edge.target_concept_id)
        if traversal.radius > DEFAULT_GRAPH_RADIUS:
            for path in graph.traverse(
                concept_id,
                types=CANONICAL_RELATION_TYPES,
                max_depth=min(traversal.radius, DEFAULT_MAX_DEPTH),
                include_unvalidated=include_unvalidated,
            ):
                visited.add(path.end_concept_id)
    return tuple(sorted(visited))


def retrieve(
    *,
    mode: RetrievalMode,
    query_text: str,
    passages: Sequence[Passage],
    top_k: int = DEFAULT_TOP_K,
    encoder: Callable[[Sequence[str]], Sequence[Sequence[float]]] | None = None,
    graph: EvidenceQualifiedGraph | None = None,
    query_support: QuerySupport | None = None,
    concept_support: Sequence[ConceptSupport] = (),
) -> RetrievalResult:
    """Run one retrieval mode and return the ranking with its audit record.

    ``encoder`` must be a genuine neural encoder. Passing a lexical surrogate is
    what this module exists to prevent.
    """
    if mode in DENSE_MODES and encoder is None:
        raise DenseEncoderRequired(
            f"mode {mode} requires a genuine neural encoder; a lexical surrogate is "
            "not neural dense retrieval."
        )

    started = time.perf_counter()
    features = classify_query(query_text)
    notes: list[str] = []

    bm25 = BM25Retriever(passages, k1=DEFAULT_BM25_K1, b=DEFAULT_BM25_B)
    bm25_ranked = bm25.search(query_text, top_k=top_k)

    if mode is RetrievalMode.BM25:
        ranked = bm25_ranked
    else:
        from archipelago.eval.retrieval_baselines import DenseRetriever

        dense = DenseRetriever(passages, encoder=encoder, local_files_only=True)
        dense_ranked = dense.search(query_text, top_k=top_k)
        if mode is RetrievalMode.DENSE:
            ranked = dense_ranked
        else:
            ranked = rrf_fuse([bm25_ranked, dense_ranked], k=DEFAULT_RRF_K, top_k=top_k)

    traversal = decide_traversal(features, mode)
    concepts = tuple(support.concept_id for support in concept_support)
    neighbours = expand_graph(graph, concepts, traversal)
    if traversal.expanded and not neighbours:
        notes.append("traversal requested but no validated neighbour was available")

    rejection: list[str] = []
    answerability = AnswerabilityDecision.ABSTAIN
    if query_support is not None:
        outcome: PolicyOutcome = decide(
            query_support=query_support,
            concept_support=concept_support,
            graph=graph,
        )
        answerability = outcome.decision
        if not outcome.supported_claims and outcome.decision is not AnswerabilityDecision.ANSWER:
            rejection.append(outcome.abstention_reason or "no supported claim")
    else:
        rejection.append("no query-level evidence supplied; answerability not assessed")

    latency_ms = (time.perf_counter() - started) * 1000
    decision = RetrievalDecision(
        mode=mode,
        query_text=query_text,
        canonical_concept_candidates=concepts,
        passage_candidates=tuple(passage_id for passage_id, _ in ranked),
        traversal=GraphTraversalDecision(
            expanded=traversal.expanded,
            reason=traversal.reason,
            radius=traversal.radius,
            visited_concepts=neighbours,
        ),
        context_token_budget=_budget(passages, ranked),
        evidence_rejection_reasons=tuple(rejection),
        answerability=answerability,
        latency_ms=round(latency_ms, 3),
        notes=tuple(notes),
    )
    return RetrievalResult(decision=decision, ranked=tuple(ranked))


def _budget(passages: Sequence[Passage], ranked: Sequence[tuple[str, float]]) -> int:
    """Estimate the context tokens the selected passages would consume."""
    by_id = {passage.passage_id: passage for passage in passages}
    total_chars = sum(len(by_id[pid].text) for pid, _ in ranked if pid in by_id)
    return total_chars // 4
