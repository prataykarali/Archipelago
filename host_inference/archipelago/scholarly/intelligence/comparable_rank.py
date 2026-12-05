"""Deterministic, search-scoped paper metadata parameters (no ranking or scoring)."""

from __future__ import annotations

from typing import Any

from .search_rankings import paper_values, retrieval_year, title_match
from .standard_validation import distinct_standard_papers

FIELDS = (
    "Title Query Match (%)",
    "Abstract Query Match (%)",
    "Verified Source Count",
    "Author Count",
    "Abstract Reported",
    "Metadata Completeness (%)",
    "Paper Age at Retrieval (Years)",
    "DOI Reported",
    "Public Full-Text Link Reported",
    "Venue Reported",
    "Venue Papers in This Search",
    "Venue Mean Title Match in This Search (%)",
    "Venue Public Full-Text Links in This Search",
)
YEAR_PREFIX_LEN = 4
PERCENT_DECIMALS = 1


def _year(paper: dict[str, Any]) -> int:
    """Return the validated publication year, including date-only records."""
    value = paper.get("year")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return int(str(paper["publication_date"])[:YEAR_PREFIX_LEN])


def comparable_papers(run: dict[str, Any]) -> list[dict[str, int | float]]:
    """Extract deterministic paper and venue parameters preserving retrieval order.

    No composite scores, rankings, or cohort normalizations are computed.
    """
    papers = distinct_standard_papers(run.get("papers") or [])
    if not papers:
        return []
    topic = str((run.get("options") or {}).get("topic") or "")
    as_of_year = retrieval_year(run)
    venue_groups: dict[str, list[dict[str, Any]]] = {}
    for paper in papers:
        venue = " ".join(str(paper.get("venue") or "").casefold().split())
        if venue:
            venue_groups.setdefault(venue, []).append(paper)
    rows: list[dict[str, int | float]] = []
    for paper in papers:
        year = _year(paper)
        base = paper_values(paper, topic, as_of_year)
        title = title_match(paper["title"], topic)
        abstract = title_match(paper.get("abstract") or "", topic)
        venue = " ".join(str(paper.get("venue") or "").casefold().split())
        venue_papers = venue_groups.get(venue, []) if venue else []
        rows.append(
            {
                "Title Query Match (%)": title,
                "Abstract Query Match (%)": abstract,
                "Verified Source Count": int(base["Verified Source Count"]),
                "Author Count": int(base["Author Count"]),
                "Abstract Reported": int(bool(paper.get("abstract"))),
                "Metadata Completeness (%)": float(base["Metadata Completeness (%)"]),
                "Paper Age at Retrieval (Years)": max(0, as_of_year - year),
                "DOI Reported": int(bool(paper.get("doi"))),
                "Public Full-Text Link Reported": int(
                    str(paper.get("oa_url") or "").startswith("https://")
                ),
                "Venue Reported": int(bool(venue)),
                "Venue Papers in This Search": len(venue_papers),
                "Venue Mean Title Match in This Search (%)": round(
                    sum(title_match(item.get("title"), topic) for item in venue_papers)
                    / len(venue_papers),
                    PERCENT_DECIMALS,
                )
                if venue_papers
                else 0.0,
                "Venue Public Full-Text Links in This Search": sum(
                    str(item.get("oa_url") or "").startswith("https://") for item in venue_papers
                ),
            }
        )
    return rows
