"""Unit tests for unified HF blue_serving bootstrap, retrieval, graph, and multihop."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys

import pytest

HOST_INFERENCE_ROOT = Path(__file__).resolve().parents[2] / "host_inference"
if str(HOST_INFERENCE_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_INFERENCE_ROOT))

from engine.graph import LibraryGraph  # noqa: E402
from engine.multi_hop import find_directed_and_undirected_path, multi_hop_reasoning  # noqa: E402
from hostapp import corpus_bootstrap  # noqa: E402
from library_index import Catalog  # noqa: E402


def _write_sample_bundle(cache_dir: Path) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    passages = [
        {
            "id": "ostep::p1::off0",
            "passage_id": "ostep::p1::off0",
            "doc_id": "sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf",
            "hf_repo": "Prataykarali/Library_books",
            "hf_path": "sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf",
            "hf_revision": "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7",
            "source_title": "OSTEP Chapter 18: Paging",
            "authors": "Arpaci-Dusseau",
            "domain": "Operating Systems",
            "page": 3,
            "page_number": 3,
            "text": "Paging divides virtual memory into fixed-size pages and maps each virtual page number to a physical frame using a page table. " * 12,
        },
        {
            "id": "vllm::p2::off0",
            "passage_id": "vllm::p2::off0",
            "doc_id": "sigir2027_verified_v5/documents/papers/Kwon2023_vLLM.pdf",
            "hf_repo": "Prataykarali/Library_books",
            "hf_path": "sigir2027_verified_v5/documents/papers/Kwon2023_vLLM.pdf",
            "hf_revision": "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7",
            "source_title": "Efficient Memory Management for LLM Serving with PagedAttention",
            "authors": "Woosuk Kwon et al.",
            "domain": "AI & Machine Learning",
            "page": 2,
            "page_number": 2,
            "text": "PagedAttention applies operating system paging concepts to manage KV cache memory in non-contiguous physical blocks for vLLM serving. " * 12,
        },
    ]
    gz_path = cache_dir / "blue_passages_index.jsonl.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8") as gz:
        for psg in passages:
            gz.write(json.dumps(psg) + "\n")

    nodes = [
        {
            "id": "paging",
            "label": "Paging",
            "summary": "Fixed-size page memory management using page tables.",
            "domain": "Operating Systems",
            "sources": [
                {
                    "doc_id": "sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf",
                    "page_number": 3,
                    "text_passage": "Paging divides virtual memory into fixed-size pages and maps virtual page numbers to physical frames.",
                }
            ],
        },
        {
            "id": "paged_attention",
            "label": "PagedAttention",
            "summary": "Non-contiguous KV cache attention inspired by OS paging.",
            "domain": "AI & Machine Learning",
            "sources": [
                {
                    "doc_id": "sigir2027_verified_v5/documents/papers/Kwon2023_vLLM.pdf",
                    "page_number": 2,
                    "text_passage": "PagedAttention applies OS paging to manage KV cache memory in non-contiguous blocks.",
                }
            ],
        },
    ]
    graph_payload = {
        "graph_version_id": "blue-unified-v1",
        "stats": {"concept_count": 2, "edge_count": 1},
        "nodes": nodes,
        "concepts": {n["id"]: n for n in nodes},
        "edges": [
            {
                "from_id": "paging",
                "to_id": "paged_attention",
                "relation": "ENABLES",
                "edge_type": "ENABLES",
                "review_status": "VERIFIED_ACTIVE",
            }
        ],
    }
    (cache_dir / "okf_graph.json").write_text(json.dumps(graph_payload), encoding="utf-8")

    catalog_payload = {
        "schema_version": "blue_catalog_manifest_v1",
        "total_items": 2,
        "library_books_total": 2,
        "library_books_with_passages": 2,
        "f2_open_resources": 0,
        "ocr_needed_pdfs": [],
        "items": [
            {
                "id": "hf:sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf",
                "title": "OSTEP Chapter 18: Paging",
                "author": "Arpaci-Dusseau",
                "domain_key": "os",
                "domain": "Operating Systems",
                "source_type": "book",
                "license": "OPEN",
                "passage_count": 1,
                "hf_repo": "Prataykarali/Library_books",
                "hf_path": "sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf",
                "origin": "library_books_v5",
            }
        ],
    }
    (cache_dir / "catalog_manifest.json").write_text(json.dumps(catalog_payload), encoding="utf-8")


def test_corpus_bootstrap_uses_tmp_under_vercel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    assert str(corpus_bootstrap.blue_cache_dir()).startswith("/tmp/")


def test_catalog_and_multihop_use_unified_hf_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache_dir = tmp_path / "blue_serving_cache"
    _write_sample_bundle(cache_dir)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("ARCHIPELAGO_CORPUS_VERSION", raising=False)
    monkeypatch.setattr(corpus_bootstrap, "blue_cache_dir", lambda root=None: cache_dir)
    monkeypatch.setattr(corpus_bootstrap, "is_stub", lambda path: not Path(path).is_file())
    monkeypatch.setattr(corpus_bootstrap, "MIN_PASSAGES_BYTES", 10)

    graph = LibraryGraph(cache_dir / "okf_graph.json", allow_env_override=False)
    assert "paging" in graph.nodes
    assert "paged_attention" in graph.nodes

    path = find_directed_and_undirected_path(graph, "paging", "paged_attention", max_hops=3)
    assert path.is_connected is True
    assert len(path.hops) == 1

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("ARCHIPELAGO_CANDIDATE_PASSAGES", raising=False)
    monkeypatch.delenv("ARCHIPELAGO_CANDIDATE_PASSAGES_URL", raising=False)
    monkeypatch.delenv("ARCHIPELAGO_CANDIDATE_PASSAGES_STORAGE", raising=False)
    import library_index as _lib_idx

    monkeypatch.setattr(_lib_idx, "resolve_candidate_passages_path", lambda _here: (None, "remote", "corpus_v3"))
    catalog = Catalog(graph.nodes, [])
    assert catalog.candidate_passages_info["loaded"] is True
    assert catalog.candidate_passages_info["count"] == 2
    assert catalog.candidate_passages_info["corpus_version"] == "blue-serving-v1"

    class DummyEngine:
        pass

    eng = DummyEngine()
    eng.graph = graph  # type: ignore[attr-defined]
    eng.catalog = catalog  # type: ignore[attr-defined]
    res = multi_hop_reasoning(eng, "how does paging relate to paged attention", ["paging", "paged attention"])
    assert res["citations"]
    assert any("Kwon2023_vLLM.pdf" in c.get("doc_id", "") or "08_Paging.pdf" in c.get("doc_id", "") for c in res["citations"])


def test_library_api_serves_blue_bundle_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache_dir = tmp_path / "blue_serving_cache"
    _write_sample_bundle(cache_dir)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(corpus_bootstrap, "blue_cache_dir", lambda root=None: cache_dir)

    from hostapp.routes import library as library_route

    monkeypatch.setattr(
        library_route, "runtime_catalog_manifest_path", lambda: cache_dir / "catalog_manifest.json"
    )
    loaded = library_route._load_blue_catalog_manifest()
    assert loaded is not None
    shelf = library_route._blue_shelf_items(loaded)
    assert len(shelf) == 1
    assert shelf[0]["dom"] == "os"
    assert shelf[0]["open_url"].startswith("/read?doc=")


def test_archive_prefixes_and_metadata_inference() -> None:
    from hostapp.routes import library as library_route
    from hostapp.routes import reader as reader_route

    for expected in (
        "archive/ingestion/",
        "archive/legacy/pre_v5/artifacts_papers/",
        "archive/legacy/pre_v5/artifacts_papers_legacy/",
        "archive/legacy/pre_v5/releases/",
    ):
        assert expected in reader_route.DATASET_PREFIXES
    assert not any("librarian_uploads" in p for p in reader_route.DATASET_PREFIXES)

    shelf = library_route._blue_shelf_items(
        {
            "items": [
                {
                    "id": "hf:archive/legacy/pre_v5/releases/d10-s3-20261124/documents/CNP3.pdf",
                    "title": "Computer Networking: Principles, Protocols and Practice",
                    "author": "Olivier Bonaventure",
                    "domain_key": "net",
                    "domain": "Computer Networks",
                    "source_type": "book",
                    "license": "OPEN",
                    "passage_count": 42,
                    "hf_repo": "Prataykarali/Library_books",
                    "hf_path": "archive/legacy/pre_v5/releases/d10-s3-20261124/documents/CNP3.pdf",
                    "origin": "library_books_archive",
                }
            ]
        }
    )
    assert len(shelf) == 1
    assert shelf[0]["open_url"].startswith("/read?doc=archive%2F")
    assert shelf[0]["passage_count"] == 42

    ops_dir = str(Path(__file__).resolve().parents[2] / "scripts" / "ops")
    if ops_dir not in sys.path:
        sys.path.insert(0, ops_dir)
    import blue_hf_bundle_helpers as helpers

    class FakePage:
        def get_text(self, _mode: str) -> str:
            return "arXiv:2501.01234v1\nAttention Residuals for Long-Context Reasoning\nJane Doe\n"

    class FakeDoc:
        def __init__(self) -> None:
            self.metadata = {
                "title": "2d40c61f28abf928898a1016176f224f5a712e934197dad4bc41857420879b2c",
                "author": "Jane Doe",
            }

        def __len__(self) -> int:
            return 1

        def __getitem__(self, _idx: int) -> FakePage:
            return FakePage()

    title, author = helpers._infer_pdf_metadata(
        FakeDoc(),
        "archive/legacy/pre_v5/artifacts_papers/abc/pdf/2d40c61f28abf928898a1016176f224f5a712e934197dad4bc41857420879b2c.pdf",
    )
    assert title == "Attention Residuals for Long-Context Reasoning"
    assert author == "Jane Doe"
