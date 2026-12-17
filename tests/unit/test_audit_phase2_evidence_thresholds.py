"""Audit phase-2 regression tests: hybrid calibration, Gate-4 fail-closed, dedup key, thresholds.

Covers fixes F1-F4 for ``engine/evidence_selection.py`` and
``engine/stages/qualify_gate.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from engine import evidence_selection  # noqa: E402
from engine.envelope import QueryPlan, RetrievalOutcome  # noqa: E402
from engine.evidence_selection import (  # noqa: E402
    THRESHOLDS as ES_THRESHOLDS,
    THRESHOLD_VERSION as ES_THRESHOLD_VERSION,
    _hybrid_scores_by_index,
)
from engine.stages import qualify_gate  # noqa: E402
from engine.stages.qualify_gate import (  # noqa: E402
    THRESHOLDS as QG_THRESHOLDS,
    THRESHOLD_VERSION as QG_THRESHOLD_VERSION,
    qualify_candidates,
)

pytestmark = pytest.mark.unit


@dataclass
class _Hit:
    passage: dict[str, Any]
    score: float


@dataclass
class _Result:
    hits: list[_Hit]
    method: str = "bm25_lexical"


class _FixedScoreRetriever:
    """Returns the given (passage, score) hits verbatim, in order."""

    def __init__(self, passages: list[dict[str, Any]], scores: list[float]) -> None:
        self._passages = passages
        self._scores = scores

    def retrieve(self, query: str, top_k: int = 10, allowed_indices=None) -> _Result:
        hits = [
            _Hit(passage=p, score=s)
            for idx, (p, s) in enumerate(zip(self._passages, self._scores))
            if allowed_indices is None or idx in allowed_indices
        ]
        return _Result(hits=hits)


class _Catalog:
    def __init__(self, passages: list[dict[str, Any]], retriever: Any) -> None:
        self.passages = passages
        self._retriever = retriever

    def get_retriever(self):
        return self._retriever


def _plan() -> QueryPlan:
    return QueryPlan(raw_query="learned indexes", normalized_query="learned indexes")


def _candidate(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "doc_id": "papers/example2018_learned_indexes.pdf",
        "source_id": "example2018",
        "doc_title": "The Case for Learned Index Structures",
        "chunk_id": "p_ex_1",
        "page_number": 3,
        "text_passage": "Learned indexes replace B-tree search by learning key positions.",
        "retrieval_score": 9.0,
        "domain": "Database Systems",
    }
    base.update(overrides)
    return base


# --- F1: hybrid normalization uses a fixed calibration, not the in-result max ---


def test_low_absolute_top_score_does_not_get_full_hybrid_weight() -> None:
    """A top hit below the calibration level must not earn the full rank weight."""
    passages = [
        {"doc_id": "d1", "text": "alpha passage"},
        {"doc_id": "d2", "text": "beta passage"},
    ]
    calibration = ES_THRESHOLDS["hybrid_score_calibration"]
    rank_weight = ES_THRESHOLDS["hybrid_rank_weight"]
    # 2.4 is the old code's in-result max: it used to normalize to a perfect 1.0.
    assert 0.0 < 2.4 < calibration

    catalog = _Catalog(passages, _FixedScoreRetriever(passages, [2.4, 0.1]))
    scores, _method = _hybrid_scores_by_index(catalog, passages, "alpha beta", {0, 1}, 3)

    top_weight = scores[0]
    assert top_weight < rank_weight
    expected = min(2.4 / calibration, 1.0) * rank_weight
    assert top_weight == pytest.approx(expected)
    # Monotonic and bounded.
    assert 0.0 <= scores[1] < top_weight <= rank_weight


def test_hybrid_scores_monotonic_and_bounded_for_strong_hits() -> None:
    """Scores above calibration clamp at the full weight; ordering is preserved."""
    passages = [
        {"doc_id": "d1", "text": "alpha passage"},
        {"doc_id": "d2", "text": "beta passage"},
    ]
    rank_weight = ES_THRESHOLDS["hybrid_rank_weight"]
    catalog = _Catalog(passages, _FixedScoreRetriever(passages, [9.5, 4.0]))
    scores, _method = _hybrid_scores_by_index(catalog, passages, "alpha beta", {0, 1}, 3)
    assert scores[0] == pytest.approx(rank_weight)
    assert 0.0 <= scores[1] <= rank_weight
    assert scores[1] <= scores[0]


# --- F2: Gate-4 fails closed on missing or zero retrieval_score ---


def test_missing_retrieval_score_fails_gate4() -> None:
    outcome = RetrievalOutcome(
        ok=True,
        retrieval_method="bm25_lexical",
        candidates=[
            _candidate(retrieval_score=None, chunk_id="p_ex_missing"),
            _candidate(),
        ],
    )
    qualified = qualify_candidates(_plan(), outcome)
    assert len(qualified) == 1
    assert qualified[0].passage_id == "p_ex_1"
    assert "G4:score_ok" in qualified[0].gate_notes


def test_zero_retrieval_score_fails_gate4() -> None:
    outcome = RetrievalOutcome(
        ok=True,
        retrieval_method="bm25_lexical",
        candidates=[_candidate(retrieval_score=0.0)],
    )
    assert qualify_candidates(_plan(), outcome) == []


def test_missing_and_zero_scores_fail_gate4_even_with_zero_floor() -> None:
    """Fail-closed: a permissive score_floor must not admit unscorable candidates."""
    outcome = RetrievalOutcome(
        ok=True,
        retrieval_method="bm25_lexical",
        candidates=[
            _candidate(retrieval_score=None, chunk_id="p_ex_missing"),
            _candidate(retrieval_score=0.0, chunk_id="p_ex_zero"),
            _candidate(retrieval_score=7.5, chunk_id="p_ex_ok"),
        ],
    )
    qualified = qualify_candidates(_plan(), outcome, score_floor=0.0)
    assert [item.passage_id for item in qualified] == ["p_ex_ok"]


# --- F4: Gate-8 dedup key agrees with evidence_selection ---


_LEGACY_PREFIX = (
    "Shared prefix passage text that easily exceeds one hundred and twenty "
    "characters so the legacy coarse key would collide the two chunks together. "
)
assert len(_LEGACY_PREFIX) >= 120


def test_distinct_chunks_same_page_same_prefix_both_kept() -> None:
    cand_a = _candidate(chunk_id="p_ex_1", text_passage=_LEGACY_PREFIX + "Alpha suffix detail one.")
    cand_b = _candidate(chunk_id="p_ex_2", text_passage=_LEGACY_PREFIX + "Beta suffix detail two.")
    outcome = RetrievalOutcome(
        ok=True,
        retrieval_method="bm25_lexical",
        candidates=[cand_a, cand_b],
    )
    qualified = qualify_candidates(_plan(), outcome)
    assert [item.passage_id for item in qualified] == ["p_ex_1", "p_ex_2"]


def test_distinct_texts_without_chunk_id_both_kept_via_hash_fallback() -> None:
    cand_a = _candidate(chunk_id="", text_passage=_LEGACY_PREFIX + "Alpha suffix detail one.")
    cand_b = _candidate(chunk_id="", text_passage=_LEGACY_PREFIX + "Beta suffix detail two.")
    outcome = RetrievalOutcome(
        ok=True,
        retrieval_method="bm25_lexical",
        candidates=[cand_a, cand_b],
    )
    qualified = qualify_candidates(_plan(), outcome)
    assert len(qualified) == 2
    assert len({item.text for item in qualified}) == 2


# --- F3: thresholds are versioned and values unchanged ---


def test_threshold_registries_values_unchanged() -> None:
    assert ES_THRESHOLD_VERSION == "evidence-selection-thresholds-v1"
    assert QG_THRESHOLD_VERSION == "qualify-gate-thresholds-v1"
    assert ES_THRESHOLDS == {
        "max_anchor_citations": 3,
        "min_passage_chars": 40,
        "single_word_line_min_lines": 8,
        "single_word_line_ratio": 0.6,
        "index_entry_min_hits": 4,
        "bib_year_min_hits": 3,
        "source_overlap_weight": 10,
        "source_later_page_bonus": 2,
        "canonical_paper_bonus": 50,
        "unique_chunk_bonus": 15,
        "hf_resolvable_bonus": 30,
        "unresolvable_doc_penalty": -30,
        "toc_index_doc_penalty": -50,
        "raw_upload_penalty": -25,
        "low_signal_penalty": -40,
        "domain_mismatch_penalty": -120,
        "paging_intro_fluff_penalty": -45,
        "extra_passage_min_overlap": 2,
        "secondary_concept_min_overlap": 2,
        "text_dedup_prefix_len": 160,
        "catalog_token_weight": 4,
        "catalog_concept_weight": 2,
        "catalog_phrase_bonus": 12,
        "catalog_min_score": 8,
        "catalog_min_distinctive_tokens": 2,
        "catalog_passage_char_limit": 700,
        "hybrid_rank_weight": 20.0,
        "hybrid_score_calibration": 3.0,
        "graph_indep_min_coverage": 0.34,
        "wildcard_domain_min_coverage": 0.45,
        "wildcard_domain_min_tokens": 3,
        "wildcard_domain_min_score": 28.0,
        "explanatory_passage_bonus": 10,
        "intro_section_penalty": -35,
        "non_body_class_penalty": -45,
    }
    assert QG_THRESHOLDS == {
        "default_score_floor": 6.0,
        "max_citations_per_source": 2,
    }
    # Module-level aliases resolve through the registries.
    assert evidence_selection.HYBRID_RANK_WEIGHT == ES_THRESHOLDS["hybrid_rank_weight"]
    assert evidence_selection.HYBRID_SCORE_CALIBRATION == ES_THRESHOLDS["hybrid_score_calibration"]
    assert evidence_selection.MAX_ANCHOR_CITATIONS == ES_THRESHOLDS["max_anchor_citations"]
    assert qualify_gate.DEFAULT_SCORE_FLOOR == QG_THRESHOLDS["default_score_floor"]
    assert qualify_gate.MAX_CITATIONS_PER_SOURCE == QG_THRESHOLDS["max_citations_per_source"]
