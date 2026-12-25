"""Parity tests verifying gold-standard 3-sheet Excel export against test.xlsx spec."""

from __future__ import annotations

from io import BytesIO
import math
from pathlib import Path
import sys
from typing import Any

import openpyxl
import pytest

HOST_INFERENCE_ROOT = str(Path(__file__).resolve().parents[2] / "host_inference")
if HOST_INFERENCE_ROOT not in sys.path:
    sys.path.insert(0, HOST_INFERENCE_ROOT)

from archipelago.scholarly.intelligence import budget_guard, inventory_enrichment  # noqa: E402
from archipelago.scholarly.intelligence.bibliometric_values import paper_metrics  # noqa: E402
from archipelago.scholarly.intelligence.run_dossier import build_run_dossier  # noqa: E402
from archipelago.scholarly.intelligence.workbook_rankable import (  # noqa: E402
    IDENTITY_COLUMNS,
    build_rankable_workbook,
)

EXPECTED_AUTHORS_HEADERS = (
    "Author ID", "Author Name", "ORCID", "OpenAlex Author ID", "Semantic Scholar Author ID",
    "Current Affiliation", "Country", "Historical Affiliations", "Profile URL",
    "Research Interests", "Cohort Paper IDs & Positions", "Identity Confidence",
    "Profile Completeness", "Ranking Eligibility", "h-index", "i10-index", "i20-index",
    "i50-index", "i100-index", "g-index", "e-index", "m-quotient", "h5-index",
    "Total citations", "Total publications", "Citations (1 year)", "Citations (3 years)",
    "Citations (5 years)", "Mean citations", "Median citations", "Maximum citations",
    "Citation velocity", "Citation acceleration", "FWCI", "Self-citation rate",
    "Non-self citations", "Career duration", "Publications per year", "Co-author count",
    "First-author paper count", "Corresponding-author paper count", "Uncited paper percentage",
)
EXPECTED_PUBLICATIONS_HEADERS = (
    "Venue ID", "Venue Name", "Venue Category", "Print / Electronic ISSN", "ISSN-L",
    "Publisher", "Official Website", "Subject Categories", "DOAJ Indexed", "Scopus Indexed",
    "Web of Science Indexed", "Ranking Year / Category", "Metric Scope",
    "Journal Impact Factor (JIF)", "Five-year Impact Factor", "CiteScore",
    "CiteScore Percentile", "SJR", "SNIP", "Eigenfactor Score",
    "Normalized Eigenfactor Score", "Article Influence Score", "Immediacy Index",
    "h-index", "h5-index", "h5-median", "i10-index", "i100-index", "g-index",
    "Journal Quartile (1–4)", "Citation Percentile", "Total citations",  # noqa: RUF001
    "Total publications", "Mean citations per paper", "Median citations per paper",
    "Two-year mean citedness", "Acceptance rate (%)", "Self-citation rate (%)", "FWCI",
    "Cited publication percentage", "Uncited publication percentage",
    "Cited half-life", "Citing half-life",
)
EXPECTED_PAPERS_HEADERS = (
    "Paper ID", "Paper Title", "Authors", "Author IDs", "Venue", "Venue Category",
    "Venue ID", "Year", "First Public Date", "Citation Snapshot Date",
    "Affiliation Metadata", "DOI", "Provider URL", "Repository / OA URL", "Date Precision",
    "Total citation count", "Influential citation count", "Non-self citation count",
    "Self-citation count", "Self-citation rate (%)", "Reference count",
    "Citations (1 year)", "Citations (3 years)", "Citations (5 years)",
    "Citations per year", "Citation velocity", "Citation acceleration", "FWCI", "RCR",
    "CNCI", "FCR", "Field-normalized citation percentile",
    "Publication-year citation percentile", "Altmetric Attention Score", "Download count",
    "View count", "Reader count", "Author count", "Institution count",
    "Collaborating country count",
)


