"""The 12 response modes (§10) — Archipelago's third routing dimension.

Two dimensions already exist and must never be conflated with this one:

``engine/intent.py``
    9 query categories from Stage-1 pattern matching (``CONCEPT_LEARNING``, …).
``engine/reply_templates.py``
    130 ``RES-*`` wording templates selected by ``select_reply_template``.

A **mode** answers a different question: *what kind of answer does this turn require?* It is
chosen from an :class:`EvidenceProfile` by the priority ruleset in
``engine/response_policy.py``, and rendered through the structures in
``engine/response_templates_v2.py``.

Mode 7 and mode 12 carry **no numbered template** — §10 gives them structure rather than a
template number. That asymmetry is the part an earlier revision of the plan got wrong
(it mapped T7 onto mode 7 instead of mode 8).
"""

from __future__ import annotations

from dataclasses import dataclass
import enum

from engine.intent import IntentCategory


class ResponseMode(enum.IntEnum):
    """The 12 §10 modes.

    Explicit integer values on purpose: the policy table, the golden query set and the
    response trace all reference modes numerically, so the mapping survives refactoring.
    """

    FACTUAL_SINGLE = 1
    MECHANISM = 2
    MULTI_HOP = 3
    COMPARATIVE = 4
    CROSS_DOCUMENT = 5
    RELATIONSHIP = 6
    PREREQUISITE = 7
    QUALIFIED_EXPLORATION = 8
    PARTIAL_SUPPORT = 9
    CONFLICT = 10
    ABSTENTION = 11
    CLARIFICATION = 12


#: Human-readable titles for traces and reports. Kept here so a rename cannot drift between
#: the policy, the templates and the UI.
MODE_TITLES: dict[ResponseMode, str] = {
    ResponseMode.FACTUAL_SINGLE: "Single verified fact",
    ResponseMode.MECHANISM: "Single-concept mechanism",
    ResponseMode.MULTI_HOP: "Evidence-bound multi-hop",
    ResponseMode.COMPARATIVE: "Comparative",
    ResponseMode.CROSS_DOCUMENT: "Cross-document synthesis",
    ResponseMode.RELATIONSHIP: "Relationship",
    ResponseMode.PREREQUISITE: "Prerequisite chain",
    ResponseMode.QUALIFIED_EXPLORATION: "Evidence-qualified exploration",
    ResponseMode.PARTIAL_SUPPORT: "Partly supported",
    ResponseMode.CONFLICT: "Conflicting sources",
    ResponseMode.ABSTENTION: "Abstention",
    ResponseMode.CLARIFICATION: "Clarification",
}

#: Modes that own a numbered §11 template (T1-T10). Modes 7 and 12 are absent **by design**.
NUMBERED_TEMPLATE_MODES: frozenset[ResponseMode] = frozenset(
    {
        ResponseMode.FACTUAL_SINGLE,
        ResponseMode.MECHANISM,
        ResponseMode.MULTI_HOP,
        ResponseMode.COMPARATIVE,
        ResponseMode.CROSS_DOCUMENT,
        ResponseMode.RELATIONSHIP,
        ResponseMode.QUALIFIED_EXPLORATION,
        ResponseMode.PARTIAL_SUPPORT,
        ResponseMode.CONFLICT,
        ResponseMode.ABSTENTION,
    }
)


@dataclass(frozen=True, slots=True)
class EvidenceProfile:
    """Everything the policy needs to know about a turn, and nothing it does not.

    Every field is already produced by existing machinery — Stage-1 intent, Stage-2
    evidence, Day 5's per-hop verification and ``source_conflicts``. The profile adds no
    retrieval work of its own; it is a typed view over signals that are already computed.
    ``verified_hops`` comes from the Day 5 payload and is never derived from the citation
    count (that conflation is what point 28 exists to prevent).
    """

    intent: IntentCategory = IntentCategory.CONCEPT_LEARNING
    verified_citations: int = 0
    verified_hops: int = 0
    has_conflict: bool = False
    adjacent_verified: int = 0
    supported_subclaims: int = 0
    unsupported_subclaims: int = 0
    ambiguity_readings: int = 0
    document_count: int = 0
    entity_count: int = 0
    per_paper_claims: bool = False
    asks_mechanism: bool = False
    asks_relationship: bool = False
    asks_prerequisite: bool = False
    asks_comparison: bool = False

    def as_trace(self) -> dict[str, int | bool | str]:
        """Flat form for the response trace, so a mode choice is explainable post-hoc."""
        return {
            "intent": str(self.intent),
            "verified_citations": self.verified_citations,
            "verified_hops": self.verified_hops,
            "has_conflict": self.has_conflict,
            "adjacent_verified": self.adjacent_verified,
            "supported_subclaims": self.supported_subclaims,
            "unsupported_subclaims": self.unsupported_subclaims,
            "ambiguity_readings": self.ambiguity_readings,
            "document_count": self.document_count,
            "entity_count": self.entity_count,
            "per_paper_claims": self.per_paper_claims,
            "asks_mechanism": self.asks_mechanism,
            "asks_relationship": self.asks_relationship,
            "asks_prerequisite": self.asks_prerequisite,
            "asks_comparison": self.asks_comparison,
        }


