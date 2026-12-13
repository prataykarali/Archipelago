"""Ask-signal tests: what the question asks for, and the evidence behind sub-claims.

Each producer test asserts the *distinction*, not just the positive: a mechanism question is
not merely "contains the word mechanism", a prerequisite framing displaces the relationship
reading, two named things are required before a comparison counts, and adjacency needs corpus
text rather than graph degree.
"""

from __future__ import annotations

from engine.intent_modes import profile_from_payload
from engine.response_policy import decide
from engine.signal_contract import EvidenceSignals, SignalStatus, unknown
from engine.signal_producers import derive_ask_signals, detect_adjacency, detect_ambiguity


def _payload(signals: EvidenceSignals, citations: int = 0) -> dict[str, object]:
    return {
        "signals": signals.to_payload(),
        "citations": [{"doc_id": f"docs/{i}"} for i in range(citations)],
        "verified_citation_count": citations,
    }


def _profile(query: str, *, citations: int, hops: int) -> object:
    signals = EvidenceSignals(
        ambiguity=unknown("ambiguity", "test"),
        conflict=unknown("conflict", "test"),
        asks=derive_ask_signals(query),
    )
    return profile_from_payload(
        _payload(signals, citations=citations), hops=hops, intent="concept_learning"
    )


def test_mechanism_requires_the_interrogative_not_the_noun() -> None:
    assert derive_ask_signals("How does multi-head attention work?")["mechanism"].is_actionable()
    assert not derive_ask_signals("What does the attention mechanism compute?")[
        "mechanism"
    ].is_actionable()


def test_two_thing_link_question_is_not_a_mechanism() -> None:
    asks = derive_ask_signals("How does softmax connect to the training objective?")
    assert not asks["mechanism"].is_actionable()


def test_chain_question_is_not_a_mechanism() -> None:
    asks = derive_ask_signals("Trace how attention leads to positional encodings.")
    assert not asks["mechanism"].is_actionable()


def test_comparison_counts_operands_by_conjunction() -> None:
    signal = derive_ask_signals("Compare BM25 and dense retrieval for ranking.")["comparison"]
    assert signal.is_actionable()
    assert isinstance(signal.value, dict) and signal.value["count"] == 2


def test_comparative_cue_with_one_operand_is_insufficient() -> None:
    signal = derive_ask_signals("Compare BM25 for ranking.")["comparison"]
    assert signal.status is SignalStatus.INSUFFICIENT
    assert signal.is_actionable() is False


def test_prerequisite_displaces_relationship() -> None:
    asks = derive_ask_signals("What background is needed before attempting transformers?")
    assert asks["prerequisite"].is_actionable()
    assert not asks["relationship"].is_actionable()


def test_synthesis_requires_a_reporting_verb() -> None:
    assert derive_ask_signals("What do the papers report about attention efficiency?")[
        "synthesis"
    ].is_actionable()
    assert not derive_ask_signals("Which concepts come before concurrency control?")[
        "synthesis"
    ].is_actionable()


def test_partial_support_needs_both_sides() -> None:
    """Shape taken from verify_claim_support's real output, not an invented one."""
    both = derive_ask_signals(
        "x", {"supported_markers": ["[S1]"], "unsupported_markers": ["[S2]"]}
    )["partial"]
    only = derive_ask_signals("x", {"supported_markers": ["[S1]"], "unsupported_markers": []})[
        "partial"
    ]
    assert both.is_actionable()
    assert both.value == {"supported": 1, "unsupported": 1}
    assert not only.is_actionable()


def test_partial_support_rejects_the_wrong_key_shape() -> None:
    """Guards the bug: the verifier never emits ``supported``/``unsupported``.

    Asserting the invented shape is what let a permanently-zero count pass testing, so a
    payload using those keys must produce no actionable signal.
    """
    wrong = derive_ask_signals("x", {"supported": ["a"], "unsupported": ["b"]})["partial"]
    assert not wrong.is_actionable()


def test_partial_support_ignores_incomplete_and_unassessed() -> None:
    """INCOMPLETE/UNASSESSED carry empty marker lists: absence of assessment is not a split."""
    for status in ("INCOMPLETE_UNVALIDATED", "UNASSESSED"):
        signal = derive_ask_signals(
            "x",
            {"status": status, "supported_markers": [], "unsupported_markers": []},
        )["partial"]
        assert not signal.is_actionable()


def test_adjacency_requires_corpus_text_not_graph_degree() -> None:
    corpus = [{"doc_id": "papers/a", "text_passage": "Quantization shrinks memory footprint."}]
    hit = detect_adjacency(["quantization", "paging"], corpus)
    assert hit.is_actionable() and hit.value["count"] == 1
    assert not detect_adjacency(["paging"], corpus).is_actionable()
    assert detect_adjacency(["paging"], []).status is SignalStatus.UNKNOWN
    assert detect_adjacency([], corpus).status is SignalStatus.UNKNOWN


def test_comparative_question_selects_comparative_mode() -> None:
    profile = _profile("Compare LoRA and QLoRA on memory cost.", citations=2, hops=1)
    assert profile.asks_comparison is True
    assert profile.entity_count >= 2
    assert decide(profile).mode == 4


def test_mechanism_question_selects_mechanism_mode_over_hop_count() -> None:
    profile = _profile(
        "Explain how a page table translates a virtual address.", citations=2, hops=3
    )
    assert profile.asks_mechanism is True
    assert decide(profile).mode == 2


def test_chain_question_still_lands_on_multi_hop() -> None:
    profile = _profile("Trace how attention leads to positional encodings.", citations=2, hops=2)
    assert profile.asks_mechanism is False
    assert decide(profile).mode == 3


def test_pronoun_only_question_enumerates_candidate_readings() -> None:
    """No topic is named, so the readings are the candidates. Asking which one is the answer."""
    signal = detect_ambiguity("What does it cost?", ["paging", "quantization", "sharding"])
    assert signal.is_actionable()
    assert isinstance(signal.value, dict)
    assert len(signal.value["readings"]) >= 2


def test_pronoun_with_no_candidates_stays_insufficient() -> None:
    signal = detect_ambiguity("What does it cost?", [])
    assert signal.status is SignalStatus.INSUFFICIENT
    assert signal.is_actionable() is False