def _sample_run() -> dict[str, Any]:
    return {
        "retrieved_at": "2026-12-03T00:00:00Z",
        "options": {"topic": "geographies of extinction"},
        "papers": [
            {
                "paper_id": "452e4001-5289-509e-9dbe-b04d6f1dd8dc",
                "title": "Geographies of Extinction",
                "year": 2020,
                "publication_date": "2020-05-01",
                "retrieved_at": "2026-12-03T00:00:00Z",
                "doi": "10.1215/22011919-8142374",
                "url": "https://openalex.org/W3033460807",
                "oa_url": "https://read.dukeupress.edu/environmental-humanities/article-pdf/12/1/296.pdf",
                "venue": "Environmental Humanities",
                "published_vs_preprint": "published",
                "citation_count": 32,
                "influential_citations": 0,
                "reference_count": 45,
                "fwci": 2.4,
                "citation_normalized_percentile": {"value": 0.91},
                "cited_by_percentile_year": {"min": 95, "max": 95},
                "institutions_distinct_count": 2,
                "countries_distinct_count": 1,
                "identifiers": {"openalex_id": "https://openalex.org/W3033460807"},
                "authors": [
                    {"name": "Ben Garlick", "orcid": "https://orcid.org/0000-0001-7257-0430", "institutions": ["York St John University"]},
                    {"name": "Lorna Collins", "institutions": []},
                ],
                "provenance": [{"source_type": "openalex", "source_url": "https://openalex.org/W3033460807"}],
                "source_metadata": {
                    "venue_id": "https://openalex.org/S2764702281",
                    "author_openalex_ids": ["https://openalex.org/A5009164313", None],
                    "author_s2_ids": ["108574472", "2057633913"],
                    "corresponding_author_indices": [0],
                    "counts_by_year": [
                        {"year": 2025, "cited_by_count": 8},
                        {"year": 2024, "cited_by_count": 6},
                        {"year": 2023, "cited_by_count": 4},
                        {"year": 2022, "cited_by_count": 2},
                        {"year": 2021, "cited_by_count": 1},
                    ],
                },
                "venue_details": {
                    "provider": "openalex",
                    "id": "https://openalex.org/S2764702281",
                    "venue_category": "peer_reviewed_journal",
                    "issn": ["2201-1919"],
                    "issn_l": "2201-1919",
                    "publisher": "Duke University Press",
                    "url": "https://read.dukeupress.edu/environmental-humanities",
                    "is_in_doaj": True,
                    "topics": ["Ecocriticism"],
                    "h_index": 58,
                    "i10_index": 120,
                    "cited_by_count": 5000,
                    "works_count": 400,
                    "openalex_2yr_mean_citedness": 1.75,
                    "openalex_aggregates": {
                        "status": "COMPLETE",
                        "total_works": 400,
                        "cited_works": 320,
                        "uncited_works": 80,
                        "i100_count": 12,
                    },
                },
            },
            {
                "paper_id": "preprint-1",
                "title": "=HYPERLINK(\"http://evil\",\"Preprint Study\")",
                "year": 2024,
                "publication_date": "2024-06-01",
                "doi": "10.48550/arXiv.2406.00001",
                "url": "https://arxiv.org/abs/2406.00001",
                "venue": "arXiv",
                "published_vs_preprint": "preprint",
                "citation_count": 5,
                "authors": [{"name": "Jane Preprint", "institutions": []}],
                "provenance": [{"source_type": "arxiv", "source_url": "https://arxiv.org/abs/2406.00001"}],
                "source_metadata": {"venue_id": "https://openalex.org/S4306400194"},
                "venue_details": {
                    "provider": "openalex",
                    "id": "https://openalex.org/S4306400194",
                    "venue_category": "preprint_repository",
                    "url": "https://arxiv.org",
                    "is_in_doaj": False,
                },
            },
        ],
        "author_observations": [
            {
                "id": "A5009164313",
                "provider": "openalex",
                "enrichment_status": "AVAILABLE",
                "name": "Ben Garlick",
                "orcid": "https://orcid.org/0000-0001-7257-0430",
                "source_url": "https://openalex.org/A5009164313",
                "current_affiliations": [{"institution": "York St John University", "country_code": "GB", "years": [2024]}],
                "affiliations": [
                    {"institution": "York St John University", "country_code": "GB", "years": [2024]},
                    {"institution": "University of York", "country_code": "GB", "years": [2019]},
                ],
                "topics": ["Ecocriticism", "Historical Geography"],
                "metrics": {
                    "h_index": 6,
                    "i10_index": 3,
                    "citation_count": 200,
                    "publication_count": 20,
                    "counts_by_year": [
                        {"year": 2025, "cited_by_count": 30},
                        {"year": 2024, "cited_by_count": 20},
                        {"year": 2023, "cited_by_count": 10},
                        {"year": 2022, "cited_by_count": 5},
                        {"year": 2021, "cited_by_count": 5},
                    ],
                },
            }
        ],
    }


