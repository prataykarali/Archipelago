"""Comprehensive unit tests for Archipelago Blue Research Pipeline V2."""

from __future__ import annotations

from io import BytesIO
import math
from pathlib import Path
import sys
from typing import Any
from unittest.mock import MagicMock

import openpyxl
import pytest

HOST_INFERENCE_ROOT = str(Path(__file__).resolve().parents[2] / "host_inference")
if HOST_INFERENCE_ROOT not in sys.path:
    sys.path.insert(0, HOST_INFERENCE_ROOT)

from archipelago.scholarly.intelligence import budget_guard, inventory_enrichment  # noqa: E402
from archipelago.scholarly.intelligence.bibliometric_schema import (  # noqa: E402
    AUTHOR_METRICS,
    PAPER_METRICS,
    PUBLICATION_METRICS,
    SHEET_METRICS,
)
from archipelago.scholarly.intelligence.bibliometric_values import (  # noqa: E402
    author_metrics,
    paper_metrics,
    publication_metrics,
)
from archipelago.scholarly.intelligence.metric_registry import (  # noqa: E402
    METRIC_SPECS,
    export_registry_payload,
)
from archipelago.scholarly.intelligence.provider_connectors import (  # noqa: E402
    fetch_altmetric_scores,
    fetch_mendeley_reader_counts,
    fetch_openalex_venue_aggregates,
    resolve_pmids_for_dois,
)
from archipelago.scholarly.intelligence.workbook_rankable import (  # noqa: E402
    IDENTITY_COLUMNS,
    build_rankable_workbook,
)


@pytest.fixture(autouse=True)
def _local_budgets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESEARCH_BUDGET_LOCAL_ONLY", "1")
    budget_guard.reset_local_budgets()


@pytest.mark.unit
def test_metric_registry_exact_83_headers_and_machine_readable() -> None:
    assert len(AUTHOR_METRICS) == 28
    assert len(PUBLICATION_METRICS) == 30
    assert len(PAPER_METRICS) == 25
    payload = export_registry_payload()
    assert payload["total_metrics"] == 83
    assert set(payload["sheets"]) == {"AUTHORS", "PUBLICATIONS", "PAPERS"}


@pytest.mark.unit
def test_new_inventory_targets_do_not_break_export_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    """A new run has no checkpoints for most authors, so their states are None."""
    monkeypatch.setattr(inventory_enrichment, "load_states", lambda run, session: {})
    monkeypatch.setattr(
        inventory_enrichment,
        "_targets",
        lambda run: [("author", "A1", 10_001), ("author", "A2", 10_002)],
    )
    monkeypatch.setattr(inventory_enrichment, "_save_state", lambda *args: None)
    progress = inventory_enrichment.advance_inventory({})
    assert progress["status"] == "BULK_REQUIRED"
    assert progress["completed"] == 0
    assert progress["total"] == 2
    for sheet, names in SHEET_METRICS.items():
        specs = METRIC_SPECS[sheet]
        assert tuple(specs.keys()) == names
        for name, spec in specs.items():
            assert spec.name == name
            assert spec.definition
            assert spec.unit
            assert spec.formula
            assert spec.primary_source
            assert spec.applicability
            assert spec.required_inventory_completeness
            assert spec.licensing_restrictions
            assert spec.cache_ttl_seconds > 0
            assert spec.validation_tests
            assert spec.missing_status
            assert spec.acquisition_status in {"implemented", "external_blocker"}


