"""Unit tests for deterministic bibliometrics, institution enrichment, dossier, and retry route."""

from __future__ import annotations

import math
from typing import Any

import pytest

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.intelligence.bibliometrics import (
    FORMULA_VERSION,
    compute_author_bibliometrics,
    compute_citation_distribution,
    compute_e_index,
    compute_g_index,
    compute_h_index,
    compute_i_index,
    compute_m_quotient,
    compute_temporal_citations,
)
from archipelago.scholarly.intelligence.enrichment_metrics import (
    enrich_author_observations_with_bibliometrics,
    enrich_papers_with_citation_metrics,
)
from archipelago.scholarly.intelligence.institution_enrichment import enrich_institutions
from archipelago.scholarly.intelligence.run_dossier import build_run_dossier

pytestmark = pytest.mark.unit


def test_hand_calculated_citation_distribution_metrics() -> None:
    counts = [200, 110, 45, 22, 19, 12, 5, 1, 0]
    assert compute_h_index(counts) == 6
    assert compute_i_index(counts, 10) == 6
    assert compute_i_index(counts, 20) == 4
    assert compute_i_index(counts, 100) == 2
    assert compute_g_index(counts) == 9
    assert compute_g_index([20, 4, 2, 1, 1, 0, 0, 0]) == 5
    assert compute_m_quotient(6, 2017, 2026) == pytest.approx(0.6)
    expected_e = round(math.sqrt((200 + 110 + 45 + 22 + 19 + 12) - 36), 3)
    assert compute_e_index(counts, 6) == pytest.approx(expected_e)

    dist = compute_citation_distribution(counts)
    assert dist == {
        "total_citations": 414,
        "mean_citations": 46.0,
        "median_citations": 19.0,
        "max_citations": 200,
    }


def test_partial_coverage_summary_only_and_zero_distinction() -> None:
    counts = [200, 110, 45, 22, 19, 12, 5, 1, 0]
    partial = compute_author_bibliometrics(
        counts,
        provider="openalex",
        reporting_year=2026,
        expected_works_count=20,
        first_publication_year=2017,
        computed_at="2026-12-05T00:00:00Z",
    )
    assert partial["formula_version"] == FORMULA_VERSION
    assert partial["inventory_size"] == 9
    assert partial["expected_size"] == 20
    assert partial["coverage"] == pytest.approx(0.45)
    assert partial["coverage_pct"] == pytest.approx(45.0)
    assert partial["completeness_status"] == "incomplete_lower_bound"
    assert partial["field_status"] == FieldStatus.PARTIAL_COVERAGE.value

    summary_only = compute_author_bibliometrics(
        None,
        provider="openalex",
        reporting_year=2026,
        expected_works_count=10,
        summary_metrics={"h_index": 5, "i10_index": 2, "publication_count": 10, "citation_count": 50},
        first_publication_year=2022,
    )
    assert summary_only["h_index"] == 5
    assert summary_only["mean_citations"] == pytest.approx(5.0)
    assert summary_only["m_quotient"] == pytest.approx(1.0)
    assert summary_only["i20_index"] is None
    assert summary_only["g_index"] is None
    assert summary_only["e_index"] is None
    assert summary_only["median_citations"] is None
    assert summary_only["completeness_status"] == "provider_summary_only"

    zeros = compute_author_bibliometrics([0, 0], provider="openalex", reporting_year=2026)
    assert zeros["h_index"] == 0
    assert zeros["total_citations"] == 0
    assert zeros["completeness_status"] == "complete"
    assert zeros["field_status"] == FieldStatus.DERIVED.value