@pytest.mark.unit
def test_gold_workbook_headers_styles_hyperlinks_and_statuses() -> None:
    run = _sample_run()
    buf = build_rankable_workbook(run)
    wb = openpyxl.load_workbook(BytesIO(buf.getvalue()))
    assert wb.sheetnames == ["AUTHORS", "PUBLICATIONS", "PAPERS"]
    expected = {
        "AUTHORS": EXPECTED_AUTHORS_HEADERS,
        "PUBLICATIONS": EXPECTED_PUBLICATIONS_HEADERS,
        "PAPERS": EXPECTED_PAPERS_HEADERS,
    }
    for name, exp_hdr in expected.items():
        ws = wb[name]
        actual_hdr = tuple(ws.cell(1, c).value for c in range(1, ws.max_column + 1))
        assert actual_hdr == exp_hdr
        assert ws.freeze_panes == "C2"
        assert ws.sheet_view.showGridLines is False
        assert ws.auto_filter.ref == f"A1:{openpyxl.utils.get_column_letter(len(exp_hdr))}{ws.max_row}"
        assert ws.row_dimensions[1].height == 42
        assert ws.row_dimensions[2].height == 21
        assert ws.cell(1, 1).fill.start_color.rgb == "00233B50"
        id_len = len(IDENTITY_COLUMNS[name])
        for c in range(id_len + 1, ws.max_column + 1):
            hdr_cell = ws.cell(1, c)
            assert hdr_cell.comment is not None
            assert hdr_cell.comment.author == "Archipelago 83-metric schema"
            assert "Provider:" in hdr_cell.comment.text

    # AUTHORS checks
    aws = wb["AUTHORS"]
    assert aws.cell(1, 15).fill.start_color.rgb == "000E5E5E"  # h-index highlight
    assert aws.cell(2, 3).value == "0000-0001-7257-0430"
    assert aws.cell(2, 5).value == "108574472"
    assert aws.cell(2, 7).value == "GB"
    assert aws.cell(2, 9).hyperlink is not None
    assert aws.cell(2, 9).hyperlink.target == "https://openalex.org/A5009164313"
    assert "(#1, corresponding)" in aws.cell(2, 11).value
    assert aws.cell(2, 12).value == "ORCID-linked (provider)"
    assert aws.cell(2, 15).value == 6
    assert aws.cell(2, 15).number_format == "#,##0"
    assert aws.cell(2, 15).fill.start_color.rgb == "00D9F1EC"
    assert aws.cell(2, 15).font.color.rgb == "000A3D3D"
    # Unresolved author row (row 3)
    assert aws.cell(3, 12).value == "Unresolved"
    assert aws.cell(3, 14).value == "Excluded — identity unresolved"
    assert aws.cell(3, 15).value == "IDENTITY_UNRESOLVED"
    assert aws.cell(3, 15).font.color.rgb == "007A4E1D"
    assert aws.cell(3, 15).comment.author == "Archipelago provenance"

    # PUBLICATIONS checks
    vws = wb["PUBLICATIONS"]
    assert vws.cell(2, 3).value == "Journal"
    assert vws.cell(2, 7).hyperlink.target == "https://read.dukeupress.edu/environmental-humanities"
    assert vws.cell(2, 9).value == "Yes (DOAJ verified — directory listing, not a ranking)"
    assert vws.cell(2, 14).value == "LICENSE_RESTRICTED"
    assert vws.cell(2, 24).value == 58
    assert vws.cell(2, 28).value == 12  # i100-index
    # Preprint venue (row 3)
    assert vws.cell(3, 3).value == "Preprint repository"
    assert vws.cell(3, 4).value == "NOT_APPLICABLE"
    assert vws.cell(3, 14).value == "LICENSE_RESTRICTED"
    assert vws.cell(3, 24).value == "NOT_APPLICABLE"

    # PAPERS checks
    pws = wb["PAPERS"]
    assert pws.cell(2, 8).value == 2020
    assert pws.cell(2, 12).hyperlink.target == "https://doi.org/10.1215/22011919-8142374"
    assert pws.cell(2, 13).hyperlink.target == "https://openalex.org/W3033460807"
    assert pws.cell(2, 14).hyperlink.target.endswith("296.pdf")
    assert pws.cell(2, 15).value == "day"
    assert pws.cell(2, 16).value == 32
    assert pws.cell(2, 16).fill.start_color.rgb == "00D9F1EC"
    assert pws.cell(2, 17).value == 0  # observed zero stays numeric
    assert pws.cell(2, 29).value == "NOT_APPLICABLE"  # RCR no PMID
    assert pws.cell(2, 33).value == "INSUFFICIENT_SOURCE_DATA"  # pub-year pct disabled
    assert "Disabled:" in pws.cell(2, 33).comment.text
    # Row 3 formula-injection protection
    assert str(pws.cell(3, 2).value).startswith("'")


