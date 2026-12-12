"""Day 6 §1/§3/§14 — the post-generation scrubber.

The scrubber has one licence: remove a citation that is outside the closed registry, reword
"passage" jargon, and refuse to ship what it cannot repair. It must never invent a citation,
never rewrite a factual claim, and never silently truncate an answer.
"""

from __future__ import annotations

from engine.response_scrubber import (
    ScrubOutcome,
    retained_citations,
    scrub,
)
import pytest

REGISTRY = {"papers/Vaswani2017_Attention_Is_All_You_Need.pdf", "textbooks/Deisenroth_Math_For_ML.pdf"}

GOOD_TEXT = (
    "Attention computes a weighted sum over the input sequence, which is the mechanism "
    "described in the cited paper [S1]. It applies to sequence transduction tasks."
)


def test_clean_answer_is_accepted_unchanged() -> None:
    result = scrub(GOOD_TEXT, [{"doc_id": "papers/Vaswani2017_Attention_Is_All_You_Need.pdf"}], REGISTRY)
    assert result.outcome is ScrubOutcome.ACCEPTED
    assert result.text == GOOD_TEXT
    assert result.removed == ()
    assert not result.changed


def test_out_of_registry_citation_is_removed_and_reported() -> None:
    """§3: the Library is a closed world; generated text must not re-open it."""
    citations = [
        {"doc_id": "papers/Vaswani2017_Attention_Is_All_You_Need.pdf"},
        {"doc_id": "papers/some_book_we_do_not_hold.pdf"},
    ]
    result = scrub(GOOD_TEXT, citations, REGISTRY)
    assert result.outcome is ScrubOutcome.REPAIRED
    assert result.removed == ("papers/some_book_we_do_not_hold.pdf",)
    assert any("outside the closed registry" in reason for reason in result.reasons)


def test_passage_jargon_is_rewritten() -> None:
    text = (
        "The system retrieves passages from the index and ranks each passage before "
        "answering the question with the selected source."
    )
    result = scrub(text, [{"doc_id": "papers/Vaswani2017_Attention_Is_All_You_Need.pdf"}], REGISTRY)
    assert result.outcome is ScrubOutcome.REPAIRED
    assert "passage" not in result.text.lower()
    assert "sources" in result.text.lower() or "source" in result.text.lower()
    assert any("'passage' occurrence" in reason for reason in result.reasons)


def test_real_document_titles_are_protected_from_rewriting() -> None:
    """A published title is not jargon; rewriting it would falsify a citation."""
    title = "Dense Passage Retrieval for Open-Domain Question Answering (Karpukhin et al., 2020)"
    text = f"{title} introduces a dual-encoder retriever that answers questions from a corpus of documents and sources."
    result = scrub(
        text,
        [{"doc_id": "papers/Vaswani2017_Attention_Is_All_You_Need.pdf"}],
        REGISTRY,
        protected_titles=[title],
    )
    assert title in result.text, "the catalogue title must survive verbatim"


def test_uncited_claim_is_unrepairable_and_text_is_not_weakened() -> None:
    """Repairing this would mean inventing a source, so the scrubber refuses instead."""
    result = scrub(GOOD_TEXT, [], REGISTRY, uncited_claims=2)
    assert result.outcome is ScrubOutcome.UNREPAIRABLE
    assert result.text == GOOD_TEXT
    assert any("uncited claim" in reason for reason in result.reasons)


def test_empty_answer_is_unrepairable() -> None:
    result = scrub("   ", [], REGISTRY)
    assert result.outcome is ScrubOutcome.UNREPAIRABLE
    assert any("shorter than" in reason for reason in result.reasons)


def test_min_length_is_configurable_for_short_wording_modes() -> None:
    """A clarification prompt is legitimately brief; the threshold must be adjustable."""
    result = scrub("Which do you mean?", [], REGISTRY, min_answer_chars=10)
    assert result.outcome is ScrubOutcome.ACCEPTED


def test_citation_without_an_identifier_is_kept_not_dropped() -> None:
    """Dropping an unparseable citation would be a silent data loss."""
    result = scrub(GOOD_TEXT, [{"title": "untitled record"}], REGISTRY)
    assert result.removed == ()
    assert result.outcome is ScrubOutcome.ACCEPTED


def test_scrubber_never_adds_a_citation() -> None:
    citations = [{"doc_id": "papers/some_book_we_do_not_hold.pdf"}]
    result = scrub(GOOD_TEXT, citations, REGISTRY)
    assert retained_citations(citations, REGISTRY) == []
    assert result.removed  # removed, never replaced with something invented


def test_retained_citations_preserves_registry_order() -> None:
    citations = [
        {"doc_id": "textbooks/Deisenroth_Math_For_ML.pdf"},
        {"doc_id": "papers/absent.pdf"},
        {"doc_id": "papers/Vaswani2017_Attention_Is_All_You_Need.pdf"},
    ]
    kept = retained_citations(citations, REGISTRY)
    assert [c["doc_id"] for c in kept] == [
        "textbooks/Deisenroth_Math_For_ML.pdf",
        "papers/Vaswani2017_Attention_Is_All_You_Need.pdf",
    ]


@pytest.mark.parametrize("word", ["Passage", "passages", "PASSAGES"])
def test_jargon_rewrite_is_case_insensitive(word: str) -> None:
    text = f"The {word} retrieved from the index is ranked before the answer is written out in full."
    result = scrub(text, [{"doc_id": "papers/Vaswani2017_Attention_Is_All_You_Need.pdf"}], REGISTRY)
    assert word.lower() not in result.text.lower()