@pytest.mark.unit
def test_author_indices_complete_vs_incomplete_inventory() -> None:
    works = [
        {"id": "W1", "cited_by_count": 120, "publication_year": 2020, "fwci": 3.0, "is_first": True, "is_corresponding": True, "coauthors": ["A2", "A3"]},
        {"id": "W2", "cited_by_count": 55, "publication_year": 2021, "fwci": 2.0, "is_first": False, "is_corresponding": False, "coauthors": ["A2", "A4"]},
        {"id": "W3", "cited_by_count": 25, "publication_year": 2022, "fwci": 1.0, "is_first": True, "is_corresponding": False, "coauthors": ["A5"]},
        {"id": "W4", "cited_by_count": 10, "publication_year": 2023, "fwci": 0.5, "is_first": False, "is_corresponding": True, "coauthors": ["A2"]},
        {"id": "W5", "cited_by_count": 0, "publication_year": 2024, "fwci": 0.0, "is_first": False, "is_corresponding": False, "coauthors": []},
    ]
    run = {"retrieved_at": "2026-12-06T00:00:00Z"}
    obs = {
        "id": "A1",
        "provider": "openalex",
        "enrichment_status": "AVAILABLE",
        "metrics": {
            "h_index": 4,
            "i10_index": 4,
            "citation_count": 210,
            "publication_count": 5,
            "counts_by_year": [
                {"year": 2025, "cited_by_count": 40},
                {"year": 2024, "cited_by_count": 30},
                {"year": 2023, "cited_by_count": 20},
                {"year": 2022, "cited_by_count": 10},
                {"year": 2021, "cited_by_count": 5},
            ],
            "inventory_status": "COMPLETE",
            "works_inventory": works,
        },
    }
    res = author_metrics(obs, run)
    assert res["h-index"] == 4
    assert res["i10-index"] == 4
    assert res["i20-index"] == 3
    assert res["i50-index"] == 2
    assert res["i100-index"] == 1
    assert res["g-index"] == 5
    assert math.isclose(res["e-index"], math.sqrt(210 - 16), rel_tol=1e-6)
    assert res["Career duration"] == 7  # 2026 - 2020 + 1
    assert math.isclose(res["m-quotient"], 4 / 7, rel_tol=1e-6)
    assert math.isclose(res["Publications per year"], 5 / 7, rel_tol=1e-6)
    assert res["h5-index"] == 3  # 2021..2025 works: 55, 25, 10, 0 -> h5 = 3
    assert res["Total citations"] == 210
    assert res["Total publications"] == 5
    assert res["Mean citations"] == 42.0
    assert res["Median citations"] == 25
    assert res["Maximum citations"] == 120
    assert res["Uncited paper percentage"] == 20.0
    assert math.isclose(res["FWCI"], 1.3, rel_tol=1e-6)
    assert res["Co-author count"] == 4  # A2, A3, A4, A5
    assert res["First-author paper count"] == 2
    assert res["Corresponding-author paper count"] == 2
    assert res["Citations (1 year)"] == 40
    assert res["Citations (3 years)"] == 90
    assert res["Citations (5 years)"] == 105
    assert res["Citation velocity"] == 30.0
    assert res["Citation acceleration"] == 10

    # Incomplete inventory must NEVER fabricate distribution indices
    obs_partial = {
        **obs,
        "metrics": {**obs["metrics"], "inventory_status": "PARTIAL"},
    }
    partial_res = author_metrics(obs_partial, run)
    assert partial_res["h-index"] == 4
    for col in ("i20-index", "i50-index", "i100-index", "g-index", "e-index", "Median citations", "Co-author count"):
        assert partial_res[col] is None


@pytest.mark.unit
def test_venue_aggregates_and_registry_without_jif_substitution() -> None:
    details = {
        "provider": "openalex",
        "id": "https://openalex.org/S123",
        "venue_category": "peer_reviewed_journal",
        "h_index": 80,
        "i10_index": 300,
        "cited_by_count": 20_000,
        "works_count": 1000,
        "openalex_2yr_mean_citedness": 4.25,
        "openalex_aggregates": {
            "status": "COMPLETE",
            "total_works": 1000,
            "cited_works": 850,
            "uncited_works": 150,
            "i100_count": 42,
        },
        "registry_metrics": {
            "SJR": {"metric_value": 1.85},
            "SNIP": {"metric_value": 2.1},
            "Journal Quartile (1–4)": {"metric_value": 1},  # noqa: RUF001
        },
    }
    res = publication_metrics(details)
    assert res["Two-year mean citedness"] == 4.25
    assert res["Journal Impact Factor (JIF)"] is None  # Never substituted!
    assert res["i100-index"] == 42
    assert res["Cited publication percentage"] == 85.0
    assert res["Uncited publication percentage"] == 15.0
    assert res["SJR"] == 1.85
    assert res["SNIP"] == 2.1
    assert res["Journal Quartile (1–4)"] == 1  # noqa: RUF001
    assert res["CiteScore"] is None


