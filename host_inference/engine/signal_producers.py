"""Producers for the Batch-1 signals: under-specified reference and evidence-bound conflict.

Both are deliberately narrow. A detector that guesses produces a mode change nobody can
defend, and the whole point of reopening this was to stop modes activating on signals that
are not really there. So each detector has one job, one origin, and an explicit verdict for
the case where it cannot tell.
"""

from __future__ import annotations

from collections.abc import Sequence
import re
from typing import Any

from .signal_contract import (
    Signal,
    SignalBasis,
    SignalStatus,
    SignalValidation,
    absent,
    present,
    unknown,
)
from .source_conflicts import opposing_papers

ORIGIN_AMBIGUITY = "engine.signal_producers.detect_ambiguity"
ORIGIN_CONFLICT = "engine.signal_producers.detect_conflict"

# The shape of a reference that cannot resolve inside the question itself: a pronoun with no
# antecedent, or a definite generic ("the tree", "the two of them"). This recognises the
# shape, not every vague phrase — "What is a B+ tree?" is specific and must not match.
_UNDERSPECIFIED = re.compile(
    r"\b(?:it|them|they|this|that|these|those)\b"
    r"|\b(?:the|these|those)\s+(?:two|three|former|latter)\b"
    r"|\bthe\s+[a-z][a-z0-9+-]{1,24}\s*[.?!]*\s*$",
    re.I,
)
# Hyphens are part of the token: "SST-2" and "cifar-10" are single condition names, and
# splitting them at the hyphen silently empties the condition set and turns a "different
# conditions" verdict into "cannot tell".
_WORD = re.compile(r"[a-z0-9][a-z0-9+-]+", re.I)
_HEAD_STOP = frozenset({"explain", "compare", "describe", "what", "which", "does", "cost"})
# A reference made only of these names nothing: the readings have to come from the candidates.
_PRONOUNS = frozenset(
    {"it", "them", "they", "this", "that", "these", "those", "two", "former", "latter"}
)

# Named conditions. Two papers may only be called contradictory when they were measured
# under a condition that can be shown to be the same one.
CONDITION_TOKENS = frozenset(
    {
        "imagenet",
        "cifar",
        "cifar-10",
        "cifar-100",
        "sst-2",
        "sst2",
        "mnli",
        "qqp",
        "qnli",
        "glue",
        "superglue",
        "squad",
        "squad2",
        "hotpotqa",
        "naturalquestions",
        "wikitext",
        "mmlu",
        "hellaswag",
        "arc",
        "boolq",
        "coco",
        "msmarco",
        "ms-marco",
        "beir",
        "trec",
        "bert",
        "roberta",
        "gpt-3",
        "gpt-4",
        "llama",
        "llama-2",
        "t5",
        "resnet",
        "vit",
        "clip",
        "dpr",
        "bm25",
        "colbert",
    }
)


def _words(text: str) -> list[str]:
    return [w.casefold() for w in _WORD.findall(text or "")]