@pytest.mark.unit
def test_exact_date_exposure_citations_per_year() -> None:
    run = {"retrieved_at": "2026-12-03T00:00:00Z"}
    paper = {
        "publication_date": "2020-05-01",
        "retrieved_at": "2026-12-03T00:00:00Z",
        "year": 2020,
        "citation_count": 32,
        "cited_by_percentile_year": {"min": 95, "max": 95},
    }
    res = paper_metrics(paper, run)
    assert math.isclose(res["Citations per year"], 4.855837141670128, rel_tol=1e-9)
    assert res["Publication-year citation percentile"] is None


@pytest.mark.unit
def test_advance_inventory_batch_skips_bulk_and_finishes_small_authors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RESEARCH_BUDGET_LOCAL_ONLY", "1")
    budget_guard.reset_local_budgets()
    monkeypatch.setattr(inventory_enrichment, "_credentials", lambda: ("https://example.supabase.co", "svc-key"))
    monkeypatch.setattr(
        inventory_enrichment,
        "_targets",
        lambda _run: [
            ("author", "A1", 15_000),  # BULK_REQUIRED
            ("author", "A2", 2),
            ("author", "A3", 1),
        ],
    )
    saved_batches: list[list[dict[str, Any]]] = []
    monkeypatch.setattr(
        inventory_enrichment,
        "bulk_upsert_cache",
        lambda _url, _hdrs, _tbl, rows, session=None: saved_batches.append(rows),
    )

    def _fake_fetch(kind: str, eid: str, cursor: str, page: int, session: Any, page_size: int = 100):
        count = 2 if eid == "A2" else 1
        results = [
            {"id": f"W{eid}-{i}", "cited_by_count": i + 1, "publication_year": 2022, "authorships": []}
            for i in range(count)
        ]
        return {"meta": {"count": count}, "results": results}, None

    monkeypatch.setattr(inventory_enrichment, "_fetch_page", _fake_fetch)
    res = inventory_enrichment.advance_inventory_batch({}, max_entities=4, max_pages=1, kinds={"author"}, preloaded_states={})
    assert res["status"] == "complete"
    assert res["completed"] == 2
    assert res["bulk_required"] == 1
    assert res["total"] == 3
    assert len(saved_batches) == 1
    assert len(saved_batches[0]) == 3