def profile_from_payload(payload: dict[str, object], *, hops: int, intent: str) -> EvidenceProfile:
    """Build a profile from an assembled response payload.

    Deliberately conservative: it reads only signals the payload already carries, and leaves
    every ask-flag at ``False`` rather than inferring intent from keywords a second time
    (``engine/intent.py`` is the one place allowed to do that). The effect is that a turn
    lands on abstention / single-fact / multi-hop today, and reaches the richer modes once
    ask-flags are supplied by the Stage-1 category mapping.
    """
    raw_citations = payload.get("citations")
    citations = (
        [c for c in raw_citations if isinstance(c, dict)] if isinstance(raw_citations, list) else []
    )
    counted = payload.get("verified_citation_count")
    verified = counted if isinstance(counted, int) else len(citations)
    doc_ids = {str(c.get("doc_id")) for c in citations if c.get("doc_id")}

    from engine.signal_contract import EvidenceSignals

    signals = EvidenceSignals.parse(payload)
    # When a typed signal is present it is authoritative, including when it says no: a pair
    # whose conditions differ, or cannot be shown to match, must not read as a conflict by
    # falling through to the legacy boolean keys. With no signal at all, behave as before.
    if isinstance(payload.get("signals"), dict):
        conflict = signals.conflict.is_actionable()
    else:
        conflict = any(
            bool(payload.get(key)) for key in ("source_conflicts", "conflicts", "conflict_detected")
        )

    ambiguity_readings = 0
    if signals.ambiguity.is_actionable():
        ambiguity_value = signals.ambiguity.value
        readings = ambiguity_value.get("readings") if isinstance(ambiguity_value, dict) else None
        # PRESENT is only ever produced with two or more readings, so the floor is 2.
        ambiguity_readings = len(readings) if isinstance(readings, list) else 2

    # Ask-flags come from the typed signals, never from a second opinion about keywords:
    # engine/intent.py remains the single place allowed to read the question. An ask is true
    # only when its signal is actionable, so an under-specified comparison stays false.
    comparison = signals.ask("comparison")
    comparison_value = comparison.value if isinstance(comparison.value, dict) else {}
    partial = signals.ask("partial")
    partial_value = partial.value if isinstance(partial.value, dict) else {}
    adjacent_value = (
        signals.adjacent.value
        if signals.adjacent is not None and isinstance(signals.adjacent.value, dict)
        else {}
    )
    # Explicit fields rather than a **dict: a heterogeneous mapping cannot be narrowed to the
    # dataclass's bool/int parameters, and silence from mypy here would hide real mismatches.
    asks_mechanism = signals.ask("mechanism").is_actionable()
    asks_comparison = comparison.is_actionable()
    asks_relationship = signals.ask("relationship").is_actionable()
    asks_prerequisite = signals.ask("prerequisite").is_actionable()
    per_paper_claims = signals.ask("synthesis").is_actionable()
    entity_count = int(comparison_value.get("count") or 0) if asks_comparison else 0
    supported_subclaims = int(partial_value.get("supported") or 0)
    unsupported_subclaims = int(partial_value.get("unsupported") or 0)
    adjacent_verified = int(adjacent_value.get("count") or 0)

    try:
        category = IntentCategory(intent)
    except ValueError:
        category = IntentCategory.CONCEPT_LEARNING

    return EvidenceProfile(
        intent=category,
        verified_citations=verified,
        verified_hops=hops,
        has_conflict=conflict,
        ambiguity_readings=ambiguity_readings,
        document_count=len(doc_ids),
        asks_mechanism=asks_mechanism,
        asks_comparison=asks_comparison,
        asks_relationship=asks_relationship,
        asks_prerequisite=asks_prerequisite,
        per_paper_claims=per_paper_claims,
        entity_count=entity_count,
        supported_subclaims=supported_subclaims,
        unsupported_subclaims=unsupported_subclaims,
        adjacent_verified=adjacent_verified,
    )


def mode_title(mode: ResponseMode | int) -> str:
    """Title for a mode, tolerant of an int arriving from a deserialised payload.

    ``ResponseMode(99)`` raises rather than returning a sentinel, so an unknown value has to
    be caught: a trace read back from a future release must render "Unknown mode", not crash
    the report that was meant to explain it.
    """
    try:
        return MODE_TITLES[ResponseMode(int(mode))]
    except (ValueError, TypeError):
        return "Unknown mode"


def has_numbered_template(mode: ResponseMode | int) -> bool:
    """True when the mode is rendered by one of T1-T10."""
    try:
        return ResponseMode(int(mode)) in NUMBERED_TEMPLATE_MODES
    except (ValueError, TypeError):
        return False
