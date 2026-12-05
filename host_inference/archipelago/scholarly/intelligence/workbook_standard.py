"""Human-readable 5-sheet Standard Research Intelligence Excel export.

Preserves build_standard_workbook(run) and _valid_author_name(author) for legacy
dossier/integrity consumers without magic numbers or oversized modules.
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import Any

from openpyxl import Workbook  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font  # type: ignore[import-untyped]

from .ranking_metrics import (
    nonnegative_number,
    openalex_citation_percentile,
    relevance_score,
)
from .standard_validation import distinct_standard_papers
from .workbook_standard_sheets import (
    build_registries,
    write_authors_and_venues_sheets,
)
from .workbook_standard_styles import (
    BODY_FONT,
    BODY_FONT_SIZE,
    COL_W_AUTHOR,
    COL_W_AVG,
    COL_W_BENCH,
    COL_W_CATEGORY,
    COL_W_DATE,
    COL_W_EXP,
    COL_W_LINK,
    COL_W_METHOD,
    COL_W_PCT,
    COL_W_REF,
    COL_W_SRC,
    COL_W_SUBJECT,
    COL_W_TITLE,
    COL_W_TYPE,
    COL_W_WIDE_TEXT,
    COL_W_YEAR,
    FONT_FAMILY,
    HEADER_FILL,
    HEADER_FONT,
    SHORT_DATE_LEN,
    START_LABEL_WIDTH,
    START_TITLE_HEIGHT,
    START_VALUE_WIDTH,
    SUBTITLE_FONT,
    THIN_BORDER,
    TITLE_FONT,
    YEAR_PREFIX_LEN,
    clean_human_type,
    clean_list_field,
    init_data_sheet,
    provider_label,
    safe_standard_cell,
    set_link,
    style_data_sheet,
    valid_author_name,
)

STANDARD_SHEETS = ("Start Here", "Papers", "Authors", "Publications", "Sources")
_valid_author_name = valid_author_name

UNAVAILABLE_REASONS = {
    "Benchmark performance": "Needs a named benchmark and reported numeric result in the paper evidence",
    "g-index": "Needs each author's work-level citation distribution",
    "Median citations / work": "Needs each author's work-level citation distribution",
    "Field-normalized impact": "No verified author aggregate supplied by connected sources",
    "JIF (Clarivate)": "Clarivate Journal Citation Reports is not connected",
    "CiteScore (Scopus)": "Scopus CiteScore is not connected",
    "SJR (SCImago)": "SCImago data is not joined by verified ISSN",
    "SNIP": "Scopus SNIP is not connected",
    "Journal quartile": "SCImago/JCR category-year data is not joined",
    "CORE / ICORE rank": "ICORE conference catalog is not joined",
    "Acceptance rate": "No year-specific verified venue source is connected",
    "h5-index": "No verified five-year venue series is connected",
    "h5-median": "No verified five-year venue series is connected",
}


def _format_relevance(rel: dict[str, Any] | None) -> str | None:
    if not isinstance(rel, dict):
        return None
    label = str(rel.get("label") or "").replace("_", " ").title()
    conf = rel.get("confidence")
    if label and isinstance(conf, (int, float)):
        return f"{label} ({conf:.2f})"
    return label or None


def build_standard_workbook(run: dict[str, Any]) -> BytesIO:
    """Build the 5-sheet human-readable Standard Research Export."""
    book = Workbook()
    default_sheet = book.active
    if default_sheet is not None:
        book.remove(default_sheet)
    sheets = {name: book.create_sheet(name) for name in STANDARD_SHEETS}

    all_papers = run.get("papers") or []
    papers = [
        paper
        for paper in distinct_standard_papers(all_papers)
        if any(_valid_author_name(author) for author in paper.get("authors") or [])
    ]
    candidate_count = int(run.get("candidate_count") or len(all_papers))
    topic = str((run.get("options") or {}).get("topic") or run.get("topic") or "Research Topic")
    disambig = run.get("query_disambiguation") or {}
    domain_label = str(disambig.get("resolved_domain") or "general").replace("_", " ").upper()
    retrieved_date = str(run.get("retrieved_at") or "")[:SHORT_DATE_LEN]
    ranking_year = (
        int(retrieved_date[:YEAR_PREFIX_LEN])
        if retrieved_date[:YEAR_PREFIX_LEN].isdigit()
        else date.today().year
    )

    obs_by_id: dict[str, dict[str, Any]] = {
        str(row["id"]): row for row in (run.get("author_observations") or []) if row.get("id")
    }
    authors_by_key, venues_by_key = build_registries(papers, obs_by_id)

    sh = sheets["Start Here"]
    sh.views.sheetView[0].showGridLines = True
    sh.column_dimensions["A"].width = START_LABEL_WIDTH
    sh.column_dimensions["B"].width = START_VALUE_WIDTH
    sh.append(["Archipelago Research Report", ""])
    sh["A1"].font = TITLE_FONT
    sh.row_dimensions[1].height = START_TITLE_HEIGHT
    sh.append(["Prepared for students, educators, and librarians", ""])
    sh["A2"].font = BODY_FONT
    sh.append(["", ""])

    summary_rows = [
        ("Search query", topic),
        ("Topic / domain", domain_label),
        ("Retrieval date", retrieved_date or "Not recorded"),
        ("Discovery candidates", candidate_count),
        ("Valid papers included", len(papers)),
        ("Distinct researchers", len(authors_by_key)),
        ("Publications / venues", len(venues_by_key)),
        ("Export mode", "Standard Research Export (5 sheets)"),
    ]
    sh.append(["Summary", "Details"])
    for c in sh[4]:
        c.font = HEADER_FONT
        c.fill = HEADER_FILL
        c.border = THIN_BORDER
    for label, val in summary_rows:
        sh.append([label, safe_standard_cell(val)])
        r = sh.max_row
        sh.cell(r, 1).font = Font(name=FONT_FAMILY, size=BODY_FONT_SIZE, bold=True, color="1A1A1A")
        sh.cell(r, 2).font = BODY_FONT
        sh.cell(r, 1).border = THIN_BORDER
        sh.cell(r, 2).border = THIN_BORDER
        sh.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top")

    papers_sh = sheets["Papers"]
    n_papers = len(papers)
    inc_m = n_papers == 0 or any(clean_list_field(p.get("methods")) for p in papers)
    inc_d = n_papers == 0 or any(clean_list_field(p.get("datasets")) for p in papers)
    inc_e = n_papers == 0 or any(clean_list_field(p.get("evaluation_metrics")) for p in papers)

    col_specs: list[tuple[str, int, bool, str | None]] = [
        ("Paper title", COL_W_TITLE, True, None),
        ("Authors", COL_W_AUTHOR, True, None),
        ("Year", COL_W_YEAR, False, "0"),
        ("Publication venue", COL_W_SUBJECT, True, None),
        ("Publication type", COL_W_TYPE, False, None),
        ("Citation count", COL_W_DATE, False, "#,##0"),
        ("Citations per year", COL_W_LINK, False, "0.00"),
        ("Citation source", COL_W_TYPE, False, None),
        ("Topic relevance", COL_W_SRC, False, None),
        ("Relevance score (0-1)", COL_W_TYPE, False, "0.000"),
        ("FWCI (OpenAlex)", COL_W_REF, False, "0.00"),
        ("Citation percentile (OpenAlex)", COL_W_PCT, False, "0.0%"),
        ("Influential citations (Semantic Scholar)", COL_W_CATEGORY, False, "#,##0"),
        ("Indexed references", COL_W_REF, False, "#,##0"),
        ("Benchmark performance", COL_W_BENCH, True, None),
        ("Reproducibility indicators", COL_W_SUBJECT, True, None),
    ]
    if inc_m:
        col_specs.append(("Research method", COL_W_METHOD, True, None))
    if inc_d:
        col_specs.append(("Dataset / benchmark", COL_W_CATEGORY, True, None))
    if inc_e:
        col_specs.append(("Evaluation metric", COL_W_SRC, True, None))
    col_specs.extend(
        [
            ("Open access", COL_W_LINK, False, None),
            ("DOI", COL_W_METHOD, False, None),
            ("Paper link", COL_W_LINK, False, None),
            ("Verified sources", COL_W_SUBJECT, True, None),
            ("Method evidence", COL_W_TYPE, False, None),
            ("Code link available", COL_W_TYPE, False, None),
            ("Data link available", COL_W_TYPE, False, None),
            ("Checkpoint link available", COL_W_SRC, False, None),
            ("Experimental details available", COL_W_EXP, False, None),
        ]
    )

    papers_headers = [c[0] for c in col_specs]
    papers_widths = [c[1] for c in col_specs]
    doi_col_idx = papers_headers.index("DOI") + 1
    link_col_idx = papers_headers.index("Paper link") + 1
    init_data_sheet(papers_sh, papers_headers, papers_widths)

    for paper in papers:
        authors_str = "; ".join(
            a.get("name") or "" for a in (paper.get("authors") or []) if _valid_author_name(a)
        )
        doi = paper.get("doi")
        doi_url = f"https://doi.org/{doi}" if doi else None
        paper_url = paper.get("url") or paper.get("oa_url") or doi_url
        verified_sources = ", ".join(
            sorted(
                {
                    lbl
                    for p in (paper.get("provenance") or [])
                    if (lbl := provider_label(p.get("source_type")))
                }
            )
        )
        cit_count = paper.get("citation_count")
        cit_prov = provider_label(paper.get("citation_provider")) if cit_count is not None else None
        year_val = paper.get("year")
        if (
            year_val is None
            and isinstance(paper.get("publication_date"), str)
            and paper["publication_date"][:YEAR_PREFIX_LEN].isdigit()
        ):
            year_val = int(paper["publication_date"][:YEAR_PREFIX_LEN])
        row_vals: list[Any] = [
            safe_standard_cell(paper.get("title")),
            safe_standard_cell(authors_str or None),
            year_val,
            safe_standard_cell(paper.get("venue")),
            safe_standard_cell(clean_human_type(paper.get("publication_type"))),
            cit_count,
            paper.get("citations_per_year"),
            safe_standard_cell(cit_prov),
            safe_standard_cell(_format_relevance(paper.get("relevance_classification"))),
            relevance_score(paper),
            nonnegative_number(paper.get("fwci")),
            openalex_citation_percentile(paper),
            nonnegative_number(paper.get("influential_citations")),
            paper.get("reference_count")
            if paper.get("reference_count") is not None
            else (len(paper["references"]) if paper.get("references") else None),
            safe_standard_cell(clean_list_field(paper.get("benchmark_performance"))),
            None,
        ]
        if inc_m:
            row_vals.append(safe_standard_cell(clean_list_field(paper.get("methods"))))
        if inc_d:
            row_vals.append(safe_standard_cell(clean_list_field(paper.get("datasets"))))
        if inc_e:
            row_vals.append(safe_standard_cell(clean_list_field(paper.get("evaluation_metrics"))))
        oa_val = (
            "Yes"
            if paper.get("is_open_access") is True
            else ("No" if paper.get("is_open_access") is False else None)
        )
        row_vals.extend(
            [
                oa_val,
                safe_standard_cell(doi),
                safe_standard_cell(paper_url),
                safe_standard_cell(verified_sources or None),
                "Yes" if paper.get("methods") else None,
                "Yes" if paper.get("code_repo_urls") else None,
                "Yes" if paper.get("dataset_repo_urls") else None,
                "Yes" if paper.get("checkpoint_urls") else None,
                "Yes" if paper.get("experimental_details_url") else None,
            ]
        )
        papers_sh.append(row_vals)
        r = papers_sh.max_row
        if doi_url:
            set_link(papers_sh.cell(r, doi_col_idx), doi_url, doi)
        if paper_url:
            set_link(papers_sh.cell(r, link_col_idx), paper_url, "Open paper")

    style_data_sheet(
        papers_sh,
        papers_headers,
        papers_widths,
        {i for i, c in enumerate(col_specs, 1) if c[2]},
        {i: c[3] for i, c in enumerate(col_specs, 1) if c[3]},
    )

    write_authors_and_venues_sheets(
        sheets["Authors"], sheets["Publications"], authors_by_key, venues_by_key, ranking_year
    )

    sources_sh = sheets["Sources"]
    sources_headers = [
        "Paper title",
        "Source name",
        "Source URL",
        "Discovery vs Enrichment",
        "Retrieved date",
        "Verification status",
    ]
    sources_widths = [COL_W_WIDE_TEXT, COL_W_AVG, COL_W_SRC, COL_W_SRC, COL_W_DATE, COL_W_SRC]
    init_data_sheet(sources_sh, sources_headers, sources_widths)
    for paper in papers:
        seen_prov: set[tuple[str, str]] = set()
        for p in paper.get("provenance") or []:
            stype = str(p.get("source_type") or "").casefold()
            sname = provider_label(stype)
            if not sname:
                continue
            role = (
                "Enrichment"
                if str(p.get("contribution_type") or "") == "stage2_enrichment"
                else "Discovery"
            )
            if (stype, role) in seen_prov:
                continue
            seen_prov.add((stype, role))
            surl = p.get("source_url")
            if not (isinstance(surl, str) and surl.startswith(("https://", "http://"))):
                surl = f"https://doi.org/{paper['doi']}" if paper.get("doi") else None
            rdate = str(
                p.get("fetched_at") or paper.get("retrieved_at") or run.get("retrieved_at") or ""
            )[:SHORT_DATE_LEN]
            vstatus = (
                "Verified record"
                if p.get("source_record_id") or p.get("artifact_sha256")
                else "Referenced"
            )
            sources_sh.append(
                [
                    safe_standard_cell(paper.get("title")),
                    safe_standard_cell(sname),
                    safe_standard_cell(surl),
                    role,
                    rdate or None,
                    vstatus,
                ]
            )
            if surl:
                set_link(sources_sh.cell(sources_sh.max_row, 3), surl, f"View on {sname}")
    style_data_sheet(sources_sh, sources_headers, sources_widths, {1}, {})
    sh.append(["", ""])
    sh.append(
        [
            "Notes & limitations",
            "Blank metric cells mean connected sources did not verify that value.",
        ]
    )
    sh.cell(sh.max_row, 1).font = SUBTITLE_FONT

    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
