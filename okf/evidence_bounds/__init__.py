"""Evidence-bounded academic knowledge navigation (D14-N).

Runtime mechanisms for representing and acting on *partially* supported concept
graphs. The package implements four bounded research candidates:

    states      independent S_V / S_E / S_Q evidence states, never combined
    schema      evidence-qualified typed relationships with one stored direction
    graph       evidence-aware navigation plus integrity detection (no deletion)
    policy      sufficient / partial / insufficient behaviour with honest abstention

Deliberately absent: any claim of novelty, any claim of learning benefit, and any
single conflated confidence score. Novelty is a literature question answered in
``D14N_RELATED_WORK_OVERLAP_MATRIX.csv``; learning benefit is a D15 question that
no code here can settle.

Layering: this package may import from ``okf`` only. Retrieval lives on the
application side (``archipelago``) so that BM25, dense retrieval and reciprocal
rank fusion are reused from ``archipelago.eval.retrieval_baselines`` rather than
duplicated here.
"""

from __future__ import annotations

from okf.evidence_bounds.evaluation import (
    EvaluationRecord,
    abstention_correctness,
    abstention_error_breakdown,
    answer_coverage,
    claim_citation_support_rate,
    context_token_estimate,
    direction_accuracy,
    navigation_task_completion,
    relationship_precision,
    risk_coverage_curve,
    supported_next_step_accuracy,
)
from okf.evidence_bounds.graph import (
    DirectionInconsistency,
    EvidenceQualifiedGraph,
    IntegrityReport,
    NavigationPath,
    NavigationStep,
    PrerequisiteCycle,
)
from okf.evidence_bounds.policy import (
    AnswerabilityDecision,
    Claim,
    NavigationOffer,
    PolicyOutcome,
    decide,
)
from okf.evidence_bounds.schema import (
    ASYMMETRIC_TYPES,
    SYMMETRIC_TYPES,
    EvidenceClass,
    EvidenceQualifiedEdge,
    RelationshipType,
    RoleDirection,
    edges_from_records,
    from_v5_record,
    to_v5_record,
    validate_edge,
)
from okf.evidence_bounds.states import (
    ChannelBundle,
    ConceptSupport,
    CoverageScope,
    EvidenceSpan,
    EvidenceState,
    HumanReviewStatus,
    ProvenanceKind,
    QuerySupport,
    RelationshipSupport,
    SemanticAssessment,
    SupportChannel,
    SupportRecord,
    absence_claim_is_warranted,
    derive_state,
)

__all__ = [
    "ASYMMETRIC_TYPES",
    "SYMMETRIC_TYPES",
    "AnswerabilityDecision",
    "ChannelBundle",
    "Claim",
    "ConceptSupport",
    "CoverageScope",
    "DirectionInconsistency",
    "EvaluationRecord",
    "EvidenceClass",
    "EvidenceQualifiedEdge",
    "EvidenceQualifiedGraph",
    "EvidenceSpan",
    "EvidenceState",
    "HumanReviewStatus",
    "IntegrityReport",
    "NavigationOffer",
    "NavigationPath",
    "NavigationStep",
    "PolicyOutcome",
    "PrerequisiteCycle",
    "ProvenanceKind",
    "QuerySupport",
    "RelationshipSupport",
    "RelationshipType",
    "RoleDirection",
    "SemanticAssessment",
    "SupportChannel",
    "SupportRecord",
    "absence_claim_is_warranted",
    "abstention_correctness",
    "abstention_error_breakdown",
    "answer_coverage",
    "claim_citation_support_rate",
    "context_token_estimate",
    "decide",
    "derive_state",
    "direction_accuracy",
    "edges_from_records",
    "from_v5_record",
    "navigation_task_completion",
    "relationship_precision",
    "risk_coverage_curve",
    "supported_next_step_accuracy",
    "to_v5_record",
    "validate_edge",
]