def test_temporal_citations_and_missing_statuses() -> None:
    cby = [
        {"year": 2026, "cited_by_count": 12},
        {"year": 2025, "cited_by_count": 9},
        {"year": 2024, "cited_by_count": 6},
        {"year": 2023, "cited_by_count": 3},
        {"year": 2022, "cited_by_count": 1},
    ]
    temporal = compute_temporal_citations(
        cby, reporting_year=2026, publication_year=2022, total_citations=31
    )
    assert temporal["last_1y"] == 12
    assert temporal["last_3y"] == 27
    assert temporal["last_5y"] == 31
    assert temporal["citations_per_year"] == pytest.approx(6.2)
    assert temporal["citation_velocity"] == pytest.approx(9.0)
    # recent 2y (2025-2026) = 21 => 10.5/yr; prior 2y (2023-2024) = 9 => 4.5/yr; accel = 6.0
    assert temporal["citation_acceleration"] == pytest.approx(6.0)

    paper: dict[str, Any] = {
        "paper_id": "p1",
        "title": "Deterministic Evaluation",
        "year": 2022,
        "source": "openalex",
        "citation_count": 31,
        "citation_observations": [{"provider": "openalex", "count": 31}],
        "authors": [{"name": "Alice"}],
    }
    enrich_papers_with_citation_metrics([paper], reporting_year=2026, retrieved_at="2026-12-05T00:00:00Z")
    assert paper["field_statuses"]["citation_velocity"]["status"] == FieldStatus.NOT_REPORTED.value
    assert paper["field_statuses"]["self_citations"]["status"] == FieldStatus.PROVIDER_UNSUPPORTED.value


def test_institution_enrichment_and_dossier_non_ranked_output() -> None:
    class FakeResp:
        status_code = 200
        ok = True

        def __init__(self, data: dict[str, Any]) -> None:
            self._data = data

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._data

    class FakeSession:
        def get(self, url: str, params: Any = None, timeout: int = 8) -> FakeResp:
            del params, timeout
            if "/institutions" in url:
                return FakeResp(
                    {
                        "results": [
                            {
                                "id": "https://openalex.org/I12345",
                                "display_name": "UEM Research Lab",
                                "ror": "https://ror.org/00001",
                                "homepage_url": "https://uem.example.edu",
                                "type": "education",
                                "country_code": "IN",
                                "works_count": 400,
                                "cited_by_count": 3200,
                                "summary_stats": {"h_index": 24},
                                "counts_by_year": [{"year": 2025, "works_count": 40, "cited_by_count": 400}],
                                "topics": [{"display_name": "Machine Learning"}],
                                "associated_institutions": [{"id": "https://openalex.org/I99", "display_name": "Partner Inst", "relationship": "related", "country_code": "IN"}],
                            }
                        ]
                    }
                )
            return FakeResp({"results": []})

    papers = [
        {
            "paper_id": "p1",
            "title": "Graph Enrichment Study",
            "abstract": "We propose GraphSAGE on Cora.",
            "year": 2024,
            "venue": "Journal of Graphs",
            "doi": "10.1000/test-inst",
            "url": "https://example.org/p1",
            "citation_count": 10,
            "citation_observations": [{"provider": "openalex", "count": 10}],
            "authors": [{"name": "Alice Researcher", "institutions": ["UEM Research Lab"]}],
            "author_institutions": [[{"id": "https://openalex.org/I12345", "name": "UEM Research Lab"}]],
            "source_metadata": {"author_openalex_ids": ["https://openalex.org/A100"]},
            "provenance": [{"source_type": "openalex", "source_url": "https://openalex.org/W1"}],
        }
    ]
    author_obs = [
        {
            "id": "A100",
            "name": "Alice Researcher",
            "provider": "openalex",
            "enrichment_status": "AVAILABLE",
            "retrieved_at": "2026-12-05T00:00:00Z",
            "metrics": {"h_index": 8, "i10_index": 7, "publication_count": 12, "citation_count": 240},
            "affiliations": [{"institution": "UEM Research Lab", "institution_id": "https://openalex.org/I12345"}],
        }
    ]
    enrich_author_observations_with_bibliometrics(papers, author_obs, reporting_year=2026)
    insts = enrich_institutions(papers, author_obs=author_obs, session=FakeSession())
    assert len(insts) == 1
    assert insts[0]["ror_id"] == "https://ror.org/00001"
    assert insts[0]["institution_h_index"] == 24
    assert insts[0]["country_code"] == "IN"

    dossier = build_run_dossier(
        {
            "options": {"topic": "graph enrichment"},
            "retrieved_at": "2026-12-05T00:00:00Z",
            "papers": papers,
            "author_observations": author_obs,
            "institutions": insts,
        }
    )
    assert dossier["institution_count"] == 1
    assert "h_index" in dossier["metric_definitions"]
    assert dossier["authors"][0]["metrics"]["h_index"] == 8
    assert dossier["authors"][0]["metrics"]["mean_citations"] == pytest.approx(20.0)
    assert "Discovery Fit Score (%)" not in dossier["paper_headers"]
    assert "Discovery Rank" not in dossier["paper_headers"]