@pytest.mark.unit
def test_build_run_dossier_includes_identity_counts() -> None:
    dossier = build_run_dossier(_sample_run())
    assert dossier["identity_counts"] == {"AUTHORS": 14, "PUBLICATIONS": 13, "PAPERS": 15}
    assert len(dossier["author_headers"]) == 42
    assert len(dossier["publication_headers"]) == 43
    assert len(dossier["paper_headers"]) == 40
    assert len(dossier["metric_coverage"]["AUTHORS"]["metrics"]) == 28
    assert len(dossier["metric_coverage"]["PUBLICATIONS"]["metrics"]) == 30
    assert len(dossier["metric_coverage"]["PAPERS"]["metrics"]) == 25


@pytest.mark.unit
def test_semantic_scholar_author_fallback_populates_rankable_workbook() -> None:
    run = _sample_run()
    # Strip OpenAlex author IDs & observations so only S2 author profile is available.
    for p in run["papers"]:
        p.setdefault("source_metadata", {})["author_openalex_ids"] = []
        p["source_metadata"]["author_s2_ids"] = ["987654321", None]
    run["author_observations"] = [
        {
            "id": "987654321",
            "name": "Ben Garlick",
            "provider": "semantic_scholar",
            "identity_status": "provider_linked",
            "identity_confidence": "high_provider_id",
            "enrichment_status": "AVAILABLE",
            "source_url": "https://www.semanticscholar.org/author/987654321",
            "affiliations": [{"institution": "York St John University", "country_code": None, "years": []}],
            "current_affiliations": [{"institution": "York St John University", "country_code": None, "years": []}],
            "metrics": {"h_index": 9, "citation_count": 310, "publication_count": 18},
            "topics": [],
        }
    ]
    buf = build_rankable_workbook(run)
    wb = openpyxl.load_workbook(BytesIO(buf.getvalue()))
    aws = wb["AUTHORS"]
    assert aws.cell(2, 5).value == "987654321"
    assert aws.cell(2, 6).value == "York St John University"
    assert aws.cell(2, 9).hyperlink.target == "https://www.semanticscholar.org/author/987654321"
    assert aws.cell(2, 12).value == "ORCID-linked (provider)"
    assert aws.cell(2, 13).value == "Semantic Scholar profile (global; completeness unverified)"
    assert aws.cell(2, 14).value == "Eligible (global profile only; not auto-qualified for topic ranking)"
    cols = {aws.cell(1, c).value: c for c in range(1, aws.max_column + 1)}
    assert aws.cell(2, cols["h-index"]).value == 9
    assert aws.cell(2, cols["Total citations"]).value == 310
    assert aws.cell(2, cols["Total publications"]).value == 18


@pytest.mark.unit
def test_resilient_http_respects_max_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    from archipelago.scholarly.discovery.resilient_http import ProviderReliabilityClient

    sleeps: list[float] = []
    monkeypatch.setattr("archipelago.scholarly.discovery.resilient_http.time.sleep", sleeps.append)

    class _FakeResp:
        def __init__(self, code: int, headers: dict[str, str] | None = None) -> None:
            self.status_code = code
            self.headers = headers or {}
            self.content = b"{}"
            self.ok = 200 <= code < 300

    class _FakeSess:
        def __init__(self) -> None:
            self.calls = 0

        def get(self, *_args: Any, **_kwargs: Any) -> _FakeResp:
            self.calls += 1
            return _FakeResp(429, {"Retry-After": "11"}) if self.calls == 1 else _FakeResp(200)

    client = ProviderReliabilityClient()
    resp, err = client.get(_FakeSess(), "openalex", "https://api.openalex.org/works", ttl_seconds=0.0, max_retries=1, max_retry_after=1.5)
    assert resp is not None and resp.status_code == 200 and err is None
    assert sleeps and max(sleeps) <= 1.5


