"""Unit tests for the 16-tab non-ranked relational-v3 .xlsx workbook export."""

from __future__ import annotations

from datetime import date
import importlib
from io import BytesIO
import math
from pathlib import Path
import sys
from typing import Any
import warnings

from openpyxl import load_workbook  # type: ignore[import-untyped]
import pytest

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.contracts.okf_v2_fields import OKF_SEMANTIC_RELATIONS
from archipelago.scholarly.intelligence import workbook
from archipelago.scholarly.intelligence.workbook import (
    HEADERS,
    SUPPORTED_EXPORT_MODES,
    build_workbook,
    safe_cell,
)

pytestmark = pytest.mark.unit

EXPECTED_SHEET_COUNT = 16
MAX_SHEET_TITLE_LEN = 31
PK_ZIP_SIGNATURE = b"PK\x03\x04"
EXPECTED_H_INDEX = 12
EXPECTED_I20_INDEX = 8
EXPECTED_I100_INDEX = 2
EXPECTED_OA_CITATIONS = 15
EXPECTED_S2_CITATIONS = 22
ZERO_VALUE = 0


def _rich_run() -> dict[str, Any]:
    return {
        "run_id": "run-relational-001",
        "options": {"topic": "graph neural networks"},
        "retrieved_at": "2026-12-05T12:00:00Z",
        "sources": [{"source": "openalex", "status": "live", "record_count": 2}],
        "enrichment_audit": {
            "providers": {
                "openalex": {"attempts": 2, "successes": 2, "failures": []},
                "semantic_scholar": {
                    "attempts": 1,
                    "successes": 0,
                    "failures": [{"entity_id": "s2:99", "error": "429 rate limited"}],
                },
            }
        },
        "enrichment_queue": [{"entity_id": "author:A999", "provider": "openalex"}],
        "institutions": [
            {
                "institution_id": "inst:ror:012345",
                "name": "Example Institute of Tech",
                "ror_id": "https://ror.org/012345",
                "country_code": "US",
                "publication_count": 1200,
                "citation_count": 45000,
                "institution_h_index": 95,
                "field_status": "VERIFIED",
                "provider": "openalex",
            }
        ],
        "author_observations": [
            {
                "id": "A100",
                "name": "Alice Researcher",
                "provider": "openalex",
                "enrichment_status": "AVAILABLE",
                "orcid": "0000-0001-1111-2222",
                "retrieved_at": "2026-12-05T12:00:00Z",
                "metrics": {
                    "h_index": EXPECTED_H_INDEX,
                    "i10_index": 14,
                    "i20_index": EXPECTED_I20_INDEX,
                    "i100_index": EXPECTED_I100_INDEX,
                    "g_index": 18,
                    "m_quotient": 1.2,
                    "e_index": 6.5,
                    "total_publications": 30,
                    "total_citations": 900,
                    "mean_citations": 30.0,
                    "median_citations": 15.0,
                    "max_citations": 200,
                    "first_publication_year": 2016,
                    "career_duration_years": 11,
                    "highly_cited_count": 2,
                    "highly_cited_threshold": 100,
                    "inventory_size": 30,
                    "expected_size": 30,
                    "coverage": 1.0,
                    "completeness_status": "complete",
                    "time_window": "all_years",
                },
            },
            {
                "id": "s2:200",
                "name": "Alice Researcher",
                "provider": "semantic_scholar",
                "enrichment_status": "AVAILABLE",
                "semantic_scholar_id": "200",
                "retrieved_at": "2026-12-05T12:00:00Z",
                "metrics": {"h_index": 11, "i10_index": 13, "total_publications": 28},
            },
        ],
        "papers": [
            {
                "paper_id": "p-first",
                "collection_order": 1,
                "title": "First Retrieved Study",
                "year": 2020,
                "publication_date": "2020-05-01",
                "doi": "10.1000/first",
                "url": "https://example.org/p-first",
                "volume": "12",
                "issue": "3",
                "pages": "10-25",
                "oa_status": "gold",
                "is_open_access": True,
                "full_text_availability": "oa_pdf",
                "venue": "Journal of Graphs",
                "citation_count": EXPECTED_OA_CITATIONS,
                "citation_provider": "openalex",
                "citation_observations": [
                    {"provider": "openalex", "count": EXPECTED_OA_CITATIONS},
                    {"provider": "semantic_scholar", "count": EXPECTED_S2_CITATIONS},
                ],
                "citation_metrics": {
                    "citations_per_year": 2.5,
                    "citation_velocity": 3.0,
                    "non_self_citations": 12,
                },
                "identifiers": {
                    "doi": "10.1000/first",
                    "openalex_id": "https://openalex.org/W1",
                    "pmid": "123456",
                    "pmcid": "PMC123",
                    "dblp_key": "journals/jg/First20",
                    "openaire_id": "oa:1",
                    "datacite_doi": "10.5000/dc1",
                },
                "authors": [
                    {
                        "name": "Alice Researcher",
                        "orcid": "0000-0001-1111-2222",
                        "institutions": ["Example Institute of Tech"],
                    },
                    {"name": "Bob Collaborator"},
                ],
                "source_metadata": {
                    "author_openalex_ids": ["https://openalex.org/A100", None],
                    "author_s2_ids": ["200", None],
                    "venue_id": "https://openalex.org/S10",
                },
                "venue_details": {
                    "id": "S10",
                    "name": "Journal of Graphs",
                    "provider": "openalex",
                    "openalex_2yr_mean_citedness": 3.4,
                    "works_count": 400,
                    "cited_by_count": 5000,
                    "h_index": 35,
                    "i10_index": 120,
                    "licensed_metrics_status": "LICENSE_RESTRICTED",
                },
                "okf_relevance": {"extends": ["p-second"], "uses": ["Cora"]},
                "verified_extractions": [
                    {
                        "group": "experiments",
                        "field": "dataset",
                        "value": "Cora",
                        "independently_verified": True,
                        "evidence_text": "Evaluated on Cora.",
                        "field_status": "VERIFIED",
                    }
                ],
                "reproducibility_integrity": {
                    "code_repo_urls": ["https://github.com/example/code"],
                    "dataset_doi": "10.5000/cora",
                    "retraction_status": "not_retracted",
                },
                "grants": [{"funder_name": "NSF", "award_id": "NSF-123"}],
                "field_statuses": {
                    "zero_verified": {"value": ZERO_VALUE, "status": "VERIFIED"},
                    "zero_unavailable": {"value": ZERO_VALUE, "status": "NOT_REPORTED"},
                },
                "provenance": [
                    {"source_type": "openalex", "source_url": "https://openalex.org/W1"}
                ],
            },
            {
                "paper_id": "p-second",
                "collection_order": 2,
                "title": "Second Retrieved Survey",
                "year": 2025,
                "publication_date": "2025-02-15",
                "doi": "10.1000/second",
                "url": "https://example.org/p-second",
                "venue": "Workshop X",
                "citation_count": ZERO_VALUE,
                "citation_provider": "openalex",
                "authors": [{"name": "Alice Researcher", "orcid": "0000-0001-1111-2222"}],
                "source_metadata": {"author_openalex_ids": ["https://openalex.org/A100"]},
                "provenance": [
                    {"source_type": "openalex", "source_url": "https://openalex.org/W2"}
                ],
                "field_statuses": {"citation_count": "VERIFIED"},
            },
        ],
    }


