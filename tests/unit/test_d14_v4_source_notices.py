"""V4 loading and citations retain source rights and fail closed on missing checksums."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import pytest

HOST_INFERENCE = Path(__file__).resolve().parents[2] / "host_inference"
if str(HOST_INFERENCE) not in sys.path:
    sys.path.insert(0, str(HOST_INFERENCE))

pytestmark = pytest.mark.unit


def _sample() -> dict:
    return {
        "corpus_version": "corpus_v4_rights_verified_test",
        "passage_id": "v4:sample",
        "doc_id": "d14_10_new/ai_ml/sample",
        "section_title": "chapter_attention/transformer.md",
        "text": "Attention connects queries with keys and values across positions in a sequence.",
        "source_title": "Sample licensed text",
        "authors": "Example Author",
        "source_url": "https://example.org/source/transformer.md",
        "source_version": "immutable-revision-1",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution_notice": "Credit Example Author; adapted excerpt under CC BY-SA 4.0.",
        "domain": "AI & Machine Learning",
    }


def test_v4_section_only_passage_requires_and_retains_checksum(tmp_path, monkeypatch) -> None:
    """A Markdown section survives ingestion only with exact corpus bytes pinned."""
    from library_index import Catalog

    path = tmp_path / "corpus_v4_passages.jsonl"
    raw = (json.dumps(_sample()) + "\n").encode()
    path.write_bytes(raw)
    monkeypatch.setenv("ARCHIPELAGO_CANDIDATE_PASSAGES", str(path))
    monkeypatch.delenv("ARCHIPELAGO_CANDIDATE_PASSAGES_SHA256", raising=False)
    unpinned = Catalog({}, [])
    assert unpinned.candidate_passages_info["error"] == "v4_checksum_required"
    assert not unpinned.passages

    monkeypatch.setenv("ARCHIPELAGO_CANDIDATE_PASSAGES_SHA256", hashlib.sha256(raw).hexdigest())
    pinned = Catalog({}, [])
    assert pinned.candidate_passages_info["checksum_verified"] is True
    assert len(pinned.passages) == 1
    passage = pinned.passages[0]
    assert passage["page"] == 0
    assert passage["section_title"] == "chapter_attention/transformer.md"
    assert passage["license_url"] == _sample()["license_url"]


def test_v4_citation_displays_original_source_and_suppresses_missing_rights() -> None:
    """Only a complete V4 record can expose an excerpt and external reader link."""
    from engine.v4_citations import build_v4_catalog_citation

    passage = {
        **_sample(),
        "page": 0,
        "corpus_checksum_verified": True,
    }
    citation = build_v4_catalog_citation(
        passage,
        "attention",
        1,
        retrieval_method="bm25_lexical",
        retrieval_score=1.0,
        passage_char_limit=700,
    )
    assert citation is not None
    assert citation["reader_url"] == passage["source_url"]
    assert citation["page_number"] is None
    assert citation["section"] == passage["section_title"]
    assert citation["license_url"] == passage["license_url"]
    assert citation["attribution_notice"] == passage["attribution_notice"]
    assert citation["claim_support_status"] != "verified"

    incomplete = build_v4_catalog_citation(
        {**passage, "license": ""},
        "attention",
        1,
        retrieval_method="bm25_lexical",
        retrieval_score=1.0,
        passage_char_limit=700,
    )
    assert incomplete is not None
    assert incomplete["source_kind"] == "metadata_only_record"
    assert incomplete["text_passage"] == ""


def test_v4_3_storage_folder_resolves_exact_corpus_version() -> None:
    """The versioned Storage path must select the matching runtime catalog."""
    from library_index import CORPUS_V4_3_ID, _version_from_location

    assert (
        _version_from_location("archipelago-sigir-private/d14-v4-3/checksum.jsonl")
        == CORPUS_V4_3_ID
    )
