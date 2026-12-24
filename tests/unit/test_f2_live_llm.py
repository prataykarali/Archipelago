"""Offline unit tests for live XKIRO -> NVIDIA NIM F2 synthesis module."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any
from unittest.mock import MagicMock

import pytest

HOST_INF_DIR = Path(__file__).resolve().parents[2] / "host_inference"
if str(HOST_INF_DIR) not in sys.path:
    sys.path.insert(0, str(HOST_INF_DIR))

from engine import llm as provider_llm  # noqa: E402
from f2.inference import live_llm  # noqa: E402


def _sample_verified_result() -> dict[str, Any]:
    return {
        "query_text": "What are the prerequisites for Transformer Architecture?",
        "ui_badge": "VERIFIED",
        "coverage": {"coverage_class": "PARTIAL"},
        "sufficiency": {"verdict": "SUPPORTED", "p_sufficient": 0.856},
        "navigation_summary": "Fallback grounded summary.",
        "graph_navigation": {
            "prerequisites": [{"head": "Attention Mechanism"}],
            "quarantined_audit_items": [],
        },
        "results": [
            {
                "title": "Dive into Deep Learning",
                "page_num": 2,
                "text": "The Transformer uses encoder-decoder self-attention.",
            }
        ],
    }


def _mock_response(status_code: int, content: str) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = {"choices": [{"message": {"content": content}}]}
    return resp


@pytest.mark.unit
@pytest.mark.parametrize("badge", ["CORPUS_GAP_OR_INSUFFICIENT", "CORPUS_GAP", "INSUFFICIENT_SUPPORT"])
def test_gate_g2_abstention_suppresses_llm(monkeypatch: pytest.MonkeyPatch, badge: str) -> None:
    """Abstained queries must never invoke external LLM providers."""
    mock_post = MagicMock()
    monkeypatch.setattr(live_llm.requests, "post", mock_post)
    monkeypatch.setenv("XKIRO_API_KEY", "test-xkiro")
    res = live_llm.synthesize_f2_answer({"ui_badge": badge})
    assert res["status"] == "ABSTAINED_GATE_G2"
    assert res["provider"] == "none"
    mock_post.assert_not_called()


@pytest.mark.unit
def test_xkiro_primary_synthesizes_and_sanitizes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Primary XKIRO response is sanitized (HTML stripped) and marked live."""
    provider_llm.reset_circuit_breakers()
    monkeypatch.delenv("ARCHIPELAGO_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("XKIRO_API_KEY", "test-xkiro")
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    mock_post = MagicMock(
        return_value=_mock_response(
            200,
            "<script>alert(1)</script>Attention Mechanism is required [Dive into Deep Learning, p.2].",
        )
    )
    monkeypatch.setattr(live_llm.requests, "post", mock_post)
    res = live_llm.synthesize_f2_answer(_sample_verified_result())
    assert res["status"] == "LIVE_SYNTHESIZED"
    assert res["provider"] == "xkiro"
    assert "<script>" not in res["text"]
    assert "Attention Mechanism" in res["text"]
    assert len(res["cited_sources"]) == 1
    assert res["cited_sources"][0]["index"] == 1
    assert res["cited_sources"][0]["url_kind"] == "arxiv_lookup"
    assert mock_post.call_count == 1


@pytest.mark.unit
def test_resolve_source_links_canonical_and_workspace() -> None:
    """HTTP URLs stay canonical; workspace:// and synthetic fixtures return non-clickable kinds."""
    c = live_llm.resolve_source_links("https://d2l.ai/chapter_attention/transformer.html", "D2L")
    assert c["url_kind"] == "canonical"
    assert c["url"] == "https://d2l.ai/chapter_attention/transformer.html"
    d2l_raw = live_llm.resolve_source_links(
        "https://raw.githubusercontent.com/d2l-ai/d2l-en/master/chapter_attention-mechanisms-and-transformers/transformer.md",
        "Dive into Deep Learning — The Transformer Architecture",
    )
    assert d2l_raw["url_kind"] == "canonical"
    assert d2l_raw["url"] == "https://d2l.ai/chapter_attention-mechanisms-and-transformers/transformer.html"
    w = live_llm.resolve_source_links("workspace://literature/post-graph-rag.pdf", "post-graph-rag")
    assert w["url_kind"] == "local_indexed"
    assert w["url"] == ""
    s1 = live_llm.resolve_source_links("https://www.sqlite.org/adv-nuance-fixture", "Nuance Fixture")
    assert s1["url_kind"] == "synthetic_fixture"
    assert s1["url"] == ""
    s2 = live_llm.resolve_source_links("https://arxiv.org/abs/2601.99999", "Poison Doc", "res_0ced4525811e0a5c")
    assert s2["url_kind"] == "synthetic_fixture"
    assert s2["url"] == ""


@pytest.mark.unit
def test_failover_xkiro_to_nvidia(monkeypatch: pytest.MonkeyPatch) -> None:
    """When XKIRO returns HTTP 503, synthesis fails over automatically to NVIDIA NIM."""
    provider_llm.reset_circuit_breakers()
    monkeypatch.delenv("ARCHIPELAGO_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("XKIRO_API_KEY", "test-xkiro")
    monkeypatch.setenv("NVIDIA_API_KEY", "test-nvidia")
    mock_post = MagicMock(
        side_effect=[
            _mock_response(503, ""),
            _mock_response(200, "Grounded via NVIDIA NIM [Dive into Deep Learning, p.2]."),
        ]
    )
    monkeypatch.setattr(live_llm.requests, "post", mock_post)
    res = live_llm.synthesize_f2_answer(_sample_verified_result())
    assert res["status"] == "LIVE_SYNTHESIZED"
    assert res["provider"] == "nvidia"
    assert [a["provider"] for a in res["attempted_providers"]] == ["xkiro", "nvidia"]
    assert mock_post.call_count == 2


@pytest.mark.unit
def test_no_keys_returns_deterministic_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without provider keys, synthesis returns the deterministic grounded summary."""
    provider_llm.reset_circuit_breakers()
    monkeypatch.delenv("ARCHIPELAGO_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("XKIRO_API_KEY", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    res = live_llm.synthesize_f2_answer(_sample_verified_result())
    assert res["status"] == "DETERMINISTIC_FALLBACK"
    assert res["provider"] == "deterministic"
    assert res["text"] == "Fallback grounded summary."