def test_relational_workbook_has_16_valid_tabs_and_no_rankable_routing() -> None:
    run = _rich_run()
    for mode in SUPPORTED_EXPORT_MODES:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            stream = build_workbook(run, mode=mode)
        assert not [w for w in caught if issubclass(w.category, UserWarning)]
        raw = stream.getvalue()
        assert raw.startswith(PK_ZIP_SIGNATURE)
        book = load_workbook(BytesIO(raw))
        assert len(book.sheetnames) == EXPECTED_SHEET_COUNT
        assert book.sheetnames == list(HEADERS)
        assert all(len(title) <= MAX_SHEET_TITLE_LEN for title in book.sheetnames)

    with pytest.raises(ValueError, match="invalid_export_mode"):
        build_workbook(run, mode="csv")


def test_no_ranking_headers_retrieval_order_and_dedup_metrics() -> None:
    book = load_workbook(BytesIO(build_workbook(_rich_run()).getvalue()))
    for ws in book:
        headers = [c.value for c in ws[1]]
        assert not any(
            ("score" in str(h).lower() and h != "CiteScore") or "rank" in str(h).lower()
            for h in headers
        )
    papers = book["Papers"]
    pcol = {c.value: i for i, c in enumerate(papers[1], 1)}
    assert [papers.cell(r, pcol["Paper Title"]).value for r in (2, 3)] == [
        "First Retrieved Study",
        "Second Retrieved Survey",
    ]
    assert papers.cell(2, pcol["publication_date"]).number_format == "yyyy-mm-dd"
    assert isinstance(papers.cell(2, pcol["publication_date"]).value.date(), date)
    assert papers.cell(2, pcol["volume"]).value == "12"
    assert papers.cell(3, pcol["primary_citation_count"]).value == ZERO_VALUE
    assert book["Authors"].max_row == 3  # 2 distinct canonical authors (Alice + Bob)

    abib = book["Author Bibliometrics"]
    acol = {c.value: i for i, c in enumerate(abib[1], 1)}
    alice_rows = [
        r for r in range(2, abib.max_row + 1) if abib.cell(r, acol["h_index"]).value in (12, 11)
    ]
    assert len(alice_rows) == 2
    assert abib.cell(alice_rows[0], acol["i20_index"]).value == EXPECTED_I20_INDEX
    assert abib.cell(alice_rows[0], acol["i100_index"]).value == EXPECTED_I100_INDEX

    c_rows = [
        (r[1], r[2], r[18])
        for r in book["Citation Metrics"].iter_rows(min_row=2, values_only=True)
        if r[0] == "p-first"
    ]
    assert c_rows == [
        ("openalex", EXPECTED_OA_CITATIONS, True),
        ("semantic_scholar", EXPECTED_S2_CITATIONS, True),
    ]

    vbib = book["Venue Bibliometrics"]
    vcol = {c.value: i for i, c in enumerate(vbib[1], 1)}
    assert vbib.cell(2, vcol["openalex_2yr_mean_citedness"]).value == 3.4
    assert vbib.cell(2, vcol["official_jif"]).value is None
    assert vbib.cell(2, vcol["official_jif_status"]).value == FieldStatus.LICENSE_RESTRICTED.value
    assert vbib.cell(2, vcol["CiteScore"]).value is None
    assert vbib.cell(2, vcol["scopus_metrics_status"]).value == FieldStatus.LICENSE_RESTRICTED.value