@pytest.mark.unit
def test_advance_identity_recovery_calls_bulk_upsert_with_valid_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    from archipelago.scholarly.intelligence import (
        citation_graph_enrichment,
        identity_recovery,
        inventory_enrichment,
    )

    captured: list[tuple[str, dict[str, str], str, list[dict[str, Any]], Any]] = []
    monkeypatch.setattr(inventory_enrichment, "_credentials", lambda: ("https://example.supabase.co", "svc-key"))
    monkeypatch.setattr(citation_graph_enrichment, "load_semantic_scholar_states", lambda _run, _c: {})
    monkeypatch.setattr(identity_recovery, "_read_cached_map", lambda _k, _ids, _c: {})
    monkeypatch.setattr(identity_recovery, "reserve_budget", lambda _p, cost=1, session=None: (True, {}))
    monkeypatch.setattr(
        identity_recovery,
        "_oa_get",
        lambda _s, url, _p: ({"results": []}, None) if "works" in url else (None, "rate_limited"),
    )
    monkeypatch.setattr(
        identity_recovery,
        "bulk_upsert_cache",
        lambda url, headers, table, rows, session=None: captured.append((url, headers, table, rows, session)),
    )

    class _FakeSess:
        def post(self, *_args: Any, **_kwargs: Any) -> Any:
            class _Resp:
                status_code = 200
                ok = True

                def json(self) -> list[dict[str, Any]]:
                    return [{"authorId": "108574472", "name": "B. Garlick", "paperCount": 27, "citationCount": 254, "hIndex": 7, "externalIds": {}, "affiliations": []}]

            return _Resp()

    run = {"papers": [{"doi": "10.1215/22011919-8142374", "source_metadata": {"author_s2_ids": ["108574472"]}}]}
    res = identity_recovery.advance_identity_recovery(run, session=_FakeSess())
    assert res["s2_authors"] == 1
    assert len(captured) == 1
    url, _hdrs, table, rows, _sess = captured[0]
    assert url == "https://example.supabase.co"
    assert table == inventory_enrichment.CACHE_TABLE
    assert len(rows) == 2


@pytest.mark.unit
def test_compact_workbook_matches_bibliometric30_spec_and_route() -> None:
    from archipelago.scholarly.intelligence import workbook

    run = _sample_run()
    buf = workbook.build_workbook(run, mode="compact")
    wb = openpyxl.load_workbook(BytesIO(buf.getvalue()))
    assert wb.sheetnames == ["AUTHORS", "PUBLICATIONS", "PAPERS"]

    expected_headers = {
        "AUTHORS": (
            "Author ID", "Author Name", "ORCID", "Identity Confidence",
            "Profile Completeness", "Ranking Eligibility", "h-index", "i10-index",
            "Total citations", "Total publications", "Citations (1 year)",
            "Citations (3 years)", "Citations (5 years)", "Mean citations",
            "Citation velocity", "Citation acceleration",
        ),
        "PUBLICATIONS": (
            "Venue ID", "Venue Name", "Venue Category", "Metric Scope",
            "h-index", "i10-index", "i100-index", "Total citations",
            "Total publications", "Mean citations per paper",
            "Two-year mean citedness", "Cited publication percentage",
        ),
        "PAPERS": (
            "Paper ID", "Paper Title", "Authors", "Author IDs", "Venue",
            "Venue Category", "Venue ID", "Year", "First Public Date",
            "Citation Snapshot Date", "Affiliation Metadata", "DOI",
            "Provider URL", "Repository / OA URL", "Date Precision",
            "Total citation count", "Influential citation count",
            "Reference count", "Citations (1 year)", "Citations (3 years)",
            "Citations (5 years)", "Citations per year", "Citation velocity",
            "Citation acceleration", "Author count", "Institution count",
            "Collaborating country count",
        ),
    }
    expected_highlights = {
        "AUTHORS": ["G", "H", "I", "O"],
        "PUBLICATIONS": ["E", "F", "G", "H", "K", "L"],
        "PAPERS": ["P", "V", "W"],
    }
    for name, exp_hdr in expected_headers.items():
        ws = wb[name]
        assert tuple(c.value for c in ws[1]) == exp_hdr
        assert ws.freeze_panes == "C2"
        assert ws.views.sheetView[0].showGridLines is False
        hl = [c.column_letter for c in ws[1] if c.fill and str(c.fill.fgColor.rgb).endswith("0E5E5E")]
        assert hl == expected_highlights[name]
        metric_hdr_comments = [c for c in ws[1] if c.comment and c.comment.author == "Archipelago schema"]
        assert len(metric_hdr_comments) > 0

    # Unresolved author row leaves missing metric cells blank (None) with ranking gate comment.
    ws_a = wb["AUTHORS"]
    assert ws_a.cell(2, 7).value == 6  # Resolved Ben Garlick h-index
    unresolved_row = next(r for r in range(2, ws_a.max_row + 1) if ws_a.cell(r, 2).value == "Lorna Collins")
    assert ws_a.cell(unresolved_row, 3).value is None
    assert ws_a.cell(unresolved_row, 6).comment is not None
    assert ws_a.cell(unresolved_row, 6).comment.author == "Archipelago ranking gate"
    assert ws_a.cell(unresolved_row, 7).value is None
    assert ws_a.cell(unresolved_row, 7).comment is not None
    assert ws_a.cell(unresolved_row, 7).comment.author == "Archipelago availability"

    # Preprint venue row leaves metric cells blank (None).
    ws_v = wb["PUBLICATIONS"]
    preprint_row = next(r for r in range(2, ws_v.max_row + 1) if ws_v.cell(r, 3).value == "Preprint repository")
    assert all(ws_v.cell(preprint_row, c).value is None for c in range(5, 13))

    # PAPERS links on L, M, N and formula neutralization on preprint title.
    ws_p = wb["PAPERS"]
    assert ws_p.cell(2, 12).hyperlink is not None
    assert ws_p.cell(2, 13).hyperlink is not None
    assert ws_p.cell(2, 14).hyperlink is not None
    assert str(ws_p.cell(3, 2).value).startswith("'=")


