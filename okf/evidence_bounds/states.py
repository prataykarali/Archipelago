"""Independent evidence states for evidence-bounded academic navigation.

Three support channels are modelled separately and are **never** collapsed into a
single confidence score:

    S_V(v)      concept-definition evidence support for concept v
    S_E(e)      typed-relationship evidence support for edge e
    S_Q(q, R_k) query-level evidence sufficiency for query q given retrieved set R_k

They are kept apart because they routinely disagree in ways a single number would
hide:

    - a recognised concept may carry no academic evidence at all;
    - two well-supported concepts may be joined by a relationship nothing supports;
    - a set of highly relevant passages may still be insufficient to answer a
      specific question.

Two distinctions in this module exist specifically to stop overclaiming:

    1. Missing retrieved passages are NOT evidence of absence across the corpus.
       Absence may only be asserted at the scope actually searched, which is why
       :class:`CoverageScope` is recorded separately from :class:`EvidenceState`.
    2. Automated span matching is NOT semantic entailment. Candidate spans and
       semantic assessments are separate fields, and a human review status is a
       third field again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

# Default corpus snapshot recorded when the caller does not supply one. Callers
# must override this for any persisted artifact; it is deliberately obvious so an
# un-stamped record is visible rather than silently attributed to a release.
UNSPECIFIED_SNAPSHOT = "snapshot_unspecified"


class SupportChannel(StrEnum):
    """Which of the three independent support questions a record answers."""

    CONCEPT_DEFINITION = "concept_definition"
    RELATIONSHIP = "relationship"
    QUERY = "query"


class EvidenceState(StrEnum):
    """The five permitted support states. Applies to all three channels."""

    DIRECT_SUPPORT = "DIRECT_SUPPORT"
    PARTIAL_SUPPORT = "PARTIAL_SUPPORT"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    NO_ACCEPTED_SUPPORT = "NO_ACCEPTED_SUPPORT"
    NOT_ASSESSED = "NOT_ASSESSED"


class CoverageScope(StrEnum):
    """How much of the corpus was actually searched before claiming absence.

    Only :attr:`CORPUS_COMPLETE` permits the statement "no supporting material
    exists in the corpus". The other two are strictly weaker claims, and the
    weaker one (:attr:`RETRIEVAL_ONLY`) is the common case.
    """

    RETRIEVAL_ONLY = "retrieval_only"
    SNAPSHOT_SEARCHED = "snapshot_searched"
    CORPUS_COMPLETE = "corpus_complete"


class SemanticAssessment(StrEnum):
    """Judgement about whether a span *entails* a claim. Never automated here."""

    ENTAILS = "entails"
    PARTIALLY_ENTAILS = "partially_entails"
    DOES_NOT_ENTAIL = "does_not_entail"
    CONTRADICTS = "contradicts"
    NOT_ASSESSED = "not_assessed"


class HumanReviewStatus(StrEnum):
    """Independent review state. Absence of review is not evidence either way."""

    PENDING_REVIEW = "PENDING_REVIEW"
    REVIEWED_SUPPORTED = "REVIEWED_SUPPORTED"
    REVIEWED_REJECTED = "REVIEWED_REJECTED"


class ProvenanceKind(StrEnum):
    """How a piece of content came to exist."""

    SOURCE_EXPLICIT = "source_explicit"
    MODEL_INFERRED = "model_inferred"
    HUMAN_ASSERTED = "human_asserted"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class EvidenceSpan:
    """A candidate supporting span, with deterministic quote verification.

    ``quote_verified`` records only that the span text occurs in the passage. It
    says nothing about whether the span supports the claim — that is
    ``semantic_assessment``, and it is not automated.
    """

    passage_id: str
    source_id: str
    span_text: str
    quote_verified: bool = False
    char_start: int | None = None
    char_end: int | None = None


@dataclass(frozen=True)
class SupportRecord:
    """Evidence support for one channel of one target.

    The four evidence-bearing fields are deliberately independent:

    ``candidate_spans``       automated, may be empty
    ``semantic_assessment``   human or model judgement, default NOT_ASSESSED
    ``human_review``          independent review status
    ``provenance``            how the content originated
    """

    target_id: str
    channel: SupportChannel
    state: EvidenceState
    candidate_spans: tuple[EvidenceSpan, ...] = ()
    semantic_assessment: SemanticAssessment = SemanticAssessment.NOT_ASSESSED
    human_review: HumanReviewStatus = HumanReviewStatus.PENDING_REVIEW
    provenance: ProvenanceKind = ProvenanceKind.UNKNOWN
    coverage_scope: CoverageScope = CoverageScope.RETRIEVAL_ONLY
    corpus_snapshot_id: str = UNSPECIFIED_SNAPSHOT
    reason: str = ""

    def __post_init__(self) -> None:
        # The specific overclaim being blocked is: "retrieval returned nothing, so
        # the corpus has no supporting material". That inference is invalid. A
        # scoped negative is legitimate when something actually judged it — a
        # semantic assessment or a human review — or when the whole corpus was
        # searched.
        unassessed_retrieval_only = (
            self.coverage_scope is CoverageScope.RETRIEVAL_ONLY
            and self.semantic_assessment is SemanticAssessment.NOT_ASSESSED
            and self.human_review is HumanReviewStatus.PENDING_REVIEW
        )
        if self.state is EvidenceState.NO_ACCEPTED_SUPPORT and unassessed_retrieval_only:
            raise ValueError(
                "NO_ACCEPTED_SUPPORT at RETRIEVAL_ONLY scope requires that something "
                "actually assessed the evidence (semantic_assessment or human_review). "
                "An empty retrieval result alone is NOT_ASSESSED, with the coverage "
                "limitation recorded in `reason`."
            )


@dataclass(frozen=True)
class ConceptSupport:
    """S_V(v): support for a concept's definition."""

    concept_id: str
    concept_name: str
    record: SupportRecord

    @property
    def is_recognised(self) -> bool:
        """Recognition is independent of evidence. A concept can exist unsupported."""
        return bool(self.concept_name.strip())