def _col_vals(ws: Any, header: str) -> list[Any]:
    idx = [c.value for c in ws[1]].index(header) + 1
    return [ws.cell(r, idx).value for r in range(2, ws.max_row + 1)]


def test_dictionary_metrics_okf_evidence_and_health() -> None:
    book = load_workbook(BytesIO(build_workbook(_rich_run()).getvalue()))
    dd = book["Data Dictionary"]
    assert set(_col_vals(dd, "section")) == {"Run Snapshot", "Sheet Aliases", "Column Dictionary"}
    aliases = {
        dd.cell(r, 2).value: dd.cell(r, 3).value
        for r in range(2, dd.max_row + 1)
        if dd.cell(r, 1).value == "Sheet Aliases"
    }
    assert aliases["Provider Health and Extraction Errors"] == "Provider Health & Errors"
    metrics = set(_col_vals(book["Metric Definitions"], "metric_id"))
    assert {
        "h_index",
        "e_index",
        "openalex_2yr_mean_citedness",
        "official_jif",
        "okf_semantic_relations",
    } <= metrics
    assert {"extends", "uses"} <= set(_col_vals(book["Citation Relationships"], "relation_type"))
    assert {"extends", "uses"} <= OKF_SEMANTIC_RELATIONS
    assert _col_vals(book["Methods and Datasets"], "claim_kind")[0] == "independently_verified"
    assert _col_vals(book["Methods and Datasets"], "independently_verified")[0] is True
    assert {"code_repo", "dataset_doi", "retraction_notice"} <= set(
        _col_vals(book["Research Artifacts"], "artifact_type")
    )
    assert book["Funding and Grants"].cell(2, 2).value == "NSF"
    assert {"VERIFIED", "NOT_REPORTED"} <= set(
        _col_vals(book["Provenance and Field Status"], "field_status")
    )
    z_rows = {
        r[2]: (r[3], r[4])
        for r in book["Provenance and Field Status"].iter_rows(min_row=2, values_only=True)
    }
    assert z_rows["zero_verified"] == ("0", "VERIFIED")
    assert z_rows["zero_unavailable"] == (None, "NOT_REPORTED")
    assert {"live", "RATE_LIMITED", "ENRICHMENT_PENDING"} <= set(
        _col_vals(book["Provider Health & Errors"], "health_status")
    )
    abib = book["Author Bibliometrics"]
    bob_idx = _col_vals(abib, "field_status").index(FieldStatus.IDENTITY_AMBIGUOUS.value)
    assert _col_vals(abib, "h_index")[bob_idx] is None