@pytest.mark.unit
def test_compact_xlsx_route_sets_bibliometric30_header(monkeypatch: pytest.MonkeyPatch) -> None:
    from flask import Flask
    from hostapp.routes import research_intelligence as ri

    class _FakeAuth:
        def required(self) -> bool:
            return False

        def principal(self) -> tuple[dict[str, str], None]:
            return ({"id": "00000000-0000-0000-0000-000000000000", "role": "student", "username": "u", "token": ""}, None)

    class _FakeCtx:
        auth = _FakeAuth()

    app = Flask(__name__)
    ri.register(app, _FakeCtx())  # type: ignore[arg-type]
    monkeypatch.setattr(ri, "_run", lambda _run_id: _sample_run())
    monkeypatch.setattr(
        "archipelago.scholarly.intelligence.inventory_enrichment.hydrate_run",
        lambda run: run,
    )
    client = app.test_client()
    run_id = "11111111-1111-1111-1111-111111111111"
    r_std = client.get(f"/api/research/intelligence/runs/{run_id}/xlsx?mode=standard")
    assert r_std.status_code == 200
    assert r_std.headers.get("X-Archipelago-Export-Schema") == "bibliometric83.v2"
    r_cmp = client.get(f"/api/research/intelligence/runs/{run_id}/xlsx?mode=compact")
    assert r_cmp.status_code == 200
    assert r_cmp.headers.get("X-Archipelago-Export-Schema") == "bibliometric30.v1"
    assert openpyxl.load_workbook(BytesIO(r_cmp.data))["AUTHORS"].max_column == 16
    r_bad = client.get(f"/api/research/intelligence/runs/{run_id}/xlsx?mode=bogus")
    assert r_bad.status_code == 400