@dataclass(frozen=True)
class RelationshipSupport:
    """S_E(e): support for one typed relationship."""

    edge_id: str
    record: SupportRecord

    @property
    def may_be_recommended_as_prerequisite(self) -> bool:
        """Only source-explicit or human-reviewed support justifies guidance."""
        return self.record.state is EvidenceState.DIRECT_SUPPORT and self.record.provenance in {
            ProvenanceKind.SOURCE_EXPLICIT,
            ProvenanceKind.HUMAN_ASSERTED,
        }


@dataclass(frozen=True)
class QuerySupport:
    """S_Q(q, R_k): whether the retrieved set can answer the query at all."""

    query_id: str
    retrieved_passage_ids: tuple[str, ...]
    record: SupportRecord

    @property
    def answerable(self) -> bool:
        """Answerable only on direct or partially-supporting evidence."""
        return self.record.state in {
            EvidenceState.DIRECT_SUPPORT,
            EvidenceState.PARTIAL_SUPPORT,
        }


@dataclass(frozen=True)
class ChannelBundle:
    """All three channels for one query turn, kept visibly separate.

    There is intentionally no ``score`` attribute. Any consumer wanting one
    number has to construct it explicitly and thereby own the conflation.
    """

    concept: ConceptSupport
    relationship: RelationshipSupport | None = None
    query: QuerySupport | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)

    def describe(self) -> dict[str, str]:
        """Flat, human-readable rendering. Intended for logs and debug UI."""
        described = {
            "concept_state": self.concept.record.state.value,
            "concept_review": self.concept.record.human_review.value,
            "concept_coverage": self.concept.record.coverage_scope.value,
        }
        if self.relationship is not None:
            described["relationship_state"] = self.relationship.record.state.value
            described["relationship_provenance"] = self.relationship.record.provenance.value
        if self.query is not None:
            described["query_state"] = self.query.record.state.value
            described["query_answerable"] = str(self.query.answerable)
        return described


def derive_state(
    *,
    candidate_span_count: int,
    semantic_assessment: SemanticAssessment,
    human_review: HumanReviewStatus,
    coverage_scope: CoverageScope,
    contradictory_span_count: int = 0,
) -> EvidenceState:
    """Derive a state from independent signals, with explicit precedence.

    Precedence, highest first:

    1. Human review overrides everything — it is the only ground truth available.
    2. Conflicting candidate evidence is reported as conflict, never averaged away.
    3. Semantic assessment decides direct versus partial support.
    4. No candidates plus corpus-wide coverage yields NO_ACCEPTED_SUPPORT.
    5. Otherwise NOT_ASSESSED: candidates may exist but nothing has judged them.
    """
    if human_review is HumanReviewStatus.REVIEWED_SUPPORTED:
        return EvidenceState.DIRECT_SUPPORT
    if human_review is HumanReviewStatus.REVIEWED_REJECTED:
        return EvidenceState.NO_ACCEPTED_SUPPORT
    if contradictory_span_count > 0:
        return EvidenceState.CONFLICTING_EVIDENCE
    if semantic_assessment is SemanticAssessment.ENTAILS:
        return EvidenceState.DIRECT_SUPPORT
    if semantic_assessment is SemanticAssessment.PARTIALLY_ENTAILS:
        return EvidenceState.PARTIAL_SUPPORT
    if semantic_assessment is SemanticAssessment.DOES_NOT_ENTAIL:
        return EvidenceState.NO_ACCEPTED_SUPPORT
    if candidate_span_count == 0 and coverage_scope is CoverageScope.CORPUS_COMPLETE:
        return EvidenceState.NO_ACCEPTED_SUPPORT
    return EvidenceState.NOT_ASSESSED


def absence_claim_is_warranted(coverage_scope: CoverageScope) -> bool:
    """Whether a caller may say "the corpus contains no supporting material".

    Guards the single most damaging overclaim in this design: treating an empty
    retrieval result as a corpus-level negative finding.
    """
    return coverage_scope is CoverageScope.CORPUS_COMPLETE