def _passage(source: dict[str, Any]) -> str:
    """The claim text, under whichever key the caller's stage happens to use."""
    for key in ("text_passage", "snippet", "quote", "excerpt", "text"):
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def detect_ambiguity(
    query: str,
    candidate_labels: Sequence[str] = (),
    *,
    disambiguating: Sequence[str] = (),
) -> Signal:
    """Decide whether the question has two or more live readings.

    ``candidate_labels`` are the concepts retrieval can offer for the reference;
    ``disambiguating`` are the labels evidence is actually bound to. Two readings plus bound
    evidence is not ambiguity — the evidence answers the question — so that returns FALSE.
    """
    text = " ".join((query or "").split())
    if not text:
        return unknown("ambiguity", ORIGIN_AMBIGUITY, "empty question")

    match = _UNDERSPECIFIED.search(text)
    if not match:
        return absent(
            "ambiguity",
            ORIGIN_AMBIGUITY,
            "the question carries its own referent",
            basis=SignalBasis.INTENT,
        )

    reference = match.group(0)
    head = next((w for w in reversed(_words(reference)) if w not in _HEAD_STOP), "")

    # A pronoun names nothing at all. Where the question supplies no topic, the readings are
    # the candidate concepts themselves — that is an enumeration, not a guess: "What does it
    # cost?" could be about any of them, and asking which is the only honest answer.
    if head in _PRONOUNS or not head:
        pool = sorted({label for label in candidate_labels if label.strip()})
        if len(pool) >= 2:
            return present(
                "ambiguity",
                ORIGIN_AMBIGUITY,
                f"{reference!r} names no topic and {len(pool)} candidate concept(s) exist",
                basis=SignalBasis.INTENT,
                value={"reference": reference, "readings": pool[:4]},
                refs=tuple(pool[:4]),
            )
        return Signal(
            name="ambiguity",
            status=SignalStatus.INSUFFICIENT,
            basis=SignalBasis.INTENT,
            origin=ORIGIN_AMBIGUITY,
            validation=SignalValidation.UNVALIDATED,
            rationale=(
                f"{reference!r} names no topic and only {len(pool)} candidate concept(s) "
                "exist, so no second reading can be shown"
            ),
            value={"reference": reference, "readings": pool},
        )
    bound = {b.casefold() for b in disambiguating}
    readings = sorted(
        {
            label
            for label in candidate_labels
            if label and head and head in {w.casefold() for w in _words(label)}
        }
    )

    if len(readings) >= 2:
        resolved = [r for r in readings if r.casefold() in bound]
        if resolved:
            return Signal(
                name="ambiguity",
                status=SignalStatus.FALSE,
                basis=SignalBasis.INTENT,
                origin=ORIGIN_AMBIGUITY,
                validation=SignalValidation.VALIDATED,
                rationale=(
                    f"two readings exist for {reference!r} ({readings[0]!r}, {readings[1]!r}) "
                    f"but evidence is bound to {resolved[0]!r}"
                ),
                value={"reference": reference, "readings": readings, "resolved_by": resolved[0]},
                refs=tuple(readings),
            )
        return Signal(
            name="ambiguity",
            status=SignalStatus.PRESENT,
            basis=SignalBasis.INTENT,
            origin=ORIGIN_AMBIGUITY,
            validation=SignalValidation.VALIDATED,
            rationale=(
                f"{reference!r} could mean {readings[0]!r} or {readings[1]!r}, and no evidence "
                "in the turn resolves it"
            ),
            value={"reference": reference, "readings": readings},
            refs=tuple(readings),
        )

    if len(readings) == 1:
        return Signal(
            name="ambiguity",
            status=SignalStatus.FALSE,
            basis=SignalBasis.INTENT,
            origin=ORIGIN_AMBIGUITY,
            validation=SignalValidation.VALIDATED,
            rationale=f"only one concept matches {reference!r}: {readings[0]!r}",
            value={"reference": reference, "readings": readings},
            refs=tuple(readings),
        )

    return Signal(
        name="ambiguity",
        status=SignalStatus.INSUFFICIENT,
        basis=SignalBasis.INTENT,
        origin=ORIGIN_AMBIGUITY,
        validation=SignalValidation.UNVALIDATED,
        rationale=(
            f"{reference!r} is under-specified, but no candidate concept matches {head!r}, so "
            "the readings cannot be enumerated"
        ),
        value={"reference": reference, "head": head, "readings": []},
    )