@pytest.mark.unit
def test_s2_author_inventory_normalization_completeness_gate() -> None:
    from archipelago.scholarly.intelligence.bibliometric_values import author_metrics
    from archipelago.scholarly.intelligence.identity_recovery import _normalize_s2_author

    complete_item = {
        "authorId": "108574472",
        "name": "B. Garlick",
        "paperCount": 4,
        "citationCount": 45,
        "hIndex": 3,
        "externalIds": {},
        "affiliations": ["York St John University"],
        "papers": [
            {"paperId": "p1", "citationCount": 20, "year": 2020},
            {"paperId": "p2", "citationCount": 15, "year": 2022},
            {"paperId": "p3", "citationCount": 10, "year": 2024},
            {"paperId": "p4", "citationCount": 0, "year": 2025},
        ],
    }
    obs_complete = _normalize_s2_author(complete_item, "2026-12-25T00:00:00Z")
    assert obs_complete["papers_checked"] is True
    assert obs_complete["metrics"]["inventory_status"] == "COMPLETE"
    m_complete = author_metrics(obs_complete, {"retrieved_at": "2026-12-25T00:00:00Z"})
    assert m_complete["h-index"] == 3
    assert m_complete["i10-index"] == 3
    assert m_complete["g-index"] == 4
    assert m_complete["e-index"] == pytest.approx(math.sqrt(36))
    assert m_complete["Median citations"] == 12.5
    assert m_complete["Career duration"] == 7
    assert m_complete["Uncited paper percentage"] == pytest.approx(25.0)
    assert m_complete["m-quotient"] == pytest.approx(3 / 7)
    assert m_complete["h5-index"] == 2

    truncated_item = {**complete_item, "paperCount": 20}
    obs_trunc = _normalize_s2_author(truncated_item, "2026-12-25T00:00:00Z")
    assert obs_trunc["papers_checked"] is True
    assert "inventory_status" not in obs_trunc["metrics"]
    m_trunc = author_metrics(obs_trunc, {"retrieved_at": "2026-12-25T00:00:00Z"})
    assert m_trunc["h-index"] == 3
    assert m_trunc["g-index"] is None


@pytest.mark.unit
def test_recovered_oa_venue_schema_no_pmid_and_s2_double_prefix_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    from archipelago.scholarly.intelligence import (
        bibliometric_values,
        identity_recovery,
        supplementary_enrichment,
        workbook_compact,
    )

    venue = identity_recovery._normalize_oa_venue(
        {
            "id": "https://openalex.org/S2764702281",
            "display_name": "Environmental Humanities",
            "type": "journal",
            "host_organization_name": "Duke University Press",
            "homepage_url": "https://read.dukeupress.edu/environmental-humanities",
            "is_oa": True,
            "works_count": 500,
            "cited_by_count": 19500,
            "summary_stats": {"h_index": 58, "i10_index": 226, "2yr_mean_citedness": 1.8},
        },
        "2026-12-25T00:00:00Z",
    )
    assert venue["venue_category"] == "peer_reviewed_journal"
    assert venue["name"] == "Environmental Humanities"
    assert venue["publisher"] == "Duke University Press"
    v_metrics = bibliometric_values.publication_metrics(venue)
    assert v_metrics["h-index"] == 58
    assert v_metrics["i10-index"] == 226
    assert v_metrics["Total citations"] == 19500
    assert v_metrics["Two-year mean citedness"] == 1.8

    # Formula injection guard neutralizes leading tab/CR/space before '='.
    assert workbook_compact._safe_text("\t=SUM(A1)") == "'\t=SUM(A1)"
    assert workbook_compact._safe_text("  =CMD|evil") == "'  =CMD|evil"

    # advance_paper_extras succeeds on non-biomedical runs returning icite status="no_pmid".
    monkeypatch.setattr(supplementary_enrichment, "_read_cached_kind", lambda _k, _d, _s=None: {})
    monkeypatch.setattr(supplementary_enrichment, "resolve_pmids_for_dois", lambda _p, session=None: {"status": "complete"})
    monkeypatch.setattr(supplementary_enrichment, "enrich_icite_papers", lambda _p, session=None: {"status": "no_pmid", "requested": 0, "matched": 0})
    monkeypatch.setattr(supplementary_enrichment, "fetch_mendeley_reader_counts", lambda _d, session=None: {"status": "credentials_required"})
    monkeypatch.setattr(supplementary_enrichment, "fetch_altmetric_scores", lambda _d, session=None: {"status": "license_required"})
    monkeypatch.setattr(supplementary_enrichment, "_flush_cache_rows", lambda _rows, _c=None: None)
    run = {"papers": [{"doi": "10.1215/22011919-8142374", "identifiers": {}}]}
    res = supplementary_enrichment.advance_paper_extras(run)
    assert res["status"] == "complete"
