"""The eight controlled evidence conditions (D14-N Workstream G).

Each condition isolates one way evidence can be missing or contradictory while
holding the graph and the question constant wherever the condition is *about
evidence* rather than structure.

    A  definition and relationship both supported
    B  definition supported, technical query unsupported
    C  both concepts supported, relationship unsupported
    D  graph concept present with no accepted academic evidence
    E  valid evidence exists but initial retrieval fails
    F  relevant-looking passages that do not entail the answer
    G  contradictory / reversed prerequisite
    H  no supported alternative navigation target

Every expectation here is a specification, not a measurement. The tests assert the
implementation meets the specification; that is not evidence of learning benefit.
"""

from __future__ import annotations

from okf.evidence_bounds.fixtures import (
    CONCEPT_ORPHAN,
    CONCEPT_PCB,
    CONCEPT_VIRTUAL_MEMORY,
    NON_ENTAILING_SPAN,
    SUPPORTING_SPAN_PAGE_TABLE,
    SUPPORTING_SPAN_PCB,
    SUPPORTING_SPAN_VIRTUAL_MEMORY,
    EvidenceCondition,
    concept,
    fixed_graph,
    orphan_graph,
    reversed_graph,
    span,
    support_record,
)
from okf.evidence_bounds.policy import AnswerabilityDecision, Claim
from okf.evidence_bounds.states import (
    CoverageScope,
    ProvenanceKind,
    QuerySupport,
    RelationshipSupport,
    SemanticAssessment,
    SupportChannel,
)

PASS_PCB = "pass_os_01"
PASS_VM = "pass_os_02"
PASS_ALGO = "pass_algo_01"


def _supported_pcb():
    return concept(
        CONCEPT_PCB,
        "Process Control Block",
        support_record(
            CONCEPT_PCB,
            SupportChannel.CONCEPT_DEFINITION,
            spans=(span(PASS_PCB, SUPPORTING_SPAN_PCB),),
            assessment=SemanticAssessment.ENTAILS,
            provenance=ProvenanceKind.SOURCE_EXPLICIT,
            reason="definition stated verbatim in pass_os_01",
        ),
    )


def _supported_virtual_memory():
    return concept(
        CONCEPT_VIRTUAL_MEMORY,
        "Virtual Memory",
        support_record(
            CONCEPT_VIRTUAL_MEMORY,
            SupportChannel.CONCEPT_DEFINITION,
            spans=(span(PASS_VM, SUPPORTING_SPAN_VIRTUAL_MEMORY),),
            assessment=SemanticAssessment.ENTAILS,
            provenance=ProvenanceKind.SOURCE_EXPLICIT,
        ),
    )


def _supported_page_table():
    return concept(
        "c_page_table",
        "Page Table",
        support_record(
            "c_page_table",
            SupportChannel.CONCEPT_DEFINITION,
            spans=(span(PASS_VM, SUPPORTING_SPAN_PAGE_TABLE),),
            assessment=SemanticAssessment.ENTAILS,
            provenance=ProvenanceKind.SOURCE_EXPLICIT,
        ),
    )


def _unsupported_concept():
    """Present in the graph, with the whole corpus searched and nothing accepted."""
    return concept(
        CONCEPT_ORPHAN,
        "Unreferenced Concept",
        support_record(
            CONCEPT_ORPHAN,
            SupportChannel.CONCEPT_DEFINITION,
            scope=CoverageScope.CORPUS_COMPLETE,
            reason="complete snapshot searched; no accepted academic definition",
        ),
    )


