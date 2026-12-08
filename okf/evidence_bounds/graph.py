"""Evidence-qualified graph navigation (D14-N Workstream D, G2).

Navigates typed relationships while carrying each edge's evidence class, and
detects the integrity faults the brief calls out — direction inconsistencies,
dangling endpoints and prerequisite cycles — **without deleting anything**.

Two design commitments:

1. One stored direction only. Reverse navigation is a derived *view*
   (:meth:`EvidenceQualifiedGraph.reverse_view`), never a second stored edge.
   Creating mirrored edges is precisely how contradictory duplicates arise.
2. Nothing is silently dropped. An edge with no established evidence remains
   present and visible; it is merely excluded from authoritative guidance unless
   the caller explicitly asks for candidate exploration mode.

All iteration is sorted by ``edge_id`` so output ordering is stable across runs.
That matters because these results are written into evaluation fixtures.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from okf.evidence_bounds.schema import (
    ASYMMETRIC_TYPES,
    EvidenceClass,
    EvidenceQualifiedEdge,
    RelationshipType,
    validate_edge,
)

DEFAULT_NAVIGATION_LIMIT = 5
DEFAULT_MAX_DEPTH = 2
MAX_CYCLE_LENGTH = 8
MIN_CYCLE_LENGTH = 2

#: Relationship types that define a learning ordering and therefore must be acyclic.
ORDERING_TYPES: frozenset[RelationshipType] = frozenset({RelationshipType.PREREQUISITE_OF})


@dataclass(frozen=True)
class DirectionInconsistency:
    """Two edges stating the same asymmetric relationship in opposite directions."""

    relationship_type: RelationshipType
    forward_edge_id: str
    reverse_edge_id: str
    concept_a: str
    concept_b: str

    @property
    def description(self) -> str:
        return (
            f"{self.relationship_type}: {self.concept_a} -> {self.concept_b} "
            f"({self.forward_edge_id}) also present reversed ({self.reverse_edge_id})"
        )


@dataclass(frozen=True)
class PrerequisiteCycle:
    """A cycle among PREREQUISITE_OF edges. Reported, never auto-deleted."""

    concept_ids: tuple[str, ...]
    edge_ids: tuple[str, ...]

    @property
    def description(self) -> str:
        path = " -> ".join((*self.concept_ids, self.concept_ids[0]))
        return f"prerequisite cycle: {path}"


@dataclass(frozen=True)
class NavigationStep:
    """One hop taken during traversal, with the evidence it rests on."""

    edge_id: str
    from_concept_id: str
    to_concept_id: str
    relationship_type: RelationshipType
    evidence_class: EvidenceClass
    validated_guidance: bool


@dataclass(frozen=True)
class NavigationPath:
    """A bounded path from the start concept, with every hop's evidence attached."""

    steps: tuple[NavigationStep, ...]

    @property
    def end_concept_id(self) -> str:
        return self.steps[-1].to_concept_id if self.steps else ""

    @property
    def fully_supported(self) -> bool:
        """True when every hop is validated guidance, not merely plausible."""
        return all(step.validated_guidance for step in self.steps)


@dataclass(frozen=True)
class IntegrityReport:
    """Everything wrong with the graph, in one auditable object."""

    total_edges: int
    invalid_edges: tuple[tuple[str, tuple[str, ...]], ...] = ()
    self_loops: tuple[str, ...] = ()
    dangling_endpoints: tuple[tuple[str, str], ...] = ()
    direction_inconsistencies: tuple[DirectionInconsistency, ...] = ()
    prerequisite_cycles: tuple[PrerequisiteCycle, ...] = ()

    @property
    def is_clean(self) -> bool:
        return not (
            self.invalid_edges
            or self.self_loops
            or self.dangling_endpoints
            or self.direction_inconsistencies
            or self.prerequisite_cycles
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "total_edges": self.total_edges,
            "validator": {
                "invalid_edges": [
                    {"edge_id": edge_id, "problems": list(problems)}
                    for edge_id, problems in self.invalid_edges
                ],
                "self_loops": list(self.self_loops),
                "dangling_endpoints": [
                    {"concept_id": concept, "edge_id": edge_id}
                    for concept, edge_id in self.dangling_endpoints
                ],
                "direction_inconsistencies": [
                    item.description for item in self.direction_inconsistencies
                ],
                "prerequisite_cycles": [item.description for item in self.prerequisite_cycles],
                "is_clean": self.is_clean,
            },
        }