@pytest.mark.unit
def test_paper_percentiles_self_citations_fcr_and_usage() -> None:
    run = {"retrieved_at": "2026-12-06T00:00:00Z"}
    paper = {
        "paper_id": "p1",
        "title": "Test Paper",
        "year": 2024,
        "citation_count": 20,
        "influential_citations": 5,
        "reference_count": 40,
        "fwci": 2.4,
        "institutions_distinct_count": 3,
        "countries_distinct_count": 2,
        "authors": [{"name": "Alice"}, {"name": "Bob"}],
        "citation_normalized_percentile": {"value": 0.92},
        "cited_by_percentile_year": {"min": 95, "max": 96},
        "icite_metrics": {"rcr": 1.9, "icite_field_citation_rate": 4.5, "provider": "nih_icite"},
        "mendeley_metrics": {"provider": "mendeley", "reader_count": 77},
        "altmetric_metrics": {"provider": "altmetric", "score": 14.5},
        "usage_metrics": {"provider": "datacite", "downloads": 120, "views": 450},
        "opencitations_metrics": {
            "provider": "opencitations",
            "status": "COMPLETE",
            "classification_complete": True,
            "incoming_citation_count": 20,
            "author_self_count": 4,
            "author_nonself_count": 16,
        },
    }
    res = paper_metrics(paper, run)
    assert res["Field-normalized citation percentile"] == 92.0
    assert res["Publication-year citation percentile"] is None  # Disabled coarse band
    assert res["RCR"] == 1.9
    assert res["FCR"] is None  # NIH Field Citation Rate must NEVER populate FCR
    assert res["Reader count"] == 77
    assert res["Altmetric Attention Score"] == 14.5
    assert res["Download count"] == 120
    assert res["View count"] == 450
    assert res["Self-citation count"] == 4
    assert res["Non-self citation count"] == 16
    assert res["Self-citation rate (%)"] == 20.0
    assert res["Institution count"] == 3
    assert res["Collaborating country count"] == 2

    # Wide percentile band (>1) stays disabled
    paper_wide = {**paper, "cited_by_percentile_year": {"min": 80, "max": 90}}
    assert paper_metrics(paper_wide, run)["Publication-year citation percentile"] is None

    # Zero incoming citations -> Self-citation rate is NOT_APPLICABLE (not 0 or ZeroDivisionError)
    paper_zero_in = {
        **paper,
        "citation_count": 0,
        "opencitations_metrics": {
            "provider": "opencitations",
            "status": "COMPLETE",
            "classification_complete": True,
            "incoming_citation_count": 0,
            "author_self_count": 0,
            "author_nonself_count": 0,
        },
    }
    zero_res = paper_metrics(paper_zero_in, run)
    assert zero_res["Self-citation count"] == 0
    assert zero_res["Non-self citation count"] == 0
    assert zero_res["Self-citation rate (%)"] == "NOT_APPLICABLE"


@pytest.mark.unit
def test_budget_guard_pauses_when_exhausted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESEARCH_DAILY_BUDGET_OPENALEX", "2")
    ok1, b1 = budget_guard.reserve_budget("openalex", cost=1)
    ok2, b2 = budget_guard.reserve_budget("openalex", cost=1)
    ok3, b3 = budget_guard.reserve_budget("openalex", cost=1)
    assert ok1 is True and b1["remaining"] == 1
    assert ok2 is True and b2["remaining"] == 0
    assert ok3 is False and b3["remaining"] == 0

    agg = fetch_openalex_venue_aggregates("S123")
    assert agg["status"] == "BUDGET_EXHAUSTED"


@pytest.mark.unit
def test_connectors_credential_gates_and_pmid_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MENDELEY_CLIENT_ID", raising=False)
    monkeypatch.delenv("MENDELEY_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("ALTMETRIC_API_KEY", raising=False)
    assert fetch_mendeley_reader_counts(["10.1038/nature14539"])["status"] == "CREDENTIALS_REQUIRED"
    assert fetch_altmetric_scores(["10.1038/nature14539"])["status"] == "LICENSE_REQUIRED"

    fake_session = MagicMock()
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"resultList": {"result": [{"doi": "10.1038/nature14539", "pmid": "26017442"}]}}
    fake_session.get.return_value = resp
    papers: list[dict[str, Any]] = [{"doi": "10.1038/nature14539", "identifiers": {}}]
    out = resolve_pmids_for_dois(papers, session=fake_session)
    assert out["resolved"] == 1
    assert papers[0]["identifiers"]["pubmed_id"] == "26017442"


@pytest.mark.unit
def test_workbook_exactly_three_sheets_no_blank_metric_cells_and_formula_safe() -> None:
    run = {
        "retrieved_at": "2026-12-06T00:00:00Z",
        "options": {"topic": "graph neural networks"},
        "papers": [
            {
                "paper_id": "p1",
                "title": "=HYPERLINK(\"http://evil\",\"Paper 1\")",
                "year": 2024,
                "doi": "10.1234/gnn.1",
                "url": "https://doi.org/10.1234/gnn.1",
                "venue": "Journal of AI",
                "authors": [{"name": "Alice Smith"}],
                "provenance": [{"source_type": "openalex", "url": "https://openalex.org/W1"}],
                "citation_count": 0,
                "reference_count": 15,
                "source_metadata": {"author_openalex_ids": ["A1"]},
                "venue_details": {
                    "provider": "openalex",
                    "id": "https://openalex.org/S1",
                    "venue_category": "peer_reviewed_journal",
                    "h_index": 50,
                    "i10_index": 200,
                    "works_count": 500,
                    "cited_by_count": 5000,
                    "openalex_2yr_mean_citedness": 3.5,
                },
            }
        ],
        "author_observations": [],
    }
    buf = build_rankable_workbook(run)
    wb = openpyxl.load_workbook(BytesIO(buf.getvalue()))
    assert wb.sheetnames == ["AUTHORS", "PUBLICATIONS", "PAPERS"]
    for sname in ("AUTHORS", "PUBLICATIONS", "PAPERS"):
        ws = wb[sname]
        expected_headers = (*IDENTITY_COLUMNS[sname], *SHEET_METRICS[sname])
        actual_headers = tuple(ws.cell(1, c).value for c in range(1, ws.max_column + 1))
        assert actual_headers == expected_headers
        id_len = len(IDENTITY_COLUMNS[sname])
        for col in range(id_len + 1, ws.max_column + 1):
            hdr_cell = ws.cell(1, col)
            assert hdr_cell.comment is not None and "Provider:" in hdr_cell.comment.text
        for row in range(2, ws.max_row + 1):
            for col in range(id_len + 1, ws.max_column + 1):
                cell = ws.cell(row, col)
                assert cell.value is not None and str(cell.value).strip() != ""
                if isinstance(cell.value, str):
                    assert cell.comment is not None and cell.comment.author == "Archipelago provenance"
    # Observed zero citation stays numeric 0; formula-leading title is neutralized
    papers_ws = wb["PAPERS"]
    assert str(papers_ws.cell(2, 2).value).startswith("'")
    cites_col = len(IDENTITY_COLUMNS["PAPERS"]) + 1
    assert papers_ws.cell(2, cites_col).value == 0