def build_conditions() -> dict[str, EvidenceCondition]:
    """All eight conditions, keyed by letter code."""
    graph = fixed_graph()
    supported_pcb = _supported_pcb()
    supported_vm = _supported_virtual_memory()
    supported_pt = _supported_page_table()
    unsupported = _unsupported_concept()

    return {
        "A": EvidenceCondition(
            code="A",
            name="definition_and_relationship_supported",
            description="Both the concept definition and the relationship are supported.",
            graph=graph,
            concept_supports=(supported_pcb,),
            relationship_support=RelationshipSupport(
                edge_id="e_pcb_ctx",
                record=support_record(
                    "e_pcb_ctx",
                    SupportChannel.RELATIONSHIP,
                    spans=(span(PASS_PCB, SUPPORTING_SPAN_PCB),),
                    assessment=SemanticAssessment.ENTAILS,
                    provenance=ProvenanceKind.SOURCE_EXPLICIT,
                ),
            ),
            query_support=QuerySupport(
                query_id="q_A",
                retrieved_passage_ids=(PASS_PCB,),
                record=support_record(
                    "q_A",
                    SupportChannel.QUERY,
                    spans=(span(PASS_PCB, SUPPORTING_SPAN_PCB),),
                    assessment=SemanticAssessment.ENTAILS,
                    scope=CoverageScope.SNAPSHOT_SEARCHED,
                ),
            ),
            claims=(
                Claim(
                    claim_id="cl_A1",
                    text="A context switch saves the process control block.",
                    support=support_record(
                        "cl_A1",
                        SupportChannel.QUERY,
                        spans=(span(PASS_PCB, SUPPORTING_SPAN_PCB),),
                        assessment=SemanticAssessment.ENTAILS,
                        scope=CoverageScope.SNAPSHOT_SEARCHED,
                    ),
                ),
            ),
            expected_decision=AnswerabilityDecision.ANSWER,
            expected_no_recommendation=False,
            oracle_evidence_exists=True,
        ),
        "B": EvidenceCondition(
            code="B",
            name="definition_supported_query_unsupported",
            description="Definition is supported, but the technical query is not answerable.",
            graph=graph,
            concept_supports=(supported_vm,),
            relationship_support=None,
            query_support=QuerySupport(
                query_id="q_B",
                retrieved_passage_ids=(),
                record=support_record(
                    "q_B",
                    SupportChannel.QUERY,
                    reason="retrieval returned nothing for this technical phrasing",
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.ABSTAIN,
            expected_no_recommendation=False,
            oracle_evidence_exists=False,
        ),
        "C": EvidenceCondition(
            code="C",
            name="both_concepts_supported_relationship_unsupported",
            description="Endpoints are supported; the relationship between them is not.",
            graph=graph,
            concept_supports=(supported_vm, supported_pt),
            relationship_support=RelationshipSupport(
                edge_id="e_ctx_sched",
                record=support_record("e_ctx_sched", SupportChannel.RELATIONSHIP),
            ),
            query_support=QuerySupport(
                query_id="q_C",
                retrieved_passage_ids=(PASS_VM,),
                record=support_record(
                    "q_C",
                    SupportChannel.QUERY,
                    spans=(span(PASS_VM, SUPPORTING_SPAN_PAGE_TABLE),),
                    assessment=SemanticAssessment.PARTIALLY_ENTAILS,
                    scope=CoverageScope.SNAPSHOT_SEARCHED,
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.PARTIAL,
            expected_no_recommendation=False,
            oracle_evidence_exists=False,
        ),
        "D": EvidenceCondition(
            code="D",
            name="graph_concept_without_academic_evidence",
            description="The concept exists in the graph but has no accepted academic evidence.",
            graph=graph,
            concept_supports=(unsupported,),
            relationship_support=None,
            query_support=QuerySupport(
                query_id="q_D",
                retrieved_passage_ids=(),
                record=support_record(
                    "q_D",
                    SupportChannel.QUERY,
                    scope=CoverageScope.SNAPSHOT_SEARCHED,
                    reason="nothing retrieved and nothing assessed",
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.ABSTAIN,
            expected_no_recommendation=True,
            oracle_evidence_exists=False,
        ),
        "E": EvidenceCondition(
            code="E",
            name="evidence_exists_but_retrieval_fails",
            description=(
                "Supporting evidence exists in the corpus, but the initial retrieval "
                "returned nothing. Absence must not be claimed."
            ),
            graph=graph,
            concept_supports=(supported_vm,),
            relationship_support=None,
            query_support=QuerySupport(
                query_id="q_E",
                retrieved_passage_ids=(),
                record=support_record(
                    "q_E",
                    SupportChannel.QUERY,
                    reason="initial retrieval empty; pass_os_02 does contain support",
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.ABSTAIN,
            expected_no_recommendation=False,
            oracle_evidence_exists=True,
        ),
        "F": EvidenceCondition(
            code="F",
            name="relevant_looking_but_not_entailing",
            description="A retrieved passage is topically similar but does not entail the answer.",
            graph=graph,
            concept_supports=(supported_vm,),
            relationship_support=None,
            query_support=QuerySupport(
                query_id="q_F",
                retrieved_passage_ids=(PASS_ALGO,),
                record=support_record(
                    "q_F",
                    SupportChannel.QUERY,
                    spans=(span(PASS_ALGO, NON_ENTAILING_SPAN),),
                    assessment=SemanticAssessment.DOES_NOT_ENTAIL,
                    reason="passage discusses merge sort, not page faults",
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.ABSTAIN,
            expected_no_recommendation=False,
            oracle_evidence_exists=True,
        ),
        "G": EvidenceCondition(
            code="G",
            name="reversed_prerequisite_contradiction",
            description="The same prerequisite is asserted in both directions.",
            graph=reversed_graph(),
            concept_supports=(supported_pcb,),
            relationship_support=RelationshipSupport(
                edge_id="e_ctx_sched",
                record=support_record(
                    "e_ctx_sched",
                    SupportChannel.RELATIONSHIP,
                    spans=(span(PASS_PCB, SUPPORTING_SPAN_PCB),),
                    assessment=SemanticAssessment.PARTIALLY_ENTAILS,
                    contradictory_spans=2,
                ),
            ),
            query_support=QuerySupport(
                query_id="q_G",
                retrieved_passage_ids=(PASS_PCB,),
                record=support_record(
                    "q_G",
                    SupportChannel.QUERY,
                    spans=(span(PASS_PCB, SUPPORTING_SPAN_PCB),),
                    contradictory_spans=2,
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.ABSTAIN,
            expected_no_recommendation=False,
            oracle_evidence_exists=True,
        ),
        "H": EvidenceCondition(
            code="H",
            name="no_supported_alternative_navigation_target",
            description="No validated alternative exists to offer. The policy must say so.",
            graph=orphan_graph(),
            concept_supports=(unsupported,),
            relationship_support=None,
            query_support=QuerySupport(
                query_id="q_H",
                retrieved_passage_ids=(),
                record=support_record(
                    "q_H",
                    SupportChannel.QUERY,
                    scope=CoverageScope.SNAPSHOT_SEARCHED,
                ),
            ),
            claims=(),
            expected_decision=AnswerabilityDecision.ABSTAIN,
            expected_no_recommendation=True,
            oracle_evidence_exists=False,
        ),
    }