@dataclass(frozen=True)
class EvidenceQualifiedGraph:
    """An immutable set of typed edges plus derived, deterministic indexes."""

    edges: tuple[EvidenceQualifiedEdge, ...]
    known_concept_ids: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def from_edges(
        cls,
        edges: Iterable[EvidenceQualifiedEdge],
        known_concept_ids: Iterable[str] | None = None,
    ) -> EvidenceQualifiedGraph:
        """Build a graph, ordering edges by id for deterministic behaviour."""
        ordered = tuple(sorted(edges, key=lambda edge: edge.edge_id))
        if known_concept_ids is None:
            concepts = {
                endpoint
                for edge in ordered
                for endpoint in (edge.source_concept_id, edge.target_concept_id)
            }
        else:
            concepts = set(known_concept_ids)
        return cls(edges=ordered, known_concept_ids=frozenset(concepts))

    # -- navigation ---------------------------------------------------------
    def outgoing(
        self,
        concept_id: str,
        *,
        types: Sequence[RelationshipType] | None = None,
        include_unvalidated: bool = False,
        limit: int = DEFAULT_NAVIGATION_LIMIT,
    ) -> tuple[EvidenceQualifiedEdge, ...]:
        """Edges leaving ``concept_id`` in the stored direction.

        ``include_unvalidated=False`` restricts to validated guidance. Set it True
        for candidate exploration mode, where unverified relationships stay
        visible but must be labelled as candidates by the caller.
        """
        wanted = set(types) if types is not None else None
        selected = [
            edge
            for edge in self.edges
            if edge.source_concept_id == concept_id
            and (wanted is None or edge.relationship_type in wanted)
            and (include_unvalidated or edge.is_validated_guidance)
        ]
        return tuple(selected[:limit])

    def reverse_view(self) -> Mapping[str, tuple[EvidenceQualifiedEdge, ...]]:
        """Derived index of edges keyed by their *target*.

        This is a view, not storage. It provides "which concepts point at X"
        without creating mirrored edges.
        """
        index: dict[str, list[EvidenceQualifiedEdge]] = {}
        for edge in self.edges:
            index.setdefault(edge.target_concept_id, []).append(edge)
        return {concept: tuple(items) for concept, items in sorted(index.items())}

    def prerequisites_of(
        self,
        concept_id: str,
        *,
        include_unvalidated: bool = False,
        limit: int = DEFAULT_NAVIGATION_LIMIT,
    ) -> tuple[EvidenceQualifiedEdge, ...]:
        """What must be learned before ``concept_id``: edges whose target it is.

        Served from :meth:`reverse_view`, so no mirrored edge is ever stored.
        """
        view = self.reverse_view()
        candidates = view.get(concept_id, ())
        selected = [
            edge
            for edge in candidates
            if edge.relationship_type in ORDERING_TYPES
            and (include_unvalidated or edge.is_validated_guidance)
        ]
        return tuple(selected[:limit])

    def dependents_of(
        self,
        concept_id: str,
        *,
        include_unvalidated: bool = False,
        limit: int = DEFAULT_NAVIGATION_LIMIT,
    ) -> tuple[EvidenceQualifiedEdge, ...]:
        """What ``concept_id`` unlocks: ordering edges whose source it is.

        Walks the stored direction directly. This is the mirror of
        :meth:`prerequisites_of`; keeping them as two queries over one edge set is
        what prevents contradictory duplicates.
        """
        return tuple(
            self.outgoing(
                concept_id,
                types=sorted(ORDERING_TYPES),
                include_unvalidated=include_unvalidated,
                limit=limit,
            )
        )

    def traverse(
        self,
        start_concept_id: str,
        *,
        types: Sequence[RelationshipType] | None = None,
        max_depth: int = DEFAULT_MAX_DEPTH,
        include_unvalidated: bool = False,
        limit: int = DEFAULT_NAVIGATION_LIMIT,
    ) -> tuple[NavigationPath, ...]:
        """Bounded depth-first traversal returning at most ``limit`` paths.

        Cycles are tolerated (depth bounds them) but never followed twice along
        one path, so a cyclic graph cannot produce unbounded output.
        """
        if max_depth < 1:
            return ()

        ordering = list(types) if types is not None else None
        results: list[NavigationPath] = []

        def walk(current: str, steps: tuple[NavigationStep, ...], visited: frozenset[str]) -> None:
            if len(results) >= limit or len(steps) >= max_depth:
                return
            for edge in self.outgoing(
                current,
                types=ordering,
                include_unvalidated=include_unvalidated,
                limit=limit,
            ):
                if edge.target_concept_id in visited:
                    continue
                step = NavigationStep(
                    edge_id=edge.edge_id,
                    from_concept_id=edge.source_concept_id,
                    to_concept_id=edge.target_concept_id,
                    relationship_type=edge.relationship_type,
                    evidence_class=edge.evidence_class,
                    validated_guidance=edge.is_validated_guidance,
                )
                extended = (*steps, step)
                results.append(NavigationPath(steps=extended))
                if len(results) >= limit:
                    return
                walk(edge.target_concept_id, extended, visited | {edge.target_concept_id})

        walk(start_concept_id, (), frozenset({start_concept_id}))
        return tuple(results)

    # -- integrity ----------------------------------------------------------
    def dangling_endpoints(self) -> tuple[tuple[str, str], ...]:
        """(concept_id, edge_id) pairs referencing a concept the graph does not know."""
        problems: list[tuple[str, str]] = []
        for edge in self.edges:
            for endpoint in (edge.source_concept_id, edge.target_concept_id):
                if endpoint not in self.known_concept_ids:
                    problems.append((endpoint, edge.edge_id))
        return tuple(problems)

    def direction_inconsistencies(self) -> tuple[DirectionInconsistency, ...]:
        """Detect the same asymmetric relationship asserted in both directions."""
        by_pair: dict[tuple[str, str, RelationshipType], list[EvidenceQualifiedEdge]] = {}
        for edge in self.edges:
            if edge.relationship_type not in ASYMMETRIC_TYPES:
                continue
            key = (edge.source_concept_id, edge.target_concept_id, edge.relationship_type)
            by_pair.setdefault(key, []).append(edge)

        found: list[DirectionInconsistency] = []
        seen: set[tuple[str, str]] = set()
        for (source, target, rel_type), edges in by_pair.items():
            mirror = by_pair.get((target, source, rel_type))
            if not mirror:
                continue
            signature = tuple(sorted({source, target}))
            if signature in seen:
                continue
            seen.add(signature)
            found.append(
                DirectionInconsistency(
                    relationship_type=rel_type,
                    forward_edge_id=edges[0].edge_id,
                    reverse_edge_id=mirror[0].edge_id,
                    concept_a=source,
                    concept_b=target,
                )
            )
        return tuple(sorted(found, key=lambda item: item.forward_edge_id))

    def prerequisite_cycles(self) -> tuple[PrerequisiteCycle, ...]:
        """Find cycles among ordering edges up to ``MAX_CYCLE_LENGTH``.

        Reports them for human resolution. Deliberately does not remove edges:
        an uncertain cycle may be a modelling error in one edge or a genuine
        disagreement between two sources.
        """
        adjacency: dict[str, list[EvidenceQualifiedEdge]] = {}
        for edge in self.edges:
            if edge.relationship_type in ORDERING_TYPES:
                adjacency.setdefault(edge.source_concept_id, []).append(edge)

        found: list[PrerequisiteCycle] = []
        signatures: set[tuple[str, ...]] = set()

        def walk(start: str, current: str, path: list[str], edge_ids: list[str]) -> None:
            if len(path) > MAX_CYCLE_LENGTH:
                return
            for edge in adjacency.get(current, ()):
                nxt = edge.target_concept_id
                if nxt == start and len(path) >= MIN_CYCLE_LENGTH:
                    cycle_edges = (*edge_ids, edge.edge_id)
                    signature = tuple(sorted(cycle_edges))
                    if signature not in signatures:
                        signatures.add(signature)
                        found.append(
                            PrerequisiteCycle(
                                concept_ids=tuple(path),
                                edge_ids=cycle_edges,
                            )
                        )
                    continue
                if nxt in path:
                    continue
                walk(start, nxt, [*path, nxt], [*edge_ids, edge.edge_id])

        for concept in sorted(adjacency):
            walk(concept, concept, [concept], [])

        return tuple(sorted(found, key=lambda item: item.edge_ids))

    def integrity_report(self) -> IntegrityReport:
        """Collect every structural fault. Never mutates the graph."""
        invalid: list[tuple[str, tuple[str, ...]]] = []
        for edge in self.edges:
            problems = validate_edge(edge)
            if problems:
                invalid.append((edge.edge_id, tuple(problems)))

        self_loops = tuple(
            edge.edge_id for edge in self.edges if edge.source_concept_id == edge.target_concept_id
        )

        return IntegrityReport(
            total_edges=len(self.edges),
            invalid_edges=tuple(invalid),
            self_loops=self_loops,
            dangling_endpoints=self.dangling_endpoints(),
            direction_inconsistencies=self.direction_inconsistencies(),
            prerequisite_cycles=self.prerequisite_cycles(),
        )
