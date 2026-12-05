"""Compact 3-sheet rankable parameters Excel export: Authors, Publications, Papers."""

from __future__ import annotations

from collections.abc import Callable
from io import BytesIO
import math
from typing import Any

from openpyxl import Workbook

from .graph import venue_key
from .workbook_cells import (
    clean_join,
    clean_str,
    finalize_sheet,
    init_relational_sheet,
    safe_cell,
    safe_int,
)
from .workbook_entities import WorkbookContext, build_workbook_context, paper_year

RANKABLE3_HEADERS: dict[str, list[str]] = {
    "Authors": [
        "Author Name",
        "Author ID",
        "ORCID",
        "OpenAlex Author ID",
        "Semantic Scholar Author ID",
        "Primary Affiliation",
        "Country",
        "h_index",
        "i10_index",
        "i20_index",
        "i100_index",
        "g_index",
        "m_quotient",
        "e_index",
        "total_publications",
        "total_citations",
        "mean_citations",
        "median_citations",
        "max_citations",
        "citations_last_1y",
        "citations_last_3y",
        "citations_last_5y",
        "first_publication_year",
        "career_duration_years",
        "highly_cited_papers_count",
        "first_author_count",
        "last_author_count",
        "corresponding_author_count",
        "distinct_collaborators",
        "international_collaborations",
        "papers_in_run",
        "Provider",
        "Completeness Status",
    ],
    "Publications": [
        "Venue Name",
        "Venue Type",
        "Publisher",
        "ISSN",
        "ISSN-L",
        "OpenAlex Source ID",
        "venue_h_index",
        "venue_i10_index",
        "two_year_mean_citedness",
        "total_works_count",
        "total_cited_by_count",
        "jif",
        "five_year_jif",
        "citescore",
        "sjr",
        "snip",
        "quartile",
        "google_scholar_h5_index",
        "google_scholar_h5_median",
        "acceptance_rate_pct",
        "papers_in_run",
        "is_oa",
        "doaj_indexed",
        "scopus_indexed",
        "wos_indexed",
        "Provider",
    ],
    "Papers": [
        "Paper Title",
        "DOI",
        "Publication Year",
        "Publication Type",
        "Venue",
        "Publisher",
        "Authors",
        "Author Count",
        "Open Access",
        "OA URL",
        "Provider",
        "primary_citation_count",
        "reference_count",
        "citations_last_1y",
        "citations_last_3y",
        "citations_last_5y",
        "citations_per_year",
        "citation_velocity",
        "citation_acceleration",
        "fwci",
        "citation_percentile",
        "influential_citations",
        "lead_author_h_index",
        "lead_author_i10_index",
        "lead_author_i20_index",
        "lead_author_g_index",
        "max_author_h_index",
        "max_author_i10_index",
        "max_author_g_index",
        "venue_h_index",
        "venue_two_year_mean_citedness",
    ],
}