@pytest.mark.unit
def test_interdisciplinary_stemming_openaire_v2_arxiv_and_provider_selection() -> None:
    from archipelago.scholarly.discovery import extended_sources
    from archipelago.scholarly.discovery.live_sources import LiveResearchSources
    from archipelago.scholarly.discovery.provider_selector import select_providers
    from archipelago.scholarly.intelligence.relevance_engine import (
        _concept_root,
        evaluate_relevance,
        expanded_discovery_query,
    )

    # 1. OpenAIRE v2 endpoint (v1 returns HTTP 405).
    assert extended_sources.OPENAIRE_URL == "https://api.openaire.eu/graph/v2/researchProducts"

    # 2. Derivational stemming folds practitioner nouns and disciplines.
    assert _concept_root("botanist") == _concept_root("botany") == _concept_root("botanical")
    assert _concept_root("biologist") == _concept_root("biology") == _concept_root("biological")
    assert expanded_discovery_query("ai for botanist") == "artificial intelligence botany"

    # 3. Interdisciplinary AI + life-science relevance accepts "Artificial Intelligence for Botanical..."
    ev = evaluate_relevance(
        "ai for botanist",
        "Artificial Intelligence for Botanical Plant Identification",
        "Deep learning and computer vision methods assist botany researchers in herbarium taxonomy.",
    )
    assert ev["eligible"] is True

    # 4. arXiv boolean AND query expands short acronyms without leaking OR'd terms.
    srcs = LiveResearchSources()
    params = srcs._build_page_params("arxiv", "ai for botanist", 30, 0)
    assert "AND" in params["search_query"]
    assert "all:botanist" in params["search_query"]
    assert "artificial intelligence" in params["search_query"]

    # 5. Provider selection includes Europe PMC + OpenAIRE + arXiv for botany/life sciences.
    sel = select_providers("ai for botanist")
    assert "europe_pmc" in sel["selected"]
    assert "openaire" in sel["selected"]
    assert "arxiv" in sel["selected"]


@pytest.mark.unit
def test_zero_result_broad_match_fallback_for_niche_topic() -> None:
    from archipelago.scholarly.contracts.okf_models import (
        PaperAuthor,
        PaperIdentifiers,
        PaperRecord,
        ProvenancePointer,
    )
    from archipelago.scholarly.intelligence.search import discover

    class _FakeOrch:
        last_selection: dict[str, Any] = {}  # noqa: RUF012

        def discover_with_status(self, _q: str, _lim: int, **_kw: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            return (
                [
                    {
                        "source": "crossref",
                        "paper": PaperRecord(
                            title="Ancient Roman Pozzolana Mortar Durability",
                            abstract=None,
                            authors=[PaperAuthor(name="Marcus Vitruvius")],
                            publication_date="2023-01-01",
                            identifiers=PaperIdentifiers(doi="10.1000/roman-mortar"),
                        ),
                        "provenance": ProvenancePointer(
                            source_type="crossref",
                            artifact_sha256="a" * 64,
                            source_record_id="r1",
                            source_url="https://doi.org/10.1000/roman-mortar",
                        ),
                        "source_metadata": {},
                    }
                ],
                [{"source": "crossref", "status": "live", "record_count": 1}],
            )

    res = discover({"topic": "ancient roman concrete underwater durability", "top_k": 10}, orchestrator=_FakeOrch())  # type: ignore[arg-type]
    assert len(res["papers"]) == 1
    assert res["papers"][0]["relevance_classification"]["label"] == "BROAD_MATCH"
