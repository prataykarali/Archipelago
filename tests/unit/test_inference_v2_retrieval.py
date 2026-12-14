"""Unit tests for Gate C1.1 retrieval, modifier-head preservation, provenance, and manifest loading."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any, ClassVar

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INF = REPO_ROOT / "host_inference"
if str(HOST_INF) not in sys.path:
    sys.path.insert(0, str(HOST_INF))

from engine.corpus_titles import clean_bibliographic_title  # noqa: E402
from engine.envelope import SUFFICIENCY_INSUFFICIENT, SUFFICIENCY_RETRIEVAL_ERROR  # noqa: E402
from engine.evidence_selection import select_catalog_passages  # noqa: E402
from engine.provenance import format_canonical_title  # noqa: E402
from engine.runtime_manifest import load_runtime_manifest  # noqa: E402
from engine.source_resolution import resolve_source_target  # noqa: E402
from engine.stages.interpret_plan import (  # noqa: E402
    extract_modifier_head_pairs,
    interpret_and_plan,
)
from engine.stages.qualify_gate import assess_sufficiency, qualify_candidates  # noqa: E402
from engine.stages.retrieve import retrieve_candidates  # noqa: E402
from engine.v4_citations import build_v4_catalog_citation  # noqa: E402


@dataclass
class _Hit:
    passage: dict[str, Any]
    score: float


@dataclass
class _Result:
    hits: list[_Hit]
    method: str = "hybrid_bm25_dense_rrf"


class _WeakSqliteRetriever:
    def __init__(self, passages: list[dict[str, Any]]) -> None:
        self._passages = passages

    def retrieve(self, query: str, top_k: int = 10, allowed_indices=None) -> _Result:
        hits = []
        for idx, p in enumerate(self._passages):
            if allowed_indices is not None and idx not in allowed_indices:
                continue
            if "learned" in p["text"].lower() and "indexes" in p["text"].lower():
                hits.append(_Hit(passage=p, score=2.4))
            elif "indexes" in p["text"].lower():
                hits.append(_Hit(passage=p, score=0.08))
        return _Result(hits=hits)


class _DummyCatalog:
    def __init__(
        self, passages: list[dict[str, Any]], *, retriever=None, last_load_error: str = ""
    ) -> None:
        self.passages = passages
        self._retriever = retriever
        self.last_load_error = last_load_error

    def get_retriever(self):
        return self._retriever


class _BrokenCatalog:
    passages: ClassVar[list[dict[str, Any]]] = [
        {
            "doc_id": "ostep/08_paging.pdf",
            "text": "Paging divides virtual address space into fixed-size pages using a page table.",
            "page": 1,
        }
    ]
    last_load_error: ClassVar[str] = ""

    def get_retriever(self):
        raise OSError("Simulated storage failure")


def test_runtime_manifest_pins_and_guards() -> None:
    mf = load_runtime_manifest(force=True)
    assert mf.corpus_release_id == "460654496f423d88"
    assert mf.v5_serving_eligible_passages == 0
    assert mf.v5_accepted_semantic_edges == 0
    assert mf.allow_v5_serving is False
    assert mf.allow_verified_graph_hops is False
    url = mf.pinned_hf_resolve_url("Prataykarali/Library_books", "ostep/08_paging.pdf", page_number=4)
    assert "/blob/main/" not in url
    assert f"/resolve/{mf.hf_library_revision}/ostep/08_paging.pdf#page=4" in url


def test_modifier_head_extraction_and_learned_indexes_not_sqlite() -> None:
    pairs = extract_modifier_head_pairs("How do one-dimensional learned indexes work?")
    assert ("learned", "indexes") in pairs

    sqlite_passage = {
        "doc_id": "sqlite_html_20261129.html",
        "source_id": "sqlite_html_20261129",
        "source_title": "sqlite_html_20261129",
        "passage_id": "p_sqlite_1",
        "page": 3,
        "text": "SQLite B-tree indexes speed up relational table scans across disk pages.",
        "domain": "Database Systems",
    }
    passages = [sqlite_passage]
    cat = _DummyCatalog(passages, retriever=_WeakSqliteRetriever(passages))

    selected = select_catalog_passages(cat, "How do learned indexes work?")
    assert selected == []

    plan = interpret_and_plan("How do learned indexes work?")
    outcome = retrieve_candidates(cat, plan)
    assert outcome.ok is True
    qualified = qualify_candidates(plan, outcome)
    assert qualified == []
    suff = assess_sufficiency(plan, outcome, qualified)
    assert suff.state == SUFFICIENCY_INSUFFICIENT


def test_relevant_learned_index_passage_passes_8gates() -> None:
    learned_passage = {
        "doc_id": "papers/kraska2018_learned_indexes.pdf",
        "source_id": "kraska2018",
        "source_title": "The Case for Learned Index Structures",
        "passage_id": "p_kraska_1",
        "page": 2,
        "text_offset_start": 10,
        "text_offset_end": 120,
        "text": (
            "Learned indexes replace B-tree search structures by learning a cumulative "
            "distribution function that approximates key positions in sorted arrays."
        ),
        "domain": "Database Systems",
    }
    sqlite_passage = {
        "doc_id": "sqlite_html_20261129.html",
        "source_id": "sqlite_html_20261129",
        "passage_id": "p_sqlite_2",
        "page": 5,
        "text": "Database indexes in SQLite use balanced B-tree structures on disk.",
        "domain": "Database Systems",
    }
    passages = [sqlite_passage, learned_passage]
    cat = _DummyCatalog(passages, retriever=_WeakSqliteRetriever(passages))
    plan = interpret_and_plan("How do learned indexes work?")
    outcome = retrieve_candidates(cat, plan)
    qualified = qualify_candidates(plan, outcome)
    assert len(qualified) == 1
    assert qualified[0].doc_id == "papers/kraska2018_learned_indexes.pdf"
    assert qualified[0].start_char == 10
    assert qualified[0].end_char == 120


def test_retrieval_error_is_distinct_from_insufficient() -> None:
    plan = interpret_and_plan("How does paging work?")
    cat_err = _DummyCatalog([], last_load_error="remote_http_503")
    outcome_load = retrieve_candidates(cat_err, plan)
    assert outcome_load.ok is False
    assert outcome_load.error_code == "RETRIEVAL_LOAD_ERROR"
    suff_load = assess_sufficiency(plan, outcome_load, [])
    assert suff_load.state == SUFFICIENCY_RETRIEVAL_ERROR

    broken_outcome = retrieve_candidates(_BrokenCatalog(), plan)
    assert broken_outcome.ok is False
    assert assess_sufficiency(plan, broken_outcome, []).state == SUFFICIENCY_RETRIEVAL_ERROR


def test_title_cleanup_offsets_and_hf_url_resolution() -> None:
    assert clean_bibliographic_title("sqlite_html_20261129") == "SQLite Documentation & Index Internals"
    assert format_canonical_title("sqlite_html_20261129.html", "sqlite_html_20261129") == (
        "SQLite Documentation & Index Internals"
    )

    v5_entry = {
        "corpus_version": "460654496f423d88",
        "source_id": "ostep_08",
        "doc_id": "ostep/08_paging.pdf",
        "document_sha256": "abc123",
        "passage_id": "p_1",
        "page": 4,
        "text_offset_start": 5,
        "text_offset_end": 55,
        "corpus_checksum_verified": True,
        "license": "CC-BY",
        "attribution_notice": "OSTEP Authors",
        "source_title": "OSTEP Paging",
        "text": "Paging divides address space into fixed-size units.",
    }
    cit = build_v4_catalog_citation(
        v5_entry,
        "paging",
        1,
        retrieval_method="bm25_lexical",
        retrieval_score=12.0,
        passage_char_limit=500,
    )
    assert cit is not None and cit["citation_verified"] is True
    assert cit["start_char"] == 5 and cit["end_char"] == 55

    resolved = resolve_source_target(
        raw_doc_id="ostep/08_paging.pdf",
        canonical_doc_id="ostep/08_paging.pdf",
        page_number=4,
    )
    assert resolved["reader_resolvable"] is True
    assert "/resolve/" in resolved["external_url"]
    assert "/blob/main/" not in resolved["external_url"]