def _safe_float(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        num = float(value)
        return num if math.isfinite(num) else None
    return None


def _primary_author_metrics(entry: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    obs_list = entry.get("observations") or []
    primary = next(
        (o for o in obs_list if o.get("enrichment_status") == "AVAILABLE" and o.get("metrics")),
        obs_list[0] if obs_list else {},
    )
    return primary, dict(primary.get("metrics") or {})


def _populate_authors(
    add: Callable[[str, list[Any]], None], ctx: WorkbookContext
) -> dict[str, dict[str, Any]]:
    metrics_by_aid: dict[str, dict[str, Any]] = {}
    for entry in ctx.authors:
        primary, m = _primary_author_metrics(entry)
        metrics_by_aid[entry["author_id"]] = m
        affs = entry.get("current_affiliations") or []
        primary_aff = None
        if affs:
            first_aff = affs[0]
            primary_aff = (
                clean_str(first_aff.get("institution") or first_aff.get("name"))
                if isinstance(first_aff, dict)
                else clean_str(first_aff)
            )
        add(
            "Authors",
            [
                entry["full_name"],
                entry["author_id"],
                entry.get("orcid"),
                entry.get("openalex_id"),
                entry.get("semantic_scholar_id"),
                primary_aff,
                clean_join(entry.get("country_codes") or []),
                safe_int(m.get("h_index")),
                safe_int(m.get("i10_index")),
                safe_int(m.get("i20_index")),
                safe_int(m.get("i100_index")),
                safe_int(m.get("g_index")),
                _safe_float(m.get("m_quotient")),
                _safe_float(m.get("e_index")),
                safe_int(
                    m.get("total_publications")
                    if m.get("total_publications") is not None
                    else m.get("publication_count")
                ),
                safe_int(
                    m.get("total_citations")
                    if m.get("total_citations") is not None
                    else m.get("citation_count")
                ),
                _safe_float(m.get("mean_citations")),
                _safe_float(m.get("median_citations")),
                safe_int(m.get("max_citations")),
                safe_int(m.get("citations_last_1y")),
                safe_int(m.get("citations_last_3y")),
                safe_int(m.get("citations_last_5y")),
                safe_int(
                    m.get("first_publication_year")
                    if m.get("first_publication_year") is not None
                    else m.get("earliest_year")
                ),
                safe_int(m.get("career_duration_years")),
                safe_int(m.get("highly_cited_papers_count")),
                safe_int(
                    m.get("first_author_count")
                    if m.get("first_author_count") is not None
                    else entry.get("first_author_count")
                ),
                safe_int(
                    m.get("last_author_count")
                    if m.get("last_author_count") is not None
                    else entry.get("last_author_count")
                ),
                safe_int(
                    m.get("corresponding_author_count")
                    if m.get("corresponding_author_count") is not None
                    else entry.get("corresponding_author_count")
                ),
                safe_int(m.get("distinct_collaborators")),
                safe_int(m.get("international_collaborations")),
                len(entry.get("papers") or []),
                clean_str(primary.get("provider")) or "paper_metadata",
                clean_str(m.get("completeness_status"))
                or clean_str(primary.get("enrichment_status")),
            ],
        )
    return metrics_by_aid


def _populate_publications(
    add: Callable[[str, list[Any]], None], ctx: WorkbookContext
) -> dict[str, dict[str, Any]]:
    details_by_vid: dict[str, dict[str, Any]] = {}
    for ventry in ctx.venues:
        vd = dict(ventry.get("details") or {})
        details_by_vid[ventry["venue_id"]] = vd
        indexing = vd.get("indexing") or {}
        add(
            "Publications",
            [
                clean_str(vd.get("venue_name") or (ventry.get("paper") or {}).get("venue")),
                clean_str(vd.get("venue_type")),
                clean_str(vd.get("publisher")),
                clean_str(vd.get("issn")),
                clean_str(vd.get("issn_l")),
                clean_str(vd.get("openalex_source_id")),
                safe_int(vd.get("h_index")),
                safe_int(vd.get("i10_index")),
                _safe_float(vd.get("two_year_mean_citedness")),
                safe_int(vd.get("works_count")),
                safe_int(vd.get("cited_by_count")),
                _safe_float(vd.get("jif")),
                _safe_float(vd.get("five_year_jif")),
                _safe_float(vd.get("citescore")),
                _safe_float(vd.get("sjr")),
                _safe_float(vd.get("snip")),
                clean_str(vd.get("quartile")),
                safe_int(vd.get("google_scholar_h5_index")),
                safe_int(vd.get("google_scholar_h5_median")),
                _safe_float(vd.get("acceptance_rate")),
                len(ventry.get("papers") or []),
                vd.get("is_oa"),
                indexing.get("doaj") if isinstance(indexing, dict) else None,
                indexing.get("scopus") if isinstance(indexing, dict) else None,
                indexing.get("wos") if isinstance(indexing, dict) else None,
                clean_str(vd.get("provider")) or "paper_metadata",
            ],
        )
    return details_by_vid


def _max_int(values: list[int | None]) -> int | None:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _populate_papers(
    add: Callable[[str, list[Any]], None],
    ctx: WorkbookContext,
    metrics_by_aid: dict[str, dict[str, Any]],
    details_by_vid: dict[str, dict[str, Any]],
) -> None:
    aids_by_pid: dict[str, list[str]] = {}
    for rel in ctx.paper_author_rows:
        lst = aids_by_pid.setdefault(str(rel["paper_id"]), [])
        if rel["author_id"] not in lst:
            lst.append(rel["author_id"])

    for paper in ctx.papers:
        pid = str(paper["paper_id"])
        ids = paper.get("identifiers") or {}
        cm = paper.get("citation_metrics") or {}
        vd = dict(paper.get("venue_details") or {})
        vid = venue_key(paper)
        if not vd and vid and vid in details_by_vid:
            vd = details_by_vid[vid]
        author_names = [
            clean_str(a.get("name"))
            for a in (paper.get("authors") or [])
            if isinstance(a, dict) and clean_str(a.get("name"))
        ]
        paper_aids = aids_by_pid.get(pid, [])
        paper_a_metrics = [metrics_by_aid.get(aid, {}) for aid in paper_aids]
        lead_m = paper_a_metrics[0] if paper_a_metrics else {}

        pct_raw = paper.get("citation_normalized_percentile")
        pct_val = pct_raw.get("value") if isinstance(pct_raw, dict) else pct_raw
        add(
            "Papers",
            [
                clean_str(paper.get("title")),
                clean_str(ids.get("doi") or paper.get("doi")),
                paper_year(paper),
                clean_str(paper.get("publication_type")),
                clean_str(paper.get("venue")),
                clean_str(paper.get("publisher") or vd.get("publisher")),
                clean_join(author_names),
                len(paper.get("authors") or []),
                paper.get("is_open_access"),
                clean_str(paper.get("oa_url") or paper.get("pdf_url")),
                clean_str(paper.get("citation_provider") or paper.get("source")),
                safe_int(paper.get("citation_count")),
                safe_int(paper.get("reference_count")),
                safe_int(cm.get("last_1y")),
                safe_int(cm.get("last_3y")),
                safe_int(cm.get("last_5y")),
                _safe_float(
                    cm.get("citations_per_year")
                    if cm.get("citations_per_year") is not None
                    else paper.get("citations_per_year")
                ),
                _safe_float(cm.get("citation_velocity")),
                _safe_float(cm.get("citation_acceleration")),
                _safe_float(paper.get("fwci")),
                _safe_float(pct_val),
                safe_int(paper.get("influential_citations")),
                safe_int(lead_m.get("h_index")),
                safe_int(lead_m.get("i10_index")),
                safe_int(lead_m.get("i20_index")),
                safe_int(lead_m.get("g_index")),
                _max_int([safe_int(m.get("h_index")) for m in paper_a_metrics]),
                _max_int([safe_int(m.get("i10_index")) for m in paper_a_metrics]),
                _max_int([safe_int(m.get("g_index")) for m in paper_a_metrics]),
                safe_int(vd.get("h_index")),
                _safe_float(vd.get("two_year_mean_citedness")),
            ],
        )


def build_rankable3_workbook(
    run: dict[str, Any], sanitizer: Callable[[Any], Any] = safe_cell
) -> BytesIO:
    """Build the 3-sheet rankable parameters .xlsx workbook (Authors, Publications, Papers)."""
    book = Workbook()
    default_sheet = book.active
    if default_sheet is not None:
        book.remove(default_sheet)

    sheets = {name: book.create_sheet(name) for name in RANKABLE3_HEADERS}
    widths_by_sheet = {
        name: init_relational_sheet(sheets[name], cols) for name, cols in RANKABLE3_HEADERS.items()
    }

    def add(name: str, values: list[Any]) -> None:
        sheets[name].append([sanitizer(value) for value in values])

    ctx = build_workbook_context(run)
    metrics_by_aid = _populate_authors(add, ctx)
    details_by_vid = _populate_publications(add, ctx)
    _populate_papers(add, ctx, metrics_by_aid, details_by_vid)

    for name, cols in RANKABLE3_HEADERS.items():
        finalize_sheet(sheets[name], name, cols, widths_by_sheet[name])

    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