def test_safe_cell_formula_sanitization_and_empty_run() -> None:
    for payload in ("=cmd", "+SUM(1,2)", "-2+3", "@evil", "\t=cmd", "\r=cmd", "  =cmd"):
        assert safe_cell(payload) == "'" + payload
    assert safe_cell(math.nan) is None and safe_cell(math.inf) is None
    assert len(safe_cell("x" * 35000)) == 32000
    orig = workbook.safe_cell
    try:
        workbook.safe_cell = lambda v: "GUARDED" if v == "trigger" else orig(v)
        empty = {
            "options": {"topic": "empty"},
            "retrieved_at": "2026-12-05T00:00:00Z",
            "papers": [],
        }
        book = load_workbook(BytesIO(build_workbook(empty).getvalue()))
        assert len(book.sheetnames) == EXPECTED_SHEET_COUNT and book["Papers"].max_row == 1
        guarded = {
            "options": {"topic": "guard"},
            "retrieved_at": "2026-12-05T00:00:00Z",
            "papers": [{"paper_id": "p-guard", "title": "trigger", "authors": []}],
        }
        g_book = load_workbook(BytesIO(build_workbook(guarded).getvalue()))
        pcol = {c.value: i for i, c in enumerate(g_book["Papers"][1], 1)}
        assert g_book["Papers"].cell(2, pcol["Paper Title"]).value == "GUARDED"
    finally:
        workbook.safe_cell = orig


def test_xlsx_route_emits_relational_v3_and_rejects_invalid_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    host_dir = Path(__file__).resolve().parents[2] / "host_inference"
    if str(host_dir) not in sys.path:
        sys.path.insert(0, str(host_dir))
    monkeypatch.setenv("ARCHIPELAGO_RESEARCH_DB", str(tmp_path / "research.sqlite3"))
    from archipelago.scholarly.intelligence.storage import ResearchStore

    owner_id = "00000000-0000-0000-0000-000000000001"
    run_id = ResearchStore(tmp_path / "research.sqlite3").save_run(owner_id, _rich_run())
    sys.modules.pop("server", None)
    server = importlib.import_module("server")
    try:
        ctx = server.app.extensions["archipelago"]
        monkeypatch.setattr(ctx.limiter, "check_api", lambda: (False, 0))
        monkeypatch.setattr(
            ctx.auth,
            "principal",
            lambda: ({"id": owner_id, "role": "faculty", "username": "u", "token": "t"}, None),
        )
        client = server.app.test_client()
        for query in ("", "?mode=standard", "?mode=advanced", "?mode=relational"):
            resp = client.get(f"/api/research/intelligence/runs/{run_id}/xlsx{query}")
            assert resp.status_code == 200
            assert resp.headers.get("X-Archipelago-Export-Schema") == "relational-v3"
            assert resp.data.startswith(PK_ZIP_SIGNATURE)
            assert "spreadsheetml.sheet" in resp.mimetype
        bad = client.get(f"/api/research/intelligence/runs/{run_id}/xlsx?mode=csv")
        assert bad.status_code == 400
    finally:
        sys.modules.pop("server", None)
