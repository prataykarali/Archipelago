"""Canonical 7-part EvidenceEnvelope contract and sufficiency hierarchy (I5)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

SUFFICIENCY_SUFFICIENT = "SUFFICIENT"
SUFFICIENCY_PARTIAL = "PARTIAL"
SUFFICIENCY_INSUFFICIENT = "INSUFFICIENT"
SUFFICIENCY_AMBIGUOUS = "AMBIGUOUS"
SUFFICIENCY_CONFLICTED = "CONFLICTED"
SUFFICIENCY_UNVERIFIABLE = "UNVERIFIABLE"
SUFFICIENCY_RETRIEVAL_ERROR = "RETRIEVAL_ERROR"

ALL_SUFFICIENCY_STATES: tuple[str, ...] = (
    SUFFICIENCY_SUFFICIENT,
    SUFFICIENCY_PARTIAL,
    SUFFICIENCY_INSUFFICIENT,
    SUFFICIENCY_AMBIGUOUS,
    SUFFICIENCY_CONFLICTED,
    SUFFICIENCY_UNVERIFIABLE,
    SUFFICIENCY_RETRIEVAL_ERROR,
)

# Higher rank == stricter failure / lower support; downgrade never increases trust.
SUFFICIENCY_SEVERITY_ORDER: dict[str, int] = {
    SUFFICIENCY_SUFFICIENT: 0,
    SUFFICIENCY_PARTIAL: 1,
    SUFFICIENCY_AMBIGUOUS: 2,
    SUFFICIENCY_CONFLICTED: 3,
    SUFFICIENCY_UNVERIFIABLE: 4,
    SUFFICIENCY_INSUFFICIENT: 5,
    SUFFICIENCY_RETRIEVAL_ERROR: 6,
}


def monotonic_downgrade(current: str, candidate: str) -> str:
    """Return whichever sufficiency state has greater or equal severity (never upgrade)."""
    cur_norm = current if current in SUFFICIENCY_SEVERITY_ORDER else SUFFICIENCY_INSUFFICIENT
    cand_norm = candidate if candidate in SUFFICIENCY_SEVERITY_ORDER else SUFFICIENCY_INSUFFICIENT
    return (
        cand_norm
        if SUFFICIENCY_SEVERITY_ORDER[cand_norm] >= SUFFICIENCY_SEVERITY_ORDER[cur_norm]
        else cur_norm
    )


@dataclass
class QueryPlan:
    raw_query: str
    normalized_query: str
    tokens: list[str] = field(default_factory=list)
    distinctive_tokens: list[str] = field(default_factory=list)
    modifier_head_pairs: list[tuple[str, str]] = field(default_factory=list)
    sub_claims: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    intent_hint: str = "factual"
    requires_multi_hop: bool = False


@dataclass
class RetrievalOutcome:
    ok: bool
    retrieval_method: str
    candidates: list[dict[str, Any]] = field(default_factory=list)
    error_code: str = ""
    error_detail: str = ""


@dataclass
class QualifiedEvidenceItem:
    evidence_id: str
    source_id: str
    doc_id: str
    doc_title: str
    passage_id: str
    page_number: int | None
    start_char: int | None
    end_char: int | None
    url: str
    external_url: str
    corpus_tier: str
    domain: str
    retrieval_score: float
    text: str
    gate_notes: list[str] = field(default_factory=list)


@dataclass
class SufficiencyAssessment:
    state: str
    covered_sub_claims: list[str] = field(default_factory=list)
    missing_sub_claims: list[str] = field(default_factory=list)
    conflicts_detected: list[dict[str, Any]] = field(default_factory=list)
    verified_hops: int = 0
    candidate_graph_hops: int = 0
    reason: str = ""


@dataclass
class PolicyDecision:
    response_mode: str
    template_id: str
    is_operational: bool
    allow_generation: bool
    allow_parametric_fallback: bool = False
    rationale: str = ""


@dataclass
class VerificationReport:
    passed: bool
    initial_state: str
    final_state: str
    entailment_method: str
    lexical_entailment_score: float
    checks_passed: list[str] = field(default_factory=list)
    downgrade_reasons: list[str] = field(default_factory=list)
    stripped_citations: list[str] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)


@dataclass
class AuditMetadata:
    trace_id: str
    corpus_release_id: str
    policy_version: str
    response_policy_version: str
    manifest_sha256: str
    v5_serving_eligible_passages: int = 0
    v5_accepted_semantic_edges: int = 0
    stage_timings_ms: dict[str, float] = field(default_factory=dict)
    cache_hit: bool = False


@dataclass
class EvidenceEnvelope:
    """Canonical 7-part envelope emitted by the I1-I9 Inference v2 pipeline."""

    query_plan: QueryPlan
    retrieval_outcome: RetrievalOutcome
    qualified_evidence: list[QualifiedEvidenceItem]
    sufficiency_assessment: SufficiencyAssessment
    policy_decision: PolicyDecision
    verification_report: VerificationReport
    audit_metadata: AuditMetadata

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


__all__ = [
    "ALL_SUFFICIENCY_STATES",
    "SUFFICIENCY_AMBIGUOUS",
    "SUFFICIENCY_CONFLICTED",
    "SUFFICIENCY_INSUFFICIENT",
    "SUFFICIENCY_PARTIAL",
    "SUFFICIENCY_RETRIEVAL_ERROR",
    "SUFFICIENCY_SEVERITY_ORDER",
    "SUFFICIENCY_SUFFICIENT",
    "SUFFICIENCY_UNVERIFIABLE",
    "AuditMetadata",
    "EvidenceEnvelope",
    "PolicyDecision",
    "QualifiedEvidenceItem",
    "QueryPlan",
    "RetrievalOutcome",
    "SufficiencyAssessment",
    "VerificationReport",
    "monotonic_downgrade",
]
