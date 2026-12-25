"""Unit tests for Phase 5 unified corpus, verified graph routes, 4-provider LLM chain & Vercel crons."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_INFERENCE_ROOT = REPO_ROOT / "host_inference"
if str(HOST_INFERENCE_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_INFERENCE_ROOT))

from engine import llm  # noqa: E402
from engine.stages.retrieve import normalize_candidate_provenance  # noqa: E402
from hostapp.routes import candidate_corpus  # noqa: E402
from hostapp.routes import graph as graph_route  # noqa: E402


def test_vercel_configs_respect_hobby_two_cron_limit() -> None:
    for rel in ("vercel.json", "host_inference/vercel.json"):
        data = json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))
        crons = data.get("crons") or []
        assert len(crons) <= 2, f"{rel} has {len(crons)} crons (>2 Hobby limit)"
        paths = {c["path"] for c in crons}
        assert "/api/internal/bibliometric-enrichment-tick" in paths


def test_candidate_corpus_serves_blue_serving_v1_and_guards_unverified_v4() -> None:
    class FakeCatalog:
        def __init__(self, info: dict, passages: list[dict]) -> None:
            self.candidate_passages_info = info
            self.passages = passages

    sample = [
        {
            "doc_id": "sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/08_Paging.pdf",
            "domain": "Operating Systems",
            "text": "Paging divides virtual memory.",
        }
    ]
    blue_cat = FakeCatalog({"corpus_version": "blue-serving-v1", "loaded": True}, sample)
    assert candidate_corpus.active_passages(blue_cat) == sample

    v4_unverified = FakeCatalog(
        {"corpus_version": "corpus_v4_3_minimum_retest_candidate", "checksum_verified": False},
        sample,
    )
    assert candidate_corpus.active_passages(v4_unverified) == []

    summary = candidate_corpus.corpus_transparency_summary(
        graph=MagicMock(nodes={"a": {}}, edge_records={("a", "b", "R"): {"review_status": "VERIFIED_ACTIVE"}}),
        legacy_version="blue-serving-v1",
        legacy_docs=105,
        legacy_passages=13516,
    )
    assert summary["status"] == "BLUE_UNIFIED_HF_SERVING"
    assert summary["accepted_semantic_edges"] == 1
    assert "Data Structures & Algorithms" in candidate_corpus.DOMAIN_KEYS


def test_graph_route_surfaces_verified_active_edges() -> None:
    verified_graph = MagicMock(
        nodes={"paging": {"label": "Paging", "sources": []}, "paged_attention": {"label": "PagedAttention", "sources": []}},
        out={"paging": [("ENABLES", "paged_attention")]},
        inn={"paged_attention": [("ENABLES", "paging")]},
        edge_records={
            ("paging", "paged_attention", "ENABLES"): {
                "review_status": "VERIFIED_ACTIVE",
                "entailment_score": 0.91,
            }
        },
        corpus_source="full",
        graph_version="blue-v1",
        last_sync=0,
    )
    payload = graph_route._full_graph_payload(verified_graph)
    assert payload["graph_qualified"] is True
    assert payload["accepted_semantic_edges"] == 1
    assert payload["edges"][0]["data"]["validation_state"] == "VERIFIED_ACTIVE"
    assert payload["edges"][0]["data"]["entailment_score"] == 0.91

    pending_graph = MagicMock(
        nodes={"a": {"label": "A", "sources": []}, "b": {"label": "B", "sources": []}},
        out={"a": [("RELATED", "b")]},
        inn={"b": [("RELATED", "a")]},
        edge_records={("a", "b", "RELATED"): {"review_status": "PENDING_REVIEW"}},
        corpus_source="full",
        graph_version="legacy-v1",
        last_sync=0,
    )
    pending_payload = graph_route._full_graph_payload(pending_graph)
    assert pending_payload["graph_qualified"] is False
    assert pending_payload["accepted_semantic_edges"] == 0


def test_normalize_candidate_provenance_adds_reader_url_for_blue_pdf() -> None:
    rec = normalize_candidate_provenance(
        {
            "doc_id": "sigir2027_verified_v5/documents/papers/Kwon2023_vLLM.pdf",
            "hf_path": "sigir2027_verified_v5/documents/papers/Kwon2023_vLLM.pdf",
            "hf_repo": "Prataykarali/Library_books",
            "page_number": 2,
            "corpus_version": "blue-serving-v1",
        }
    )
    assert rec["corpus_tier"] == "BLUE_UNIFIED_HF"
    assert rec["reader_url"].startswith("/read?doc=")
    assert "&page=2" in rec["reader_url"]


def test_llm_four_provider_chain_and_maybe_polish_failover(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in (
        "XKIRO_API_KEY",
        "NVIDIA_API_KEY",
        "OPENROUTER_API_KEY",
        "HF_TOKEN",
        "ARCHIPELAGO_LLM_PROVIDER",
    ):
        monkeypatch.delenv(var, raising=False)

    assert llm.PROVIDER_ORDER == ("xkiro", "nvidia", "openrouter", "huggingface")

    monkeypatch.setenv("HF_TOKEN", "hf-test-placeholder")
    hf_cfg = llm.provider_config()
    assert hf_cfg is not None
    assert hf_cfg["provider"] == "huggingface"
    assert hf_cfg["base_url"] == "https://router.huggingface.co/v1"

    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")
    or_cfg = llm.provider_config()
    assert or_cfg is not None and or_cfg["provider"] == "openrouter"
    fb_after_or = llm.fallback_config(or_cfg)
    assert fb_after_or is not None and fb_after_or["provider"] == "huggingface"

    calls: list[str] = []

    def fake_complete(cfg: llm.ProviderConfig, _text: str) -> str:
        calls.append(cfg["provider"])
        if cfg["provider"] == "openrouter":
            raise RuntimeError("simulated outage")
        return "Polished academic answer."

    monkeypatch.setattr(llm, "complete", fake_complete)
    polished, meta = llm.maybe_polish("Draft text", "GRAPH_SYNTHESIS", link_lines=["[S1] link"])
    assert calls == ["openrouter", "huggingface"]
    assert "Polished academic answer." in polished
    assert "[S1] link" in polished
    assert meta is not None and meta["provider"] == "huggingface"


def test_stopword_filtering_and_bigrams_for_foundational_queries() -> None:
    from engine.evidence_selection import (
        _distinctive_tokens,
        _query_bigrams,
        select_catalog_passages,
    )

    assert _distinctive_tokens("what is database") == {"database"}
    assert "operating" in _distinctive_tokens("what is operating system")
    assert _query_bigrams("what is database") == []
    assert _query_bigrams("what is operating system") == ["operating system"]

    class MiniCatalog:
        passages = [  # noqa: RUF012
            {
                "doc_id": "sigir2027_verified_v5/documents/books/WATT-ENG-DBDESIGN-2014.pdf",
                "page": 5,
                "domain": "Database Systems",
                "text": "A database is a shared collection of logically related data designed to meet the information needs of an organization.",
                "tokens": {"database", "shared", "collection", "logically", "related", "data", "organization"},
            },
            {
                "doc_id": "sigir2027_verified_v5/documents/books/ostep_three_easy_pieces/01_Introduction.pdf",
                "page": 3,
                "domain": "Operating Systems",
                "text": "An operating system is software that virtualizes the CPU, memory, and disk so many programs can run safely.",
                "tokens": {"operating", "system", "software", "virtualizes", "cpu", "memory", "disk", "programs"},
            },
        ]

    db_cites = select_catalog_passages(MiniCatalog(), "what is database", max_citations=2)
    os_cites = select_catalog_passages(MiniCatalog(), "what is operating system", max_citations=2)
    assert db_cites and "WATT-ENG-DBDESIGN-2014.pdf" in db_cites[0]["doc_id"]
    assert os_cites and "01_Introduction.pdf" in os_cites[0]["doc_id"]


def test_candidate_corpus_handles_passages_without_domain() -> None:
    from hostapp.routes.candidate_corpus import (
        active_passages,
        catalog_payload,
        suggestions_payload,
    )

    class DummyCatalog:
        candidate_passages_info = {"loaded": True, "corpus_version": "blue-serving-v1"}  # noqa: RUF012
        passages = [  # noqa: RUF012
            {"doc_id": "graph_node_only.pdf", "page": 1, "text": "no domain key"},
            {
                "doc_id": "sigir2027_verified_v5/documents/books/ostep/01_Intro.pdf",
                "page": 2,
                "domain": "Operating Systems",
                "corpus_version": "blue-serving-v1",
                "source_title": "OSTEP Intro",
                "text": "Operating systems virtualize CPU and memory.",
            },
        ]

    class DummyGraph:
        graph_artifact_version = "blue-unified-v2"
        graph_sha256 = "abc"
        nodes = {"operating_system": {}}  # noqa: RUF012

    psgs = active_passages(DummyCatalog())
    assert psgs is not None and len(psgs) == 1
    cat = catalog_payload(DummyCatalog.passages, "blue-serving-v1", "abc")
    assert cat["total"] == 2
    assert cat["documents"][0]["open_url"].startswith("/read?doc=")
    sugg = suggestions_payload(DummyCatalog.passages, "blue-serving-v1", "abc", DummyGraph())
    assert sugg["total_open_docs"] == 2
    assert sugg["knowledge_areas"]


def test_llm_circuit_breaker_trips_immediately_on_402(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine import llm

    llm.reset_circuit_breakers()
    calls = 0

    class _Resp402:
        status_code = 402

        def close(self) -> None:
            return None

    def _fake_post(*_args, **_kwargs) -> _Resp402:
        nonlocal calls
        calls += 1
        return _Resp402()

    monkeypatch.setattr(llm.requests, "post", _fake_post)
    monkeypatch.setattr(llm, "_pace_provider_call", lambda deadline=None: None)
    cfg: llm.ProviderConfig = {
        "provider": "huggingface",
        "base_url": "https://router.huggingface.co/v1",
        "key": "test-key",
        "model": "test-model",
    }
    assert list(llm.stream_completion(cfg, "evidence", "query")) == []
    assert calls == 1
    assert llm.get_circuit_states()["huggingface"]["state"] == "OPEN"
    # Second call short-circuits without hitting the upstream API again.
    assert list(llm.stream_completion(cfg, "evidence", "query")) == []
    assert calls == 1
    err = llm.last_provider_error()
    assert err is not None and err["error_type"] == "circuit_open"
    llm.reset_circuit_breakers()


def test_llm_verified_model_pools_exclude_eol_mistral() -> None:
    assert len(llm.PROVIDER_FALLBACK_MODELS["xkiro"]) >= 15
    assert len(llm.PROVIDER_FALLBACK_MODELS["nvidia"]) >= 3
    assert "mistralai/mistral-large-4-1t-a52b" not in llm.PROVIDER_FALLBACK_MODELS["nvidia"]
    assert llm.NVIDIA_ACTIVE_FALLBACK_MODEL != "mistralai/mistral-large-4-1t-a52b"
    assert llm._extra_model_params("nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b") == {"reasoning_effort": "none"}
    assert llm._extra_model_params("nvidia", "poolside/laguna-xs-2.1") == {}


def test_llm_stream_completion_fails_over_within_provider_on_410_and_429(monkeypatch: pytest.MonkeyPatch) -> None:
    llm.reset_circuit_breakers()
    tried_models: list[str] = []

    class _FakeStreamResp:
        def __init__(self, status_code: int, lines: list[bytes] | None = None) -> None:
            self.status_code = status_code
            self._lines = lines or []

        def iter_content(self, chunk_size: int | None = None):
            yield from self._lines

        def close(self) -> None:
            return None

    def _fake_post(_url: str, *, json: dict, **_kwargs) -> _FakeStreamResp:
        model = str(json["model"])
        tried_models.append(model)
        if len(tried_models) == 1:
            return _FakeStreamResp(410)
        if len(tried_models) == 2:
            return _FakeStreamResp(429)
        return _FakeStreamResp(
            200,
            [
                b'data: {"choices":[{"delta":{"content":"Recovered"}}]}\n\n',
                b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n',
                b"data: [DONE]\n\n",
            ],
        )

    monkeypatch.setattr(llm.requests, "post", _fake_post)
    monkeypatch.setattr(llm, "_pace_provider_call", lambda deadline=None: None)
    cfg: llm.ProviderConfig = {
        "provider": "xkiro",
        "base_url": "https://api.xkiro.com/v1",
        "key": "test-key",
        "model": "cohere/command-a",
    }
    chunks = list(llm.stream_completion(cfg, "evidence", "what is database"))
    assert "".join(chunks) == "Recovered"
    assert len(tried_models) == 3
    assert tried_models[0] == "cohere/command-a"
    # First two models should now be cooled down so next call skips them.
    next_candidates = llm.candidate_models_for(cfg)
    assert tried_models[0] not in next_candidates
    assert tried_models[1] not in next_candidates
    assert tried_models[2] == next_candidates[0]
    llm.reset_circuit_breakers()


def test_llm_complete_fails_over_on_503(monkeypatch: pytest.MonkeyPatch) -> None:
    llm.reset_circuit_breakers()
    tried_models: list[str] = []

    class _FakeResp:
        def __init__(self, status_code: int, content: str = "") -> None:
            self.status_code = status_code
            self._content = content

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self) -> dict:
            return {"choices": [{"message": {"content": self._content}}]}

    def _fake_post(_url: str, *, json: dict, **_kwargs) -> _FakeResp:
        tried_models.append(str(json["model"]))
        if len(tried_models) == 1:
            return _FakeResp(503)
        return _FakeResp(200, "Polished via backup model.")

    monkeypatch.setattr(llm.requests, "post", _fake_post)
    monkeypatch.setattr(llm, "_pace_provider_call", lambda deadline=None: None)
    cfg: llm.ProviderConfig = {
        "provider": "nvidia",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "key": "test-key",
        "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
    }
    assert llm.complete(cfg, "draft evidence") == "Polished via backup model."
    assert len(tried_models) == 2
    assert tried_models[0] != tried_models[1]
    llm.reset_circuit_breakers()
