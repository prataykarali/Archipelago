"""The ten §11 response templates (T1-T10) and the §10 structure for modes 7 and 12.

Closure, which an earlier plan revision got wrong:

    T1 -> mode 1   T2 -> mode 2   T3 -> mode 3   T4 -> mode 4   T5 -> mode 5   T6 -> mode 6
    mode 7  -> §10 structure, **no numbered template**
    T7 -> mode 8   T8 -> mode 9   T9 -> mode 10  T10 -> mode 11
    mode 12 -> clarification prompt, **no numbered template**

T7 renders *evidence-qualified exploration* (mode 8), not prerequisites. Mixing those two up
is the defect this module's closure test exists to prevent.

These are **structural** templates: they state what sections an answer must contain and what
each section must be grounded in. They are not the 130 ``RES-*`` wording templates in
``engine/reply_templates.py``, which continue to control phrasing.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.intent_modes import ResponseMode


@dataclass(frozen=True, slots=True)
class Template:
    """A response skeleton.

    ``template_id`` is empty for modes 7 and 12 by design. ``sections`` are ordered headings.
    ``guidance`` is injected into the synthesis prompt, so it is written as an instruction to
    the writer, not as copy for the reader.
    """

    mode: ResponseMode
    template_id: str
    title: str
    sections: tuple[str, ...]
    guidance: str


TEMPLATES: dict[ResponseMode, Template] = {
    ResponseMode.FACTUAL_SINGLE: Template(
        ResponseMode.FACTUAL_SINGLE,
        "T1",
        "Single verified fact",
        ("Answer",),
        "One claim, one inline citation to the document that carries it. No preamble, no hedging, "
        "no invented specifics.",
    ),
    ResponseMode.MECHANISM: Template(
        ResponseMode.MECHANISM,
        "T2",
        "Mechanism",
        ("How it works", "Where it applies"),
        "Explain the mechanism from the cited source in the source's own terms, then state the "
        "scope in which it holds. Do not generalise beyond the cited text.",
    ),
    ResponseMode.MULTI_HOP: Template(
        ResponseMode.MULTI_HOP,
        "T3",
        "Evidence-bound multi-hop",
        ("Path", "Each step", "What the chain establishes"),
        "Walk the hop sequence, naming the concept at each step and citing the document that "
        "supports that step. A hop without its own citation must be dropped, not narrated.",
    ),
    ResponseMode.COMPARATIVE: Template(
        ResponseMode.COMPARATIVE,
        "T4",
        "Comparative",
        ("Comparison", "Where they differ", "Verdict"),
        "Compare on dimensions the sources actually address. Cite per entity. Where a dimension "
        "is evidenced for one side only, say so instead of filling the gap.",
    ),
    ResponseMode.CROSS_DOCUMENT: Template(
        ResponseMode.CROSS_DOCUMENT,
        "T5",
        "Cross-document synthesis",
        ("Per-source claims", "Synthesis", "Divergence"),
        "Attribute each claim to its own source before synthesising. Where sources answer the same "
        "question differently, report the divergence rather than averaging it away.",
    ),
    ResponseMode.RELATIONSHIP: Template(
        ResponseMode.RELATIONSHIP,
        "T6",
        "Relationship",
        ("Relationship", "Direction", "Evidence"),
        "State the relationship in the graph's own notation (A requires B, not A relates to B) and "
        "state its direction. A reversed edge is a reverse dependency, never forward support.",
    ),
    ResponseMode.PREREQUISITE: Template(
        ResponseMode.PREREQUISITE,
        "",
        "Prerequisite chain",
        ("Order", "Chain with evidence"),
        "Give the prerequisite order and the evidence for each link. §10 defines this structure "
        "rather than a numbered template, so do not emit a T-number for it.",
    ),
    ResponseMode.QUALIFIED_EXPLORATION: Template(
        ResponseMode.QUALIFIED_EXPLORATION,
        "T7",
        "Evidence-qualified exploration",
        ("What is not evidenced", "Verified adjacent concept", "How to proceed"),
        "Open by stating plainly that the corpus does not evidence what was asked. Then offer the "
        "verified adjacent concept with its citation. Never present the neighbour as an answer.",
    ),
    ResponseMode.PARTIAL_SUPPORT: Template(
        ResponseMode.PARTIAL_SUPPORT,
        "T8",
        "Partly supported",
        ("Supported", "Not supported", "What would settle it"),
        "Separate the sub-claims that are cited from those that are not. Never let a supported "
        "sub-claim lend credibility to an unsupported one in the same paragraph.",
    ),
    ResponseMode.CONFLICT: Template(
        ResponseMode.CONFLICT,
        "T9",
        "Conflicting sources",
        ("Disagreement", "Each position with source", "Resolution status"),
        "Name the disagreement, give each position its citation, and state whether the corpus "
        "resolves it. Do not pick a winner the sources do not support.",
    ),
    ResponseMode.ABSTENTION: Template(
        ResponseMode.ABSTENTION,
        "T10",
        "Abstention",
        ("Not in the corpus", "Closest verified neighbour", "What to try"),
        "Abstain explicitly: the held corpus does not support an answer. Offer the closest "
        "verified neighbour if one exists. Never synthesise an answer to avoid abstaining.",
    ),
    ResponseMode.CLARIFICATION: Template(
        ResponseMode.CLARIFICATION,
        "",
        "Clarification",
        ("Ambiguity", "Candidate readings", "One question"),
        "Name the ambiguity, list the plausible readings, and ask exactly one question that would "
        "disambiguate. Do not answer any of the readings yet.",
    ),
}


def template_for(mode: ResponseMode | int) -> Template:
    """Structure for a mode. Unknown values fall back to abstention rather than inventing one."""
    try:
        return TEMPLATES[ResponseMode(int(mode))]
    except (ValueError, TypeError, KeyError):
        return TEMPLATES[ResponseMode.ABSTENTION]


def template_id_for(mode: ResponseMode | int) -> str:
    """``T1``-``T10`` for the modes that own one; empty string for modes 7 and 12."""
    return template_for(mode).template_id


def guidance_for(mode: ResponseMode | int) -> str:
    """Prompt fragment describing the required structure for this mode."""
    template = template_for(mode)
    headings = " | ".join(template.sections)
    return f"Structure the answer as: {headings}. {template.guidance}"


def templates_by_id() -> dict[str, ResponseMode]:
    """Inverse map of the numbered templates, for the closure test and for trace auditing."""
    return {
        template.template_id: template.mode
        for template in TEMPLATES.values()
        if template.template_id
    }
