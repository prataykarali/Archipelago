"""Unit tests for no-ranking policy enforcement and semantic guard single-word fix."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import sys
from typing import Any

from openpyxl import Workbook  # type: ignore[import-untyped]
import pytest

_HOST_DIR = Path(__file__).resolve().parents[2] / "host_inference"
if str(_HOST_DIR) not in sys.path:
    sys.path.append(str(_HOST_DIR))

from hostapp.research_evidence_guard import (  # type: ignore[import-not-found]  # noqa: E402
    field_role_supported as host_field_role_supported,
)

from archipelago.scholarly.extraction.semantic_guard import (  # noqa: E402
    field_role_supported,
    valid_evidence_item,
)
from archipelago.scholarly.intelligence.comparable_rank import (  # noqa: E402
    FIELDS,
    comparable_papers,
)
from archipelago.scholarly.intelligence.ranking_preview import (  # noqa: E402
    BANNED_RANKING_HEADERS,
    preview_run,
    preview_workbook,
)
from archipelago.scholarly.intelligence.run_dossier import build_run_dossier  # noqa: E402
from archipelago.scholarly.intelligence.search_rankings import (  # noqa: E402
    ranking_year,
    retrieval_year,
)

pytestmark = pytest.mark.unit

BANNED_FIELDS = frozenset(
    {
        "Discovery Fit Score (%)",
        "Discovery Rank",
        "Recency Within Search (%)",
        "Source Corroboration Within Search (%)",
    }
)
OLDER_YEAR = 2020
NEWER_YEAR = 2025
RETRIEVAL_YEAR = 2026
LINK_COLUMN_INDEX = 2
EXPECTED_ROW_COUNT = 2


def _sample_run() -> dict[str, Any]:
    return {
        "options": {"topic": "graph neural networks"},
        "retrieved_at": f"{RETRIEVAL_YEAR}-12-05T00:00:00Z",
        "papers": [
            {
                "paper_id": "p1",
                "title": "Unrelated Older Study",
                "year": OLDER_YEAR,
                "doi": "10.1000/p1",
                "venue": "Workshop",
                "authors": [{"name": "Alice Smith"}],
                "provenance": [{"source_type": "openalex"}],
                "source_urls": ["https://openalex.org/W1"],
            },
            {
                "paper_id": "p2",
                "title": "Graph Neural Networks Survey",
                "abstract": "Graph neural networks over citation graphs.",
                "year": NEWER_YEAR,
                "doi": "10.1000/p2",
                "oa_url": "https://arxiv.org/pdf/2501.00001",
                "venue": "NeurIPS",
                "authors": [{"name": "Bob Jones"}],
                "provenance": [
                    {"source_type": "openalex"},
                    {"source_type": "semantic_scholar"},
                ],
                "source_urls": ["https://openalex.org/W2"],
            },
        ],
    }


def test_comparable_papers_omits_scores_and_preserves_retrieval_order() -> None:
    assert BANNED_FIELDS.isdisjoint(FIELDS)
    run = _sample_run()
    rows = comparable_papers(run)
    assert len(rows) == EXPECTED_ROW_COUNT
    for row in rows:
        assert BANNED_FIELDS.isdisjoint(row)
    # Retrieval order preserved: older/unrelated first paper stays at index 0.
    assert rows[0]["Title Query Match (%)"] < rows[1]["Title Query Match (%)"]
    assert rows[0]["Paper Age at Retrieval (Years)"] > rows[1]["Paper Age at Retrieval (Years)"]
    assert retrieval_year(run) == RETRIEVAL_YEAR
    assert ranking_year(run) == RETRIEVAL_YEAR


def test_preview_workbook_strips_banned_headers_and_reindexes_links() -> None:
    book = Workbook()
    papers_sheet = book.active
    assert papers_sheet is not None
    papers_sheet.title = "Papers"
    papers_sheet.append(["Discovery Rank", "Title", "Discovery Fit Score (%)", "Source URL"])
    papers_sheet.append([1, "First Paper", 99.5, "https://openalex.org/W1"])
    papers_sheet.cell(row=2, column=4).hyperlink = "https://openalex.org/W1"
    authors_sheet = book.create_sheet("Authors")
    authors_sheet.append(["Author", "Discovery Rank"])
    authors_sheet.append(["Alice Smith", 1])

    buffer = BytesIO()
    book.save(buffer)
    preview = preview_workbook(buffer, "graph neural networks", "2026-12-05T00:00:00Z")

    paper_headers = preview["sheets"]["Papers"]["headers"]
    assert paper_headers == ["Title", "Source URL"]
    assert BANNED_RANKING_HEADERS.isdisjoint(paper_headers)
    row = preview["sheets"]["Papers"]["rows"][0]
    assert row["values"] == ["First Paper", "https://openalex.org/W1"]
    assert row["links"] == {"1": "https://openalex.org/W1"}
    assert preview["sheets"]["Authors"]["headers"] == ["Author"]


def test_preview_run_and_dossier_emit_no_ranking_columns() -> None:
    run = _sample_run()
    preview = preview_run(run)
    paper_headers = preview["sheets"]["Papers"]["headers"]
    assert BANNED_FIELDS.isdisjoint(paper_headers)
    title_idx = paper_headers.index("Paper Title")
    assert preview["sheets"]["Papers"]["rows"][0]["values"][title_idx] == "Unrelated Older Study"
    assert (
        preview["sheets"]["Papers"]["rows"][1]["values"][title_idx]
        == "Graph Neural Networks Survey"
    )

    dossier = build_run_dossier(run)
    assert BANNED_FIELDS.isdisjoint(dossier["paper_headers"])
    assert [paper["title"] for paper in dossier["papers"]] == [
        "Unrelated Older Study",
        "Graph Neural Networks Survey",
    ]


def test_semantic_guard_allows_reddit_and_rejects_generic_single_words() -> None:
    evidence = "We evaluate GraphSAGE on Reddit datasets."
    assert field_role_supported("experiments", "datasets", "Reddit", evidence) is True
    assert valid_evidence_item(
        {
            "group": "experiments",
            "field": "datasets",
            "value": "Reddit",
            "evidence_text": evidence,
            "verification_status": "abstract_quote_matched",
        },
        {"content": evidence},
    )

    for generic in ("Method", "Model", "Dataset", "Table", "Figure", "Unknown"):
        quote = f"We evaluate our {generic} on the benchmark."
        assert field_role_supported("experiments", "datasets", generic, quote) is False

    assert (
        field_role_supported(
            "experiments",
            "datasets",
            "Albanian",
            "We present a dataset of news in Albanian.",
        )
        is False
    )


@pytest.mark.parametrize("guard_fn", [field_role_supported, host_field_role_supported])
@pytest.mark.parametrize("candidate", [" we proposed", "\tour method", "  this dataset"])
def test_semantic_guard_rejects_leading_whitespace_pronoun_datasets(
    guard_fn: Any,
    candidate: str,
) -> None:
    evidence = f"In experiments, {candidate.strip()} was evaluated on the benchmark."
    assert guard_fn("experiments", "datasets", candidate, evidence) is False
