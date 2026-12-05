"""Unit tests for enrichment retry endpoint and Vercel production boot/proxy behavior."""

from __future__ import annotations

import importlib
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
HOST_INFERENCE = ROOT / "host_inference"
HOST_RESEARCH = ROOT / "host_research"
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401
HTTP_NOT_FOUND = 404
TEST_MIN_CONCEPTS = 520
TEST_MIN_BOOKS = 40


@pytest.fixture
def hosted_app(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Create host_inference app with isolated in-memory engine and auth stub."""
    if str(HOST_INFERENCE) not in sys.path:
        sys.path.insert(0, str(HOST_INFERENCE))
    monkeypatch.setenv("ARCHIPELAGO_AUTH_REQUIRED", "0")
    import engine as hosted_engine

    class FakeGraph:
        nodes = {"graph_retrieval": {"summary": "Retrieval over a graph."}}  # noqa: RUF012
        out: dict[str, list[tuple[str, str]]] = {}  # noqa: RUF012
        inn: dict[str, list[tuple[str, str]]] = {}  # noqa: RUF012

        def rank(self, query: str, top_k: int = 1) -> list[tuple[float, str]]:
            del query, top_k
            return [(0.9, "graph_retrieval")]

        def label(self, node_id: str) -> str:
            return node_id.replace("_", " ").title()

    fake_engine = SimpleNamespace(graph=FakeGraph(), books=[], cache_info={"source": "test"})
    monkeypatch.setattr(hosted_engine, "Engine", lambda: fake_engine)
    sys.modules.pop("server", None)
    server = importlib.import_module("server")
    ctx = server.app.extensions["archipelago"]
    monkeypatch.setattr(ctx.limiter, "check_api", lambda: (False, 0))
    yield server
    sys.modules.pop("server", None)


def test_retry_enrichment_route_enforces_auth_ownership_and_updates_run(
    hosted_app: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """POST .../retry-enrichment enforces auth/ownership, retries queue, and persists updates."""
    import hostapp.routes.research_enrichment_retry as retry_route

    from archipelago.scholarly.contracts.okf_models import (
        PaperAuthor,
        PaperIdentifiers,
        PaperRecord,
        ProvenancePointer,
    )
    from archipelago.scholarly.intelligence.search import discover
    from archipelago.scholarly.intelligence.storage import ResearchStore

    monkeypatch.setenv("ARCHIPELAGO_RESEARCH_DB", str(tmp_path / "retry_research.sqlite3"))

    class FakeOrchestrator:
        def discover_with_status(
            self, query: str, limit: int
        ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            del query, limit
            paper = PaperRecord(
                paper_id="paper-1",
                title="Graph Neural Parameter Study",
                abstract="We evaluate message passing on citation graphs.",
                identifiers=PaperIdentifiers(
                    doi="10.1000/gnn-1",
                    openalex_id="https://openalex.org/W100",
                ),
                authors=[PaperAuthor(name="Ada Researcher", openalex_id="A100")],
                venue="Journal of Machine Learning",
                publication_date="2025-02-01",
                is_open_access=True,
            )
            prov = ProvenancePointer(
                source_type="openalex",
                artifact_sha256="a" * 64,
                source_url="https://openalex.org/W100",
            )
            return (
                [
                    {
                        "paper": paper,
                        "source": "openalex",
                        "provenance": prov,
                        "citation_count": 12,
                        "source_metadata": {"author_openalex_ids": ["A100"]},
                    }
                ],
                [{"source": "openalex", "status": "live", "record_count": 1}],
            )

    run = discover({"topic": "graph neural networks", "top_k": 1}, FakeOrchestrator())
    run["enrichment_queue"] = [
        {
            "entity_type": "author",
            "provider": "openalex",
            "author_id": "A100",
            "status": "ENRICHMENT_PENDING",
        }
    ]
    store = ResearchStore(tmp_path / "retry_research.sqlite3")
    run_id = store.save_run("owner-1", run)

    ctx = hosted_app.app.extensions["archipelago"]
    current_principal: dict[str, Any] = {"value": None}
    monkeypatch.setattr(
        ctx.auth,
        "principal",
        lambda: (
            current_principal["value"],
            None if current_principal["value"] else "missing_session",
        ),
    )

    monkeypatch.setattr(
        retry_route,
        "_retry_run_enrichment",
        lambda target_run: (
            target_run["author_observations"].append(
                {
                    "id": "A100",
                    "name": "Ada Researcher",
                    "provider": "openalex",
                    "metrics": {"h_index": 11, "i10_index": 12},
                }
            ),
            target_run.__setitem__("enrichment_queue", []),
            {"processed": 1, "resolved": 1, "remaining_pending": 0},
        )[-1],
    )

    client = hosted_app.app.test_client()
    path = f"/api/research/intelligence/runs/{run_id}/retry-enrichment"

    assert client.post(path).status_code == HTTP_UNAUTHORIZED

    current_principal["value"] = {"id": "other-user", "role": "faculty", "username": "other"}
    assert client.post(path).status_code == HTTP_NOT_FOUND

    current_principal["value"] = {"id": "owner-1", "role": "faculty", "username": "owner"}
    assert (
        client.post(
            "/api/research/intelligence/runs/00000000-0000-0000-0000-000000000000/retry-enrichment"
        ).status_code
        == HTTP_NOT_FOUND
    )

    resp = client.post(path)
    assert resp.status_code == HTTP_OK
    body = resp.get_json()
    assert body["run_id"] == run_id
    assert body["processed"] == 1
    assert body["resolved"] == 1
    assert body["remaining_pending"] == 0
    assert body["author_count"] == 1
    persisted = store.get_run(run_id, owner="owner-1")
    assert persisted is not None
    assert persisted["enrichment_queue"] == []
    assert len(persisted["author_observations"]) == 1


def test_host_research_vercel_boot_pages_assets_and_export_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """host_research boots on VERCEL with production SUPABASE_URL and proxies .xlsx schema headers."""
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SUPABASE_URL", "https://prod-example.supabase.co")
    monkeypatch.delenv("INFERENCE_SERVICE_URL", raising=False)
    monkeypatch.delenv("ARCHIPELAGO_RESEARCH_ORIGIN", raising=False)
    monkeypatch.syspath_prepend(str(HOST_RESEARCH))
    for name in ("app", "research_pages", "storage"):
        sys.modules.pop(name, None)

    try:
        module = importlib.import_module("app")
        module.app.config["TESTING"] = True
        assert module.research_backend_origin() == "https://archipelago-blond.vercel.app"

        client = module.app.test_client()
        for page_path in ("/research", "/research/topics"):
            page_resp = client.get(page_path)
            assert page_resp.status_code == HTTP_OK
            csp = page_resp.headers.get("Content-Security-Policy", "")
            assert "https://prod-example.supabase.co" in csp
            assert "https://archipelago-blond.vercel.app" in csp

        for asset in (
            "/research_metrics_ui.js",
            "/research_download.js",
            "/research_run_dossier.js",
            "/research_run_dossier.css",
        ):
            asset_resp = client.get(asset)
            assert asset_resp.status_code == HTTP_OK, asset

        monkeypatch.setattr(module, "verify_user", lambda token: token == "valid")
        upstream = Mock(
            status_code=HTTP_OK,
            content=b"PK\x03\x04",
            headers={
                "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "Content-Disposition": "attachment; filename=topic-run.xlsx",
                "X-Archipelago-Export-Schema": "relational-v3",
                "Cache-Control": "public, max-age=3600",
                "X-Content-Type-Options": "nosniff",
            },
        )
        monkeypatch.setattr(module.requests, "request", Mock(return_value=upstream))
        fwd = client.get(
            "/api/research/intelligence/runs/00000000-0000-0000-0000-000000000001/xlsx",
            headers={"Authorization": "Bearer valid"},
        )
        assert fwd.status_code == HTTP_OK
        assert fwd.headers.get("X-Archipelago-Export-Schema") == "relational-v3"
        assert fwd.headers.get("Content-Disposition") == "attachment; filename=topic-run.xlsx"
        assert fwd.headers.get("Cache-Control") == "private, no-store"
    finally:
        for name in ("app", "research_pages", "storage"):
            sys.modules.pop(name, None)


def test_vercel_wsgi_staging_guard_is_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """vercel_wsgi boots with production Supabase unless ARCHIPELAGO_REQUIRE_RESEARCH_STAGING=1."""
    if str(HOST_INFERENCE) not in sys.path:
        sys.path.insert(0, str(HOST_INFERENCE))
    import vercel_wsgi

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SUPABASE_URL", "https://prod-example.supabase.co")
    monkeypatch.delenv("ARCHIPELAGO_REQUIRE_RESEARCH_STAGING", raising=False)

    fake_nodes = {f"c_{idx}": {"summary": "s"} for idx in range(TEST_MIN_CONCEPTS)}
    fake_graph = SimpleNamespace(nodes=fake_nodes, corpus_source="full", graph_version="v1")
    fake_engine = SimpleNamespace(
        graph=fake_graph,
        books=[{"id": str(i)} for i in range(TEST_MIN_BOOKS)],
        cache_info={"source": "bundled"},
    )
    monkeypatch.setattr(vercel_wsgi, "install_shutdown_handlers", lambda: None)
    monkeypatch.setattr(vercel_wsgi, "build_context", lambda: SimpleNamespace(engine=fake_engine))
    monkeypatch.setattr(
        vercel_wsgi, "create_app", lambda ctx: importlib.import_module("flask").Flask(__name__)
    )

    app = vercel_wsgi.create_vercel_app()
    assert app is not None

    monkeypatch.setenv("ARCHIPELAGO_REQUIRE_RESEARCH_STAGING", "1")
    with pytest.raises(
        RuntimeError, match="Release blocked: Supabase project is not Research Staging"
    ):
        vercel_wsgi.create_vercel_app()


def test_rankable3_workbook_has_only_three_sheets_with_author_indices() -> None:
    """mode='rankable3' exports only Authors, Publications, Papers with deterministic indices."""
    from io import BytesIO

    from openpyxl import load_workbook

    from archipelago.scholarly.intelligence.enrichment_metrics import (
        enrich_author_observations_with_bibliometrics,
    )
    from archipelago.scholarly.intelligence.workbook import build_workbook

    papers = [
        {
            "paper_id": "p1",
            "title": "Deterministic Graph Scaling",
            "doi": "10.1000/graph-1",
            "year": 2024,
            "venue": "Journal of Graph ML",
            "citation_count": 25,
            "reference_count": 12,
            "authors": [{"name": "Ada Researcher", "openalex_id": "A100"}],
            "source_metadata": {"author_openalex_ids": ["A100"]},
            "venue_details": {
                "venue_name": "Journal of Graph ML",
                "venue_type": "journal",
                "h_index": 42,
                "two_year_mean_citedness": 3.4,
                "provider": "openalex",
            },
        }
    ]
    author_obs = [
        {
            "id": "A100",
            "openalex_id": "A100",
            "name": "Ada Researcher",
            "provider": "openalex",
            "enrichment_status": "AVAILABLE",
            "metrics": {"publication_count": 1, "citation_count": 25},
        }
    ]
    enrich_author_observations_with_bibliometrics(papers, author_obs, session=None)
    run = {
        "options": {"topic": "graph scaling"},
        "retrieved_at": "2026-12-05T12:00:00Z",
        "papers": papers,
        "author_observations": author_obs,
    }
    book = load_workbook(BytesIO(build_workbook(run, mode="rankable3").getvalue()))
    assert book.sheetnames == ["Authors", "Publications", "Papers"]

    authors_ws = book["Authors"]
    a_col = {c.value: i for i, c in enumerate(authors_ws[1], 1)}
    assert authors_ws.cell(2, a_col["h_index"]).value == 1
    assert authors_ws.cell(2, a_col["i10_index"]).value == 1
    assert authors_ws.cell(2, a_col["i20_index"]).value == 1
    assert authors_ws.cell(2, a_col["g_index"]).value == 1

    papers_ws = book["Papers"]
    p_col = {c.value: i for i, c in enumerate(papers_ws[1], 1)}
    assert papers_ws.cell(2, p_col["lead_author_h_index"]).value == 1
    assert papers_ws.cell(2, p_col["lead_author_i10_index"]).value == 1
    assert papers_ws.cell(2, p_col["lead_author_i20_index"]).value == 1
    assert papers_ws.cell(2, p_col["venue_h_index"]).value == 42
