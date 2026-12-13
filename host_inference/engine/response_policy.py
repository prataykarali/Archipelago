"""Priority ruleset that selects one of the 12 response modes (§10, §12).

The order of :data:`RULES` **is** the specification. Selection is first-match-wins over an
ascending priority, evaluated as data rather than nested ``if`` statements, because the
acceptance criterion is "the policy selects the correct mode" (point 33) — which is only
provable row by row if the rows exist as objects.

Design boundary (decision D3): this module decides *what kind of answer* is required and
never edits text. Citation scrubbing lives in ``engine/response_scrubber.py``. Keeping them
apart means a scrubber bug cannot change which mode was chosen, and vice versa.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from engine.intent_modes import EvidenceProfile, ResponseMode


@dataclass(frozen=True, slots=True)
class Rule:
    """One row of the priority table."""

    priority: int
    mode: ResponseMode
    predicate: Callable[[EvidenceProfile], bool]
    rationale: str


@dataclass(frozen=True, slots=True)
class ModeDecision:
    """The chosen mode plus enough context to audit the choice afterwards."""

    mode: ResponseMode
    rule_priority: int
    rationale: str


# --- predicates -------------------------------------------------------------------------
# Each is a pure function of the profile so a test can construct the state directly instead
# of driving retrieval.


def _ambiguous(profile: EvidenceProfile) -> bool:
    """Two or more plausible readings and nothing verified to disambiguate them."""
    return profile.ambiguity_readings >= 2 and profile.verified_citations == 0


def _conflicting(profile: EvidenceProfile) -> bool:
    """A conflict only matters when there is verified evidence to be in conflict about."""
    return profile.has_conflict and profile.verified_citations >= 1


def _nothing_at_all(profile: EvidenceProfile) -> bool:
    """No verified evidence and no verified neighbour to explore instead."""
    return profile.verified_citations == 0 and profile.adjacent_verified == 0


def _explorable(profile: EvidenceProfile) -> bool:
    """Nothing for the question itself, but a verified adjacent concept exists."""
    return profile.verified_citations == 0 and profile.adjacent_verified >= 1


def _partly_supported(profile: EvidenceProfile) -> bool:
    return profile.supported_subclaims > 0 and profile.unsupported_subclaims > 0


def _relationship(profile: EvidenceProfile) -> bool:
    return profile.asks_relationship and profile.verified_hops >= 1


def _prerequisite(profile: EvidenceProfile) -> bool:
    """A prerequisite answer needs a chain, not a single edge."""
    return profile.asks_prerequisite and profile.verified_hops >= 2


def _cross_document(profile: EvidenceProfile) -> bool:
    return profile.document_count >= 2 and profile.per_paper_claims


def _comparative(profile: EvidenceProfile) -> bool:
    return profile.entity_count >= 2 and profile.asks_comparison


def _multi_hop(profile: EvidenceProfile) -> bool:
    return profile.verified_hops >= 2


def _mechanism(profile: EvidenceProfile) -> bool:
    return profile.asks_mechanism and profile.verified_citations >= 1


def _single_fact(profile: EvidenceProfile) -> bool:
    return profile.verified_citations >= 1


# --- the table --------------------------------------------------------------------------
# Order is the contract. Pri 2 above pri 3 matters: a conflict with verified sources must be
# reported as a conflict, not as an abstention.
RULES: tuple[Rule, ...] = (
    Rule(1, ResponseMode.CLARIFICATION, _ambiguous, "ambiguous readings with nothing verified"),
    Rule(2, ResponseMode.CONFLICT, _conflicting, "verified sources disagree"),
    Rule(
        3,
        ResponseMode.ABSTENTION,
        _nothing_at_all,
        "no verified evidence and no verified neighbour",
    ),
    Rule(
        4,
        ResponseMode.QUALIFIED_EXPLORATION,
        _explorable,
        "no evidence for the ask; verified adjacent concept",
    ),
    Rule(5, ResponseMode.RELATIONSHIP, _relationship, "relationship intent with a verified edge"),
    Rule(6, ResponseMode.PREREQUISITE, _prerequisite, "prerequisite intent with chain evidence"),
    Rule(
        7, ResponseMode.CROSS_DOCUMENT, _cross_document, "several documents answering one question"
    ),
    Rule(8, ResponseMode.COMPARATIVE, _comparative, "several entities compared"),
    # Mechanism before multi-hop, because §11 gives the mechanism template to the question
    # "how does this work": a two-hop mechanism answer is still a mechanism answer, and
    # multi-hop questions announce themselves ("trace", "leads to"), which the ask-flag vetoes.
    Rule(9, ResponseMode.MECHANISM, _mechanism, "one concept, mechanism asked"),
    # The one placement that survives the measurement: above multi-hop, below the structural
    # reads. Below the structural rows a deficient answer keeps its shape and the deficiency
    # is reported separately; above multi-hop it still claims the turns whose evidence is
    # genuinely split and which ask for no structure at all.
    Rule(
        10, ResponseMode.PARTIAL_SUPPORT, _partly_supported, "some sub-claims supported, others not"
    ),
    Rule(11, ResponseMode.MULTI_HOP, _multi_hop, "evidence-bound hop chain"),
    # Why partial support moved from row 5 to row 10: probed on live turns, the marker test
    # returns a majority-unsupported split for 5 of 5 sampled answers (1/3, 1/4, 1/3, 2/3,
    # 1/1). At row 5 it claimed 30 of 36 golden turns and the taxonomy stopped discriminating;
    # a mode that fires almost always tells the reader nothing. Here it still owns the turns
    # whose evidence is genuinely split and which ask for no structure, while `claim_support`
    # keeps reporting the deficiency on every other turn.
    Rule(12, ResponseMode.FACTUAL_SINGLE, _single_fact, "one verified claim"),
)

#: Reached only by a profile that contradicts itself. Abstaining is the honest output: it
#: never invents an answer, and the priority 99 marks it as "not a table row" in the trace.
FALLBACK: Rule = Rule(
    99,
    ResponseMode.ABSTENTION,
    lambda _profile: True,
    "no rule matched the evidence profile",
)


def decide(profile: EvidenceProfile) -> ModeDecision:
    """Return the first matching mode, or the abstention fallback."""
    for rule in RULES:
        if rule.predicate(profile):
            return ModeDecision(
                mode=rule.mode, rule_priority=rule.priority, rationale=rule.rationale
            )
    return ModeDecision(
        mode=FALLBACK.mode, rule_priority=FALLBACK.priority, rationale=FALLBACK.rationale
    )


def rule_for_priority(priority: int) -> Rule | None:
    """Look up a row by priority — used by tests and by trace introspection."""
    for rule in RULES:
        if rule.priority == priority:
            return rule
    return None