def detect_conflict(sources: Sequence[dict[str, Any]] = ()) -> Signal:
    """Decide whether two sources genuinely contradict each other.

    ``source_conflicts.opposing_papers`` finds opposite directions on a shared metric. That
    is necessary and not sufficient: the same metric under different named conditions is two
    results, not a contradiction. So a pair is only actionable when the condition is the
    same one, FALSE when the conditions are named and differ, and INSUFFICIENT when no
    condition is named at all.
    """
    material = [s for s in sources if isinstance(s, dict)]
    if not material:
        return unknown("conflict", ORIGIN_CONFLICT, "no sources to compare")

    pair = opposing_papers(material)
    if pair is None:
        return absent(
            "conflict",
            ORIGIN_CONFLICT,
            f"{len(material)} source(s) screened, no opposing direction on a shared metric",
            basis=SignalBasis.EVIDENCE,
            refs=tuple(str(s.get("doc_id")) for s in material if s.get("doc_id"))[:8],
        )

    metric, first, second = pair
    first_conditions = set(_words(_passage(first))) & CONDITION_TOKENS
    second_conditions = set(_words(_passage(second))) & CONDITION_TOKENS
    shared = first_conditions & second_conditions
    doc_a, doc_b = str(first.get("doc_id") or ""), str(second.get("doc_id") or "")

    if shared:
        condition = sorted(shared)[0]
        return Signal(
            name="conflict",
            status=SignalStatus.PRESENT,
            basis=SignalBasis.EVIDENCE,
            origin=ORIGIN_CONFLICT,
            validation=SignalValidation.VALIDATED,
            rationale=(
                f"{doc_a} and {doc_b} report opposite directions for {metric} under the same "
                f"condition ({condition})"
            ),
            value={
                "metric": metric,
                "doc_a": doc_a,
                "doc_b": doc_b,
                "condition": condition,
            },
            refs=(doc_a, doc_b),
        )

    if first_conditions and second_conditions:
        return Signal(
            name="conflict",
            status=SignalStatus.FALSE,
            basis=SignalBasis.EVIDENCE,
            origin=ORIGIN_CONFLICT,
            validation=SignalValidation.VALIDATED,
            rationale=(
                f"opposite directions for {metric}, but under different named conditions "
                f"({sorted(first_conditions)[0]} vs {sorted(second_conditions)[0]}): two "
                "results, not a contradiction"
            ),
            value={
                "metric": metric,
                "doc_a": doc_a,
                "doc_b": doc_b,
                "conditions": [sorted(first_conditions), sorted(second_conditions)],
            },
            refs=(doc_a, doc_b),
        )

    return Signal(
        name="conflict",
        status=SignalStatus.INSUFFICIENT,
        basis=SignalBasis.EVIDENCE,
        origin=ORIGIN_CONFLICT,
        validation=SignalValidation.UNVALIDATED,
        rationale=(
            f"opposite directions for {metric} in {doc_a} and {doc_b}, but the condition is "
            "not named in at least one passage, so comparability cannot be established"
        ),
        value={"metric": metric, "doc_a": doc_a, "doc_b": doc_b},
        refs=(doc_a, doc_b),
    )


# --- ask signals ---------------------------------------------------------------------

ORIGIN_ASKS = "engine.signal_producers.derive_ask_signals"
ORIGIN_ADJACENT = "engine.signal_producers.detect_adjacency"

