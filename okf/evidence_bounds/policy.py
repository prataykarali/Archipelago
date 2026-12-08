"""Evidence-qualified exploration policy and abstention recovery (D14-N Workstream E, G3).

Behaviour is driven by the query-level support state, never by the presence of a
graph. The three regimes:

    sufficient   -> answer, list the supporting passages, show supported navigation
    partial      -> answer only the supported part, state the limitation explicitly,
                    do not invent the missing mechanism, offer supported neighbours
    insufficient -> abstain from substantive claims, keep the recognised concepts,
                    surface the exact coverage limitation, offer only evidence-
                    supported navigation, and return nothing if no supported
                    alternative exists

Two anti-patterns are structurally prevented rather than merely discouraged:

*   No arbitrary fallback recommendation. ``no_recommendation`` is an explicit
    outcome, so an empty interface is a valid result.
*   No unmarked candidates. Every offer carries ``validated_guidance``, and
    candidate-mode offers are only produced when the caller opts in.

This module makes **no claim** that these behaviours improve learning. No such
evidence exists yet; that is what D15 is for.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from okf.evidence_bounds.graph import (
    DEFAULT_NAVIGATION_LIMIT,
    EvidenceQualifiedGraph,
    NavigationPath,
)
from okf.evidence_bounds.schema import EvidenceClass, RelationshipType
from okf.evidence_bounds.states import (
    ConceptSupport,
    CoverageScope,
    EvidenceState,
    QuerySupport,
    SupportRecord,
    absence_claim_is_warranted,
)

DEFAULT_OFFER_LIMIT = 3


class AnswerabilityDecision(StrEnum):
    """The three permitted outcomes of the policy."""

    ANSWER = "answer"
    PARTIAL = "partial"
    ABSTAIN = "abstain"


@dataclass(frozen=True)
class Claim:
    """A candidate answer component with its own independent support."""

    claim_id: str
    text: str
    support: SupportRecord

    @property
    def is_supported(self) -> bool:
        return self.support.state in {
            EvidenceState.DIRECT_SUPPORT,
            EvidenceState.PARTIAL_SUPPORT,
        }


@dataclass(frozen=True)
class NavigationOffer:
    """A suggested next concept, always labelled with its evidence standing."""

    concept_id: str
    via_edge_id: str
    relationship_type: RelationshipType
    evidence_class: EvidenceClass
    validated_guidance: bool
    supporting_passage_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class PolicyOutcome:
    """The full, honest result of one policy evaluation.

    ``abstention_reason`` is populated whenever the decision is not a full
    answer, and ``coverage_limitation`` always states what was actually searched.
    """

    decision: AnswerabilityDecision
    supported_claims: tuple[Claim, ...] = ()
    unsupported_claims: tuple[Claim, ...] = ()
    recognised_concepts: tuple[ConceptSupport, ...] = ()
    offers: tuple[NavigationOffer, ...] = ()
    abstention_reason: str = ""
    coverage_limitation: str = ""
    coverage_scope: CoverageScope = CoverageScope.RETRIEVAL_ONLY
    candidate_mode_available: bool = False
    no_recommendation: bool = False
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def may_state_absence(self) -> bool:
        """Whether the outcome may assert that the corpus lacks material.

        Reads :attr:`coverage_scope` structurally. Deliberately does not search
        :attr:`coverage_limitation` for words — prose sniffing is not a safeguard.
        """
        return absence_claim_is_warranted(self.coverage_scope)

    @property
    def coverage_limitation_is_retrieval_only(self) -> bool:
        return self.coverage_scope is CoverageScope.RETRIEVAL_ONLY


def _coverage_text(scope: CoverageScope) -> str:
    """Render the coverage scope into an explicit, non-overclaiming sentence."""
    if scope is CoverageScope.CORPUS_COMPLETE:
        return "searched: complete corpus snapshot"
    if scope is CoverageScope.SNAPSHOT_SEARCHED:
        return "searched: indexed snapshot only; unindexed material was not examined"
    return (
        "searched: retrieved passages only. Absence here does not establish that the "
        "corpus lacks supporting material."
    )


def _offers_from_paths(
    paths: Sequence[NavigationPath],
    limit: int,
    *,
    require_validated: bool,
) -> tuple[NavigationOffer, ...]:
    """Convert navigation paths into offers, optionally validated-only."""
    offers: list[NavigationOffer] = []
    seen: set[str] = set()
    for path in paths:
        step = path.steps[-1]
        if step.to_concept_id in seen:
            continue
        if require_validated and not step.validated_guidance:
            continue
        seen.add(step.to_concept_id)
        offers.append(
            NavigationOffer(
                concept_id=step.to_concept_id,
                via_edge_id=step.edge_id,
                relationship_type=step.relationship_type,
                evidence_class=step.evidence_class,
                validated_guidance=step.validated_guidance,
            )
        )
        if len(offers) >= limit:
            break
    return tuple(offers)


def decide(
    *,
    query_support: QuerySupport,
    claims: Sequence[Claim] = (),
    concept_support: Sequence[ConceptSupport] = (),
    graph: EvidenceQualifiedGraph | None = None,
    allow_candidate_offers: bool = False,
    offer_limit: int = DEFAULT_OFFER_LIMIT,
) -> PolicyOutcome:
    """Apply the evidence-qualified policy to one query turn.

    ``allow_candidate_offers`` is the explicit opt-in required to surface
    unvalidated relationships. Even then every offer carries
    ``validated_guidance=False`` so the caller cannot render it as guidance by
    accident.
    """
    scope = query_support.record.coverage_scope
    coverage = _coverage_text(scope)
    supported = tuple(claim for claim in claims if claim.is_supported)
    unsupported = tuple(claim for claim in claims if not claim.is_supported)

    if query_support.answerable and query_support.record.state is EvidenceState.DIRECT_SUPPORT:
        # Sufficient evidence still shows supported navigation, not just prose.
        return PolicyOutcome(
            decision=AnswerabilityDecision.ANSWER,
            supported_claims=supported,
            unsupported_claims=unsupported,
            recognised_concepts=tuple(concept_support),
            offers=_navigation_offers(
                concept_support,
                graph,
                allow_candidate_offers=allow_candidate_offers,
                offer_limit=offer_limit,
            ),
            coverage_limitation=coverage,
            coverage_scope=scope,
        )

    if query_support.record.state is EvidenceState.PARTIAL_SUPPORT:
        offers = _navigation_offers(
            concept_support,
            graph,
            allow_candidate_offers=allow_candidate_offers,
            offer_limit=offer_limit,
        )
        return PolicyOutcome(
            decision=AnswerabilityDecision.PARTIAL,
            supported_claims=supported,
            unsupported_claims=unsupported,
            recognised_concepts=tuple(concept_support),
            offers=offers,
            abstention_reason=(
                "Partial support: only part of the question is addressed by the retrieved "
                "evidence. The unsupported part is reported as unsupported rather than "
                "answered by inference."
            ),
            coverage_limitation=coverage,
            coverage_scope=scope,
            candidate_mode_available=bool(_candidate_offers(concept_support, graph, offer_limit)),
            notes=("missing mechanism not fabricated",),
        )

    offers = _navigation_offers(
        concept_support,
        graph,
        allow_candidate_offers=allow_candidate_offers,
        offer_limit=offer_limit,
    )
    candidates = _candidate_offers(concept_support, graph, offer_limit)
    reason = _abstention_reason(query_support.record, scope)

    return PolicyOutcome(
        decision=AnswerabilityDecision.ABSTAIN,
        supported_claims=(),
        unsupported_claims=unsupported,
        recognised_concepts=tuple(concept_support),
        offers=offers,
        abstention_reason=reason,
        coverage_limitation=coverage,
        coverage_scope=scope,
        candidate_mode_available=bool(candidates),
        no_recommendation=not offers and not (allow_candidate_offers and candidates),
        notes=(
            "recognised concepts preserved",
            "no substantive claim asserted",
        ),
    )


def _abstention_reason(record: SupportRecord, scope: CoverageScope) -> str:
    """Explain precisely why abstaining is correct, without overclaiming."""
    if record.state is EvidenceState.CONFLICTING_EVIDENCE:
        return "Conflicting evidence: sources disagree, so no single mechanism is asserted."
    if record.state is EvidenceState.NO_ACCEPTED_SUPPORT:
        if absence_claim_is_warranted(scope):
            return "No accepted support found across the complete corpus snapshot."
        return (
            "No accepted support within the searched scope. This is not a corpus-level "
            "negative finding."
        )
    return "Evidence has not been assessed for this query. Abstaining rather than guessing."


def _navigation_offers(
    concept_support: Sequence[ConceptSupport],
    graph: EvidenceQualifiedGraph | None,
    *,
    allow_candidate_offers: bool,
    offer_limit: int,
) -> tuple[NavigationOffer, ...]:
    """Validated guidance only, unless the caller explicitly opted into candidates."""
    if graph is None:
        return ()
    collected: list[NavigationOffer] = []
    for support in concept_support:
        paths = graph.traverse(
            support.concept_id,
            max_depth=1,
            include_unvalidated=allow_candidate_offers,
            limit=DEFAULT_NAVIGATION_LIMIT,
        )
        collected.extend(
            _offers_from_paths(paths, offer_limit, require_validated=not allow_candidate_offers)
        )
        if len(collected) >= offer_limit:
            break
    return tuple(collected[:offer_limit])


def _candidate_offers(
    concept_support: Sequence[ConceptSupport],
    graph: EvidenceQualifiedGraph | None,
    offer_limit: int,
) -> tuple[NavigationOffer, ...]:
    """What candidate exploration mode would surface. Used to advertise the option."""
    if graph is None:
        return ()
    return _navigation_offers(
        concept_support,
        graph,
        allow_candidate_offers=True,
        offer_limit=offer_limit,
    )
