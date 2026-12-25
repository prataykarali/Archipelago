"""Regression tests for Second Test Repair Campaign fixes in Blue pipeline."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import openpyxl
import pytest

from archipelago.scholarly.discovery.crossref_adapter import CrossrefAdapter
from archipelago.scholarly.discovery.live_sources import LiveResearchSources
from archipelago.scholarly.intelligence import enrichment, identity_recovery
from archipelago.scholarly.intelligence.bibliometric_values import (
    paper_metrics,
    publication_metrics,
)
from archipelago.scholarly.intelligence.workbook_compact import build_compact_workbook
from archipelago.scholarly.intelligence.workbook_rankable import build_rankable_workbook


class _FakeResp:
    def __init__(self, status_code: int, payload: dict[str, Any] | None = None) -> None:
        self.status_code = status_code
        self.headers = {"content-type": "application/json"}
        self._payload = payload or {}
        self.content = b'{"results": []}'
        self.ok = 200 <= status_code < 300

    def json(self) -> dict[str, Any]:
        return self._payload

    def raise_for_status(self) -> None:
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.mark.unit
def test_identity_recovery_oa_429_falls_back_to_mailto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENALEX_API_KEY", "dummy-test-key")
    seen_params: list[dict[str, Any]] = []

    class _Sess:
        def get(self, _url: str, params: dict[str, Any], **_kw: Any) -> _FakeResp:
            seen_params.append(dict(params))
            return _FakeResp(429) if "api_key" in params else _FakeResp(200, {"results": []})

    data, err = identity_recovery._oa_get(_Sess(), "https://api.openalex.org/works", {"per-page": 1})
    assert err is None and data == {"results": []}
    assert len(seen_params) == 2
    assert "api_key" in seen_params[0]
    assert "api_key" not in seen_params[1] and "mailto" in seen_params[1]


@pytest.mark.unit
def test_enrichment_oa_429_falls_back_to_mailto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENALEX_API_KEY", "dummy-test-key")
    monkeypatch.setenv("OPENALEX_MAILTO", "test@example.org")
    seen_params: list[dict[str, Any]] = []

    class _Sess:
        def get(self, _url: str, params: dict[str, Any], **_kw: Any) -> _FakeResp:
            seen_params.append(dict(params))
            return _FakeResp(429) if "api_key" in params else _FakeResp(200, {"results": [{"id": "S1"}]})

    data, err = enrichment._get_json_with_retry(_Sess(), "https://api.openalex.org/sources", {"per-page": 1})
    assert err is None and data == {"results": [{"id": "S1"}]}
    assert len(seen_params) == 2
    assert "api_key" in seen_params[0]
    assert "api_key" not in seen_params[1] and "mailto" in seen_params[1]


@pytest.mark.unit
def test_live_sources_oa_429_falls_back_to_mailto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENALEX_API_KEY", "dummy-test-key")
    seen_params: list[dict[str, Any]] = []

    class _FakeReliability:
        def get(self, _sess: Any, _src: str, _url: str, params: dict[str, Any], **_kw: Any) -> tuple[_FakeResp, str | None]:
            seen_params.append(dict(params))
            if "api_key" in params:
                return _FakeResp(429), "HTTP 429"
            return _FakeResp(200, {"results": []}), None

    monkeypatch.setattr("archipelago.scholarly.discovery.resilient_http.reliability_client", lambda: _FakeReliability())
    src = LiveResearchSources()
    resp = src.search("openalex", "botany", limit=5, max_pages=1)
    assert resp.status == "live_empty"
    assert len(seen_params) == 2
    assert "api_key" in seen_params[0] and "api_key" not in seen_params[1]


@pytest.mark.unit
def test_crossref_unescapes_entities_and_rejects_late_migration_date() -> None:
    adapter = CrossrefAdapter()
    item_conf = {
        "DOI": "10.2514/6.2007-5154",
        "title": ["AI &amp;amp; Rocketry"],
        "container-title": ["43rd AIAA Joint Propulsion Conference &amp;amp; Exhibit"],
        "publisher": "AIAA &amp; Co.",
        "published-print": {"date-parts": [[2007, 7, 8]]},
        "published-online": {"date-parts": [[2012, 6, 18]]},
        "issued": {"date-parts": [[2007, 7, 8]]},
        "author": [{"given": "Jane", "family": "Doe"}],
    }
    res = adapter._transform_item(item_conf, "0" * 64)
    assert res["paper"].title == "AI & Rocketry"
    assert res["paper"].venue == "43rd AIAA Joint Propulsion Conference & Exhibit"
    assert res["source_metadata"]["publisher"] == "AIAA & Co."
    assert res["paper"].publication_date == "2007-07-08"
    assert res["source_metadata"]["first_online_date"] is None

    item_month = {
        "DOI": "10.1017/s002555720020644x",
        "title": ["Book Review"],
        "container-title": ["AI &amp; SOCIETY"],
        "published-print": {"date-parts": [[1945, 2]]},
        "published-online": {"date-parts": [[2016, 11, 3]]},
        "issued": {"date-parts": [[1945, 2]]},
        "author": [{"given": "Frank", "family": "Sandon"}],
    }
    res_m = adapter._transform_item(item_month, "0" * 64)
    assert res_m["paper"].venue == "AI & SOCIETY"
    assert res_m["paper"].publication_date == "1945-02"
    assert res_m["source_metadata"]["first_online_date"] is None


@pytest.mark.unit
def test_opencitations_same_universe_and_month_date_exposure() -> None:
    run = {"retrieved_at": "2026-12-25T00:00:00Z"}
    mismatch_paper = {
        "citation_count": 0,
        "publication_date": "1995-01",
        "opencitations_metrics": {
            "provider": "opencitations",
            "status": "COMPLETE",
            "classification_complete": True,
            "incoming_citation_count": 1,
            "author_self_count": 0,
            "author_nonself_count": 1,
        },
    }
    m = paper_metrics(mismatch_paper, run)
    assert m["Non-self citation count"] == "INSUFFICIENT_SOURCE_DATA"
    assert m["Self-citation count"] == "INSUFFICIENT_SOURCE_DATA"
    assert m["Self-citation rate (%)"] == "INSUFFICIENT_SOURCE_DATA"

    match_paper = {
        "citation_count": 10,
        "publication_date": "1995-01",
        "publication_type": "book-review",
        "fwci": 2.5,
        "opencitations_metrics": {
            "provider": "opencitations",
            "status": "COMPLETE",
            "classification_complete": True,
            "incoming_citation_count": 10,
            "author_self_count": 2,
            "author_nonself_count": 8,
        },
    }
    m2 = paper_metrics(match_paper, run)
    assert m2["Non-self citation count"] == 8
    assert m2["Self-citation count"] == 2
    assert m2["Self-citation rate (%)"] == pytest.approx(20.0)
    assert m2["Citations per year"] is not None and m2["Citations per year"] > 0
    assert m2["FWCI"] is None


@pytest.mark.unit
def test_conference_scoping_and_base_expanded_label_parity() -> None:
    details_conf = {
        "provider": "openalex",
        "id": "https://openalex.org/S7407089015",
        "name": "JPC &amp;amp; Exhibit",
        "venue_category": "peer_reviewed_conference",
        "h_index": 62,
        "i10_index": 1537,
        "cited_by_count": 47284,
        "works_count": 5406,
        "openalex_2yr_mean_citedness": 0.0,
    }
    assert publication_metrics(details_conf)["Two-year mean citedness"] is None

    run = {
        "retrieved_at": "2026-12-25T00:00:00Z",
        "papers": [
            {
                "paper_id": "p1",
                "title": "Test &amp;amp; Paper",
                "url": "https://openalex.org/W123",
                "source": "openalex",
                "citation_provider": "openalex",
                "identifiers": {"doi": "10.2514/6.2007-5154", "openalex_id": "https://openalex.org/W123"},
                "year": 2007,
                "publication_date": "2007-07-08",
                "first_online_date": "2012-06-18",
                "publication_type": "editorial",
                "doi": "10.2514/6.2007-5154",
                "venue": "JPC &amp;amp; Exhibit",
                "venue_details": details_conf,
                "authors": [{"name": "Alice Smith"}],
                "source_metadata": {"author_openalex_ids": ["A1"], "venue_id": "https://openalex.org/S7407089015"},
                "citation_count": 1,
                "provenance": [{"source_type": "openalex", "source_url": "https://openalex.org/W123"}],
            }
        ],
        "author_observations": [
            {
                "id": "A1",
                "name": "Alice Smith",
                "provider": "openalex",
                "enrichment_status": "AVAILABLE",
                "metrics": {"h_index": 3, "i10_index": 1, "citation_count": 12, "publication_count": 4},
            }
        ],
    }
    wb_full = openpyxl.load_workbook(BytesIO(build_rankable_workbook(run).getvalue()))
    wb_comp = openpyxl.load_workbook(BytesIO(build_compact_workbook(run).getvalue()))

    # Conference scoping on full workbook
    vws = wb_full["PUBLICATIONS"]
    vcols = {vws.cell(1, c).value: c for c in range(1, vws.max_column + 1)}
    assert vws.cell(2, vcols["Venue Name"]).value == "JPC & Exhibit"
    assert vws.cell(2, vcols["ISSN-L"]).value == "NOT_APPLICABLE"
    assert vws.cell(2, vcols["DOAJ Indexed"]).value == "NOT_APPLICABLE"
    assert vws.cell(2, vcols["Journal Impact Factor (JIF)"]).value == "NOT_APPLICABLE"
    assert vws.cell(2, vcols["Two-year mean citedness"]).value == "NOT_APPLICABLE"
    assert vws.cell(2, vcols["CiteScore"]).value == "LICENSE_RESTRICTED"

    # Paper unescape + migration-date guard + editorial FWCI
    pws = wb_full["PAPERS"]
    pcols = {pws.cell(1, c).value: c for c in range(1, pws.max_column + 1)}
    assert pws.cell(2, pcols["Paper Title"]).value == "Test & Paper"
    assert pws.cell(2, pcols["First Public Date"]).value == "2007-07-08"
    assert pws.cell(2, pcols["FWCI"]).value == "NOT_APPLICABLE"

    # Author label parity between compact and full
    af = wb_full["AUTHORS"]
    ac = wb_comp["AUTHORS"]
    af_cols = {af.cell(1, c).value: c for c in range(1, af.max_column + 1)}
    ac_cols = {ac.cell(1, c).value: c for c in range(1, ac.max_column + 1)}
    for col in ("Profile Completeness", "Ranking Eligibility"):
        assert af.cell(2, af_cols[col]).value == ac.cell(2, ac_cols[col]).value
    assert af.cell(2, af_cols["Ranking Eligibility"]).value == "Eligible (global profile only; not auto-qualified for topic ranking)"


@pytest.mark.unit
def test_inventory_uses_page_pagination_and_5pct_tolerance(monkeypatch: pytest.MonkeyPatch) -> None:
    from archipelago.scholarly.intelligence import inventory_enrichment

    monkeypatch.setenv("OPENALEX_API_KEY", "dummy-test-key")
    seen_params: list[dict[str, Any]] = []

    def _fake_get(_sess: Any, _url: str, params: dict[str, Any], **_kw: Any) -> tuple[dict[str, Any], None]:
        seen_params.append(dict(params))
        return {"meta": {"count": 100}, "results": []}, None

    monkeypatch.setattr(inventory_enrichment, "_get_json_with_retry", _fake_get)
    monkeypatch.setattr(inventory_enrichment, "reserve_budget", lambda *_a, **_kw: (True, {}))

    inventory_enrichment._fetch_page("author", "A1", "*", 2, object(), page_size=100)
    assert "page" in seen_params[0] and seen_params[0]["page"] == 2
    assert "cursor" not in seen_params[0]

    # 95 fetched vs 100 expected (5% gap) marks COMPLETE under aligned tolerance
    state: dict[str, Any] = {
        "works": [{"id": f"W{i}", "cited_by_count": 1, "publication_year": 2020} for i in range(95)],
        "expected_count": 100,
    }
    data = {
        "meta": {"count": 100, "next_cursor": None},
        "results": [],
    }
    done = inventory_enrichment._merge_works_page("author", "A1", state, data, page=1, page_size=100)
    assert done is True
    assert state["status"] == "COMPLETE"


@pytest.mark.unit
def test_resilient_http_oa_429_falls_back_to_mailto() -> None:
    from archipelago.scholarly.discovery.resilient_http import ProviderReliabilityClient

    seen_params: list[dict[str, Any]] = []

    class _Sess:
        def get(self, _url: str, params: dict[str, Any], **_kw: Any) -> _FakeResp:
            seen_params.append(dict(params))
            return _FakeResp(429) if "api_key" in params else _FakeResp(200, {"results": []})

    client = ProviderReliabilityClient()
    resp, err = client.get(
        _Sess(),
        "openalex",
        "https://api.openalex.org/works",
        params={"search": "rag", "api_key": "dummy-key", "mailto": "a@b.c"},
        ttl_seconds=0.0,
        max_retries=0,
    )
    assert resp is not None and resp.status_code == 200 and err is None
    assert len(seen_params) == 2
    assert "api_key" in seen_params[0] and "api_key" not in seen_params[1]


@pytest.mark.unit
def test_oa_lookup_doi_maps_arxiv_and_prefers_explicit_doi() -> None:
    assert enrichment._oa_lookup_doi({"identifiers": {"arxiv_id": "2401.12345v2"}}) == "10.48550/arxiv.2401.12345"
    assert enrichment._oa_lookup_doi({"doi": "https://doi.org/10.1000/XYZ", "identifiers": {"arxiv_id": "2401.12345v2"}}) == "10.1000/xyz"
    assert enrichment._oa_lookup_doi({"identifiers": {}}) is None


@pytest.mark.unit
def test_index_oa_by_doi_matches_arxiv_resolved_to_published_journal() -> None:
    item = {
        "id": "https://openalex.org/W4411550731",
        "doi": "https://doi.org/10.1109/tsp.2025.3582082",
        "ids": {"arxiv": "https://arxiv.org/abs/2401.12345"},
        "locations": [
            {"doi": "https://doi.org/10.48550/arxiv.2401.12345", "landing_page_url": "http://arxiv.org/abs/2401.12345"}
        ],
    }
    by_doi = enrichment._index_oa_by_doi([item])
    assert by_doi["10.1109/tsp.2025.3582082"]["id"] == "https://openalex.org/W4411550731"
    assert by_doi["10.48550/arxiv.2401.12345"]["id"] == "https://openalex.org/W4411550731"