# "How does X work" asks for a mechanism; "What does the attention mechanism compute" merely
# contains the noun, so only the interrogative and the internal-structure words count.
# "How does X work" and "explain how a page table translates" both ask for a mechanism.
# "How well / how many / how long does X perform" asks about degree or evidence strength, so
# the interrogative is matched unless an adverb of degree follows it. Requiring an auxiliary
# instead rejected the perfectly ordinary "how a page table translates" form.
_MECHANISM = re.compile(
    r"\bhow\b(?!\s+(?:well|many|much|long|often|far|fast|quickly|soon)\b)"
    r"|\b(?:mechanics|internals?|work together)\b",
    re.I,
)
# "Trace how X leads to Y" is a hop chain, not a mechanism question, even though it says how.
_CHAIN = re.compile(r"\b(trace|path|leads? to|chain|sequence|step by step|from \w+ to)\b", re.I)
# "How does softmax connect to the objective" names two things and asks how they meet: that is
# a hop chain, not a mechanism of one concept. These link words veto the mechanism reading
# without on their own being strong enough to claim the relationship mode.
_WEAK_LINK = re.compile(r"\b(connect\w*|link\w*|bridge\w*|relate[sd]?|relating)\b", re.I)
_COMPARE = re.compile(
    r"\b(compare|comparison|versus|vs\.?|differences?|differ|contrast|better than)\b", re.I
)
# Only an explicit relation noun or dependency verb claims the relationship mode. The verb
# "connect" is deliberately absent: "how does X connect to Y" is a chain between two things
# and belongs to multi-hop, whereas "the relationship between X and Y" is a relationship.
_RELATION = re.compile(
    r"\b(relationship|related|relate|connection|interaction|require[sd]?|"
    r"need[sd]?|depend[s]?)\b",
    re.I,
)
_PREREQUISITE = re.compile(
    r"\b(before|prerequisite|background|foundations?|fundamentals?|come before|prepare|prior to)\b",
    re.I,
)
_SYNTHESIS = re.compile(r"\b(synthesi[sz]e|synthesis|survey|surveyed|studies|papers?)\b", re.I)
_REPORTS = re.compile(
    r"\b(reports?|reported|finds?|found|shows?|shown|each|agree|disagree)\b", re.I
)
_ENTITY = re.compile(r"\b[A-Z][A-Za-z0-9+.-]{1,}\b")
_CONJUNCTION = re.compile(r"\b(and|versus|vs\.?|or)\b", re.I)
_ENTITY_STOP = frozenset(
    {
        "compare",
        "explain",
        "what",
        "who",
        "how",
        "which",
        "does",
        "do",
        "is",
        "are",
        "the",
        "trace",
        "describe",
        "synthesise",
        "synthesize",
        "both",
        "all",
        "between",
    }
)


def _ask(name: str, asked: bool, rationale: str) -> Signal:
    """An ask-flag: PRESENT when the question asks for it, ABSENT when it does not.

    ABSENT here means "this question is not that kind of question", which is a useful fact
    and not a failure — it is validated because the cue list was actually consulted.
    """
    if asked:
        return present(name, ORIGIN_ASKS, rationale, basis=SignalBasis.INTENT)
    return absent(name, ORIGIN_ASKS, rationale, basis=SignalBasis.INTENT)


def derive_ask_signals(query: str, claim_support: object = None) -> dict[str, Signal]:
    """What the question asks for, and how the answer's sub-claims fared.

    Intent signals come from the question alone (``basis=INTENT``); partial support comes
    from ``verify_claim_support``'s output (``basis=EVIDENCE``). Keeping them apart is what
    lets the policy say "this asks for a comparison" without ever implying the comparison
    has evidence behind it.
    """
    text = " ".join((query or "").split())
    asks: dict[str, Signal] = {}

    wants_chain = bool(_CHAIN.search(text))
    weak_link = bool(_WEAK_LINK.search(text))
    wants_comparison = bool(_COMPARE.search(text))
    wants_mechanism = (
        bool(_MECHANISM.search(text)) and not wants_chain and not weak_link and not wants_comparison
    )
    wants_prerequisite = bool(_PREREQUISITE.search(text))
    wants_relationship = bool(_RELATION.search(text)) and not wants_prerequisite
    wants_synthesis = bool(_SYNTHESIS.search(text)) and bool(_REPORTS.search(text))

    entities = sorted(
        {
            token
            for token in _ENTITY.findall(text)
            if token.casefold() not in _ENTITY_STOP and len(token) > 1
        }
    )
    conjunction = bool(_CONJUNCTION.search(text))
    # "Compare BM25 and dense retrieval" names two things; only one is capitalised. The
    # conjunction is the signal that two operands exist, so it counts without inventing a
    # name for the second one.
    entity_count = len(entities) if len(entities) >= 2 else (2 if conjunction else len(entities))

    asks["mechanism"] = _ask(
        "mechanism",
        wants_mechanism,
        f"chain cue present={wants_chain}; mechanism asked={wants_mechanism}",
    )
    asks["prerequisite"] = _ask(
        "prerequisite", wants_prerequisite, f"prerequisite framing present={wants_prerequisite}"
    )
    asks["relationship"] = _ask(
        "relationship",
        wants_relationship,
        f"relation cue present={bool(_RELATION.search(text))}; prerequisite takes precedence={wants_prerequisite}",
    )
    asks["synthesis"] = _ask(
        "synthesis", wants_synthesis, f"cross-document synthesis asked={wants_synthesis}"
    )

    if not wants_comparison:
        asks["comparison"] = absent(
            "comparison", ORIGIN_ASKS, "no comparative cue", basis=SignalBasis.INTENT
        )
    elif entity_count >= 2:
        asks["comparison"] = present(
            "comparison",
            ORIGIN_ASKS,
            f"comparative cue with {entity_count} operand(s)",
            basis=SignalBasis.INTENT,
            value={"entities": entities, "count": entity_count},
            refs=tuple(entities),
        )
    else:
        # A comparative cue naming one thing is not a comparison yet.
        asks["comparison"] = Signal(
            name="comparison",
            status=SignalStatus.INSUFFICIENT,
            basis=SignalBasis.INTENT,
            origin=ORIGIN_ASKS,
            validation=SignalValidation.UNVALIDATED,
            rationale=f"comparative cue but only {entity_count} operand(s) found",
            value={"entities": entities, "count": entity_count},
        )

    supported, unsupported = _claim_counts(claim_support)
    # A majority-deficient answer is a partial-support answer; a minority gap is a note on an
    # otherwise backed answer, not a different shape. Without this threshold "some supported,
    # some not" was true of almost every live turn (the marker test is lexical and strict), so
    # row 5 swallowed six lower rows. The rule is stated without reference to any one query.
    if supported > 0 and unsupported > 0 and unsupported >= supported:
        asks["partial"] = present(
            "partial",
            ORIGIN_ASKS,
            f"{supported} supported and {unsupported} unsupported sub-claim(s)",
            basis=SignalBasis.EVIDENCE,
            value={"supported": supported, "unsupported": unsupported},
        )
    else:
        asks["partial"] = absent(
            "partial",
            ORIGIN_ASKS,
            f"{supported} supported, {unsupported} unsupported sub-claim(s): nothing split",
            basis=SignalBasis.EVIDENCE,
        )

    return asks


