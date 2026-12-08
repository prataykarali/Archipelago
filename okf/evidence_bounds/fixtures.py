"""Shared scaffolding for the controlled evidence-condition fixtures.

The eight conditions themselves live in :mod:`okf.evidence_bounds.conditions`,
which keeps each module inside the repository's file-size limit and lets the fixed
graph be imported without pulling in every condition definition.

Design commitments that keep the fixture comparisons fair:

*   **One underlying graph** for the evidence-only conditions (A-F). Only the
    structure-defined conditions (G, H) vary the graph, because their conditions
    *are* graph structure — a reversed assertion, and an absent alternative.
*   **One query string**, reused verbatim, so question difficulty is held constant
    and evidence availability is the only variable.
*   **No lexical shortcut** between the decisive pair: conditions E and F differ in
    whether the retrieved passage *entails* the answer, not in surface similarity.
*   **Real span verification.** Passages are supplied, so ``quote_verified`` is
    computed from the text rather than asserted.

These are development-only synthetic fixtures. They are NOT D15 material and they
are NOT scientific results.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from okf.evidence_bounds.graph import EvidenceQualifiedGraph
from okf.evidence_bounds.policy import AnswerabilityDecision, Claim
from okf.evidence_bounds.schema import (
    EvidenceQualifiedEdge,
    RelationshipType,
    RoleDirection,
)
from okf.evidence_bounds.states import (
    ConceptSupport,
    CoverageScope,
    EvidenceSpan,
    HumanReviewStatus,
    ProvenanceKind,
    QuerySupport,
    RelationshipSupport,
    SemanticAssessment,
    SupportChannel,
    SupportRecord,
    derive_state,
)

SNAPSHOT = "snapshot_d14n_dev_fixtures_001"
GRAPH_VERSION = "graph_d14n_fixtures_v1"

#: One query string, reused so evidence availability is the only variable.
SHARED_QUERY = "Why does a page fault occur when a referenced page is not resident?"

CONCEPT_PCB = "c_process_control_block"
CONCEPT_CONTEXT_SWITCH = "c_context_switch"
CONCEPT_SCHEDULER = "c_scheduler"
CONCEPT_VIRTUAL_MEMORY = "c_virtual_memory"
CONCEPT_PAGE_TABLE = "c_page_table"
CONCEPT_PAGE_FAULT = "c_page_fault"
CONCEPT_MERGE_SORT = "c_merge_sort"
CONCEPT_ORPHAN = "c_unreferenced_concept"

KNOWN_CONCEPTS = (
    CONCEPT_PCB,
    CONCEPT_CONTEXT_SWITCH,
    CONCEPT_SCHEDULER,
    CONCEPT_VIRTUAL_MEMORY,
    CONCEPT_PAGE_TABLE,
    CONCEPT_PAGE_FAULT,
    CONCEPT_MERGE_SORT,
    CONCEPT_ORPHAN,
)

PASSAGES: Mapping[str, str] = {
    "pass_os_01": (
        "A process control block stores the state of a process, including the program "
        "counter and register contents. A context switch saves the current process "
        "control block and restores another."
    ),
    "pass_os_02": (
        "Virtual memory divides the address space into pages. A page table maps virtual "
        "pages to physical frames. If a referenced page is not resident, a page fault "
        "occurs and the operating system loads it from disk."
    ),
    "pass_algo_01": (
        "Merge sort recursively divides the input array into two halves, sorts each half, "
        "then merges the two sorted halves."
    ),
}

SUPPORTING_SPAN_PCB = "A context switch saves the current process control block"
SUPPORTING_SPAN_PAGE_TABLE = "A page table maps virtual pages to physical frames"
SUPPORTING_SPAN_PAGE_FAULT = "a page fault occurs"
SUPPORTING_SPAN_VIRTUAL_MEMORY = "Virtual memory divides the address space into pages"
NON_ENTAILING_SPAN = "Merge sort recursively divides the input array"


def _normalise(text: str) -> str:
    """Collapse whitespace and casefold, for tolerant verbatim comparison only."""
    return " ".join(text.split()).casefold()


def span(passage_id: str, text: str) -> EvidenceSpan:
    """Build a span whose ``quote_verified`` is computed from the real passage."""
    return EvidenceSpan(
        passage_id=passage_id,
        source_id="src_d14n_fixtures",
        span_text=text,
        quote_verified=_normalise(text) in _normalise(PASSAGES[passage_id]),
    )


def edge(
    edge_id: str,
    source: str,
    target: str,
    relationship_type: RelationshipType,
    *,
    inferred: bool,
    spans: tuple[EvidenceSpan, ...] = (),
) -> EvidenceQualifiedEdge:
    """Build an edge whose extraction method is derived from ``inferred``."""
    return EvidenceQualifiedEdge(
        edge_id=edge_id,
        source_concept_id=source,
        target_concept_id=target,
        relationship_type=relationship_type,
        direction=RoleDirection.SOURCE_TO_TARGET,
        candidate_passage_ids=tuple(sorted({item.passage_id for item in spans})),
        supporting_spans=spans,
        extraction_method=(
            ProvenanceKind.MODEL_INFERRED if inferred else ProvenanceKind.SOURCE_EXPLICIT
        ),
        is_inferred=inferred,
        review_status=HumanReviewStatus.PENDING_REVIEW,
        corpus_snapshot_id=SNAPSHOT,
        graph_version=GRAPH_VERSION,
    )


#: The fixed graph used by conditions A, B, C, D, E and F.
BASE_EDGES: tuple[EvidenceQualifiedEdge, ...] = (
    edge(
        "e_pcb_ctx",
        CONCEPT_PCB,
        CONCEPT_CONTEXT_SWITCH,
        RelationshipType.PREREQUISITE_OF,
        inferred=False,
        spans=(span("pass_os_01", SUPPORTING_SPAN_PCB),),
    ),
    edge(
        "e_ctx_sched",
        CONCEPT_CONTEXT_SWITCH,
        CONCEPT_SCHEDULER,
        RelationshipType.PREREQUISITE_OF,
        inferred=True,
    ),
    edge(
        "e_pt_vm",
        CONCEPT_PAGE_TABLE,
        CONCEPT_VIRTUAL_MEMORY,
        RelationshipType.PREREQUISITE_OF,
        inferred=False,
        spans=(span("pass_os_02", SUPPORTING_SPAN_PAGE_TABLE),),
    ),
    edge(
        "e_vm_pf",
        CONCEPT_VIRTUAL_MEMORY,
        CONCEPT_PAGE_FAULT,
        RelationshipType.PREREQUISITE_OF,
        inferred=False,
        spans=(span("pass_os_02", SUPPORTING_SPAN_PAGE_FAULT),),
    ),
    edge(
        "e_pf_ms",
        CONCEPT_PAGE_FAULT,
        CONCEPT_MERGE_SORT,
        RelationshipType.RELATED_TO,
        inferred=True,
    ),
    edge(
        "e_ctx_dangling",
        CONCEPT_CONTEXT_SWITCH,
        "c_concept_not_in_snapshot",
        RelationshipType.PART_OF,
        inferred=True,
    ),
)


def fixed_graph() -> EvidenceQualifiedGraph:
    """The graph held constant across evidence-condition variations."""
    return EvidenceQualifiedGraph.from_edges(BASE_EDGES, known_concept_ids=KNOWN_CONCEPTS)


def reversed_graph() -> EvidenceQualifiedGraph:
    """Condition G: the same prerequisite asserted in both directions."""
    mirror = edge(
        "e_sched_ctx_REVERSED",
        CONCEPT_SCHEDULER,
        CONCEPT_CONTEXT_SWITCH,
        RelationshipType.PREREQUISITE_OF,
        inferred=True,
    )
    return EvidenceQualifiedGraph.from_edges(
        (*BASE_EDGES, mirror), known_concept_ids=KNOWN_CONCEPTS
    )


def orphan_graph() -> EvidenceQualifiedGraph:
    """Condition H: relationships exist but none is validated guidance."""
    lone = edge(
        "e_orphan_related",
        CONCEPT_ORPHAN,
        CONCEPT_MERGE_SORT,
        RelationshipType.RELATED_TO,
        inferred=True,
    )
    return EvidenceQualifiedGraph.from_edges((lone,), known_concept_ids=KNOWN_CONCEPTS)


def support_record(
    target_id: str,
    channel: SupportChannel,
    *,
    spans: tuple[EvidenceSpan, ...] = (),
    assessment: SemanticAssessment = SemanticAssessment.NOT_ASSESSED,
    scope: CoverageScope = CoverageScope.RETRIEVAL_ONLY,
    provenance: ProvenanceKind = ProvenanceKind.UNKNOWN,
    review: HumanReviewStatus = HumanReviewStatus.PENDING_REVIEW,
    reason: str = "",
    contradictory_spans: int = 0,
) -> SupportRecord:
    """Derive a state from the independent signals, then build the record."""
    state = derive_state(
        candidate_span_count=len(spans),
        semantic_assessment=assessment,
        human_review=review,
        coverage_scope=scope,
        contradictory_span_count=contradictory_spans,
    )
    return SupportRecord(
        target_id=target_id,
        channel=channel,
        state=state,
        candidate_spans=spans,
        semantic_assessment=assessment,
        human_review=review,
        provenance=provenance,
        coverage_scope=scope,
        corpus_snapshot_id=SNAPSHOT,
        reason=reason,
    )


def concept(concept_id: str, name: str, record: SupportRecord) -> ConceptSupport:
    """Build a concept support value."""
    return ConceptSupport(concept_id=concept_id, concept_name=name, record=record)


@dataclass(frozen=True)
class EvidenceCondition:
    """One controlled experimental condition."""

    code: str
    name: str
    description: str
    graph: EvidenceQualifiedGraph
    concept_supports: tuple[ConceptSupport, ...]
    relationship_support: RelationshipSupport | None
    query_support: QuerySupport
    claims: tuple[Claim, ...]
    expected_decision: AnswerabilityDecision
    expected_no_recommendation: bool
    oracle_evidence_exists: bool
    query_text: str = SHARED_QUERY
    allow_candidate_offers: bool = False
    human_judgement_fields: Mapping[str, str] = field(
        default_factory=lambda: {
            "reviewer_id": "",
            "reviewed_at_utc": "",
            "claim_faithfulness": "",
            "navigation_usefulness": "",
            "notes": "",
        }
    )
