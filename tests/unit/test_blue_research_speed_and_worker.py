"""Unit tests for Phase 2 /research speed optimizations and Web Worker contract."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

HOST_INFERENCE_ROOT = Path(__file__).resolve().parents[2] / "host_inference"
if str(HOST_INFERENCE_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_INFERENCE_ROOT))

from archipelago.scholarly.discovery.live_sources import (  # noqa: E402
    DEFAULT_SYNC_MAX_PAGES,
    LiveResearchSources,
    SourceResponse,
)
from archipelago.scholarly.discovery.orchestrator import (  # noqa: E402
    DiscoveryOrchestrator,
)
from archipelago.scholarly.intelligence import (  # noqa: E402
    citation_graph_enrichment,
    http_pool,
    inventory_enrichment,
)
from archipelago.scholarly.intelligence.storage import ResearchStore  # noqa: E402


def test_live_sources_defaults_to_single_sync_page() -> None:
    assert DEFAULT_SYNC_MAX_PAGES == 1
    calls: list[int] = []

    class FakeResp:
        ok = True
        status_code = 200
        headers = {"content-type": "application/json"}  # noqa: RUF012
        content = b'{"results": []}'

    sources = LiveResearchSources(session=MagicMock())
    with (
        patch(
            "archipelago.scholarly.discovery.resilient_http.reliability_client"
        ) as mock_client,
        patch.object(
            sources,
            "_parse_page",
            side_effect=lambda *args: (calls.append(1) or [{"paper": None}], 100),
        ),
    ):
        mock_client.return_value.get.return_value = (FakeResp(), None)
        sources.search("openalex", "state space models", limit=100)
    assert len(calls) == 1


def test_orchestrator_enforces_wall_budget_without_blocking() -> None:
    def fake_search(source: str, query: str, limit: int) -> SourceResponse:
        if source == "arxiv":
            time.sleep(0.6)
        return SourceResponse(source=source, requested_at="2026-12-25T00:00:00Z", status="live")

    fake_sources = MagicMock()
    fake_sources.search.side_effect = fake_search
    orch = DiscoveryOrchestrator(sources=fake_sources)
    start = time.monotonic()
    with patch(
        "archipelago.scholarly.discovery.orchestrator.DISCOVERY_WALL_BUDGET_SECONDS", 0.12
    ):
        _cands, summaries = orch.discover_with_status(
            "transformers", limit_per_source=5, explicit_sources=["openalex", "arxiv"]
        )
    elapsed = time.monotonic() - start
    assert elapsed < 0.45
    by_src = {s["source"]: s for s in summaries}
    assert by_src["openalex"]["status"] == "live"
    assert by_src["arxiv"]["status"] == "timeout_partial"
    assert by_src["arxiv"]["rate_limited"] is False


def test_bulk_upsert_cache_sends_single_post_for_batch() -> None:
    mock_session = MagicMock()
    mock_session.post.return_value.raise_for_status.return_value = None
    rows = [{"cache_key": f"k{i}", "response": {"status": "COMPLETE"}} for i in range(10)]
    http_pool.bulk_upsert_cache(
        "https://example.supabase.co",
        {"apikey": "k", "Authorization": "Bearer k", "Content-Type": "application/json"},
        "bibliometric_inventory_cache",
        rows,
        session=mock_session,
    )
    assert mock_session.post.call_count == 1
    assert mock_session.post.call_args.kwargs["params"] == {"on_conflict": "cache_key"}


def test_bulk_upsert_cache_noop_on_empty() -> None:
    mock_session = MagicMock()
    http_pool.bulk_upsert_cache(
        "https://example.supabase.co", {}, "bibliometric_inventory_cache", [], session=mock_session
    )
    assert mock_session.post.call_count == 0


def test_pooled_session_is_singleton_with_adapters() -> None:
    s1 = http_pool.pooled_session()
    s2 = http_pool.pooled_session()
    assert s1 is s2
    assert s1.get_adapter("https://")._pool_maxsize >= http_pool.POOL_MAXSIZE


def test_advance_semantic_scholar_returns_complete_and_batches_upserts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = {
        "papers": [
            {"doi": "10.1000/a", "title": "Paper A"},
            {"doi": "10.1000/b", "title": "Paper B"},
        ]
    }
    monkeypatch.setattr(
        citation_graph_enrichment,
        "load_semantic_scholar_states",
        lambda *_args, **_kwargs: {},
    )
    monkeypatch.setattr(
        citation_graph_enrichment,
        "reserve_budget",
        lambda *_args, **_kwargs: (True, {"remaining": 100}),
    )
    monkeypatch.setattr(
        inventory_enrichment,
        "_credentials",
        lambda: ("https://example.supabase.co", "svc-key"),
    )
    saved_batches: list[list[dict[str, Any]]] = []
    monkeypatch.setattr(
        citation_graph_enrichment,
        "bulk_upsert_cache",
        lambda _url, _hdrs, _tbl, rows, session=None: saved_batches.append(rows),
    )
    fake_session = MagicMock()
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = [
        {"paperId": "s2a", "externalIds": {"DOI": "10.1000/a"}, "citationCount": 5},
        {"paperId": "s2b", "externalIds": {"DOI": "10.1000/b"}, "citationCount": 7},
    ]
    fake_resp.raise_for_status.return_value = None
    fake_session.post.return_value = fake_resp

    res = citation_graph_enrichment.advance_semantic_scholar(run, session=fake_session)
    assert res["status"] == "complete"
    assert res["completed"] == 2
    assert len(saved_batches) == 1
    assert len(saved_batches[0]) == 2


def test_storage_find_run_id_by_client_request_id(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "test_research.sqlite3")
    run_id = store.save_run(
        "owner-1",
        {"options": {"topic": "gnn"}, "client_request_id": "req-abc", "papers": []},
    )
    assert store.find_run_id_by_client_request_id("owner-1", "req-abc") == run_id
    assert store.find_run_id_by_client_request_id("owner-2", "req-abc") is None
    assert store.find_run_id_by_client_request_id("owner-1", "missing") is None


def test_hydrate_run_runs_reads_in_parallel_and_preserves_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = {"papers": [{"doi": "10.1000/x", "venue_details": {"id": "S1", "provider": "openalex"}}]}
    monkeypatch.setattr(inventory_enrichment, "load_states", lambda *_a, **_kw: {})
    monkeypatch.setattr(inventory_enrichment, "load_opencitations_states", lambda *_a, **_kw: {})
    monkeypatch.setattr(inventory_enrichment, "load_semantic_scholar_states", lambda *_a, **_kw: {})
    with ThreadPoolExecutor(max_workers=2):
        hydrated = inventory_enrichment.hydrate_run(run, session=MagicMock())
    assert hydrated is not run
    assert hydrated["papers"][0]["doi"] == "10.1000/x"


def test_worker_script_and_no_eager_xlsx_downloads() -> None:
    ui = HOST_INFERENCE_ROOT / "ui"
    worker_src = (ui / "research_enrichment_worker.js").read_text(encoding="utf-8")
    enrichment_src = (ui / "research_enrichment.js").read_text(encoding="utf-8")
    dossier_src = (ui / "research_run_dossier.js").read_text(encoding="utf-8")
    intel_src = (ui / "research_intelligence.js").read_text(encoding="utf-8")

    assert "inventory-step" in worker_src
    assert "AbortController" in worker_src
    assert "new Worker(" in enrichment_src or "research_enrichment_worker.js" in enrichment_src
    assert "prepareResearchExcelLink(" not in enrichment_src
    assert "prepareResearchExcelLink(" not in dossier_src
    assert "prepareResearchExcelLink(" not in intel_src
    assert "bindResearchExcelButton(" in dossier_src
    assert "bindResearchExcelButton(" in intel_src