def _claim_counts(claim_support: object) -> tuple[int, int]:
    """Supported/unsupported marker counts from ``verify_claim_support``.

    The verifier's keys are ``supported_markers`` / ``unsupported_markers``. This read
    ``supported`` / ``unsupported``, which no branch emits, so both counts were always zero
    and partial support could never fire on a live turn — a wrong-key bug that a test
    asserting the invented shape could not catch.
    """
    if not isinstance(claim_support, dict):
        return (0, 0)
    supported = claim_support.get("supported_markers")
    unsupported = claim_support.get("unsupported_markers")
    return (
        len(supported) if isinstance(supported, list) else 0,
        len(unsupported) if isinstance(unsupported, list) else 0,
    )


def detect_adjacency(
    related_labels: Sequence[str] = (), passages: Sequence[dict[str, Any]] = ()
) -> Signal:
    """Count graph neighbours the corpus actually contains text about.

    Graph connectivity on its own is not evidence: a neighbour only counts once some indexed
    passage talks about it. A label with no passage behind it is dropped, not assumed.
    """
    labels = [label.strip() for label in related_labels if label and label.strip()]
    if not labels:
        return unknown("adjacent", ORIGIN_ADJACENT, "no related concepts for this anchor")
    if not passages:
        return unknown("adjacent", ORIGIN_ADJACENT, "no corpus passages loaded")

    corpus = " ".join(_passage(row) for row in passages).casefold()
    verified = [label for label in labels if len(label) > 2 and label.casefold() in corpus]
    if verified:
        return present(
            "adjacent",
            ORIGIN_ADJACENT,
            f"{len(verified)} of {len(labels)} related concept(s) appear in the corpus",
            basis=SignalBasis.EVIDENCE,
            value={"count": len(verified), "labels": verified[:8]},
            refs=tuple(verified[:8]),
        )
    return absent(
        "adjacent",
        ORIGIN_ADJACENT,
        f"none of {len(labels)} related concept(s) appear in any indexed passage",
        basis=SignalBasis.EVIDENCE,
    )
