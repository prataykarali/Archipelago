"""Compact 3-sheet bibliometric Excel export (bibliometric30.v1).

Matches the core 30-metric layout (AUTHORS A:P, PUBLICATIONS A:L, PAPERS A:AA)
with blank missing cells (no status strings), provenance availability comments,
clickable hyperlinks, formula neutralization, and exact highlight styling.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .bibliometric_values import author_metrics, paper_metrics, publication_metrics
from .graph import author_key, venue_key
from .metric_registry import METRIC_SPECS
from .standard_validation import distinct_standard_papers
from .workbook_rankable_rows import (
    ELIGIBLE_GLOBAL_LABEL,
    STATUS_TOKENS,
    UNCALIBRATED_WORK_TYPES,
    _bare_oa_author,
    _bare_orcid,
    _date_precision,
    _safe_http_url,
    _select_first_pub,
    _unescape_display,
    collect_authors,
    format_venue_category,
    is_preprint_venue,
    resolve_metric_cell,
)
from .workbook_standard import _valid_author_name

FONT_FAMILY = "Helvetica Neue"
HEADER_FILL = PatternFill("solid", fgColor="233B50")
HEADER_HIGHLIGHT_FILL = PatternFill("solid", fgColor="0E5E5E")
HEADER_FONT = Font(name=FONT_FAMILY, size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name=FONT_FAMILY, size=10, color="1A1A1A")
HIGHLIGHT_VALUE_FONT = Font(name=FONT_FAMILY, size=10, bold=True, color="0A3D3D")
ALT_FILL = PatternFill("solid", fgColor="F3F7F8")
HIGHLIGHT_FILL_EVEN = PatternFill("solid", fgColor="D9F1EC")
HIGHLIGHT_FILL_ODD = PatternFill("solid", fgColor="E5F6F3")
RULE = Side(style="hair", color="DCE5E8")
ROW_BORDER = Border(bottom=RULE)
HEADER_ROW_HEIGHT = 42
DATA_ROW_HEIGHT = 21
METRIC_COL_WIDTH = 20
MAX_TEXT = 32000
ISO_DATE_LEN = 10
MIN_YEAR_DIGITS = 4

SCHEMA_COMMENT_AUTHOR = "Archipelago schema"
RANKING_GATE_COMMENT_AUTHOR = "Archipelago ranking gate"
AVAILABILITY_COMMENT_AUTHOR = "Archipelago availability"
UNRESOLVED_GATE_COMMENT = "No verified persistent author profile linked; never merged solely on name."

COMPACT_IDENTITY_COLUMNS: dict[str, tuple[tuple[str, int], ...]] = {
    "AUTHORS": (
        ("Author ID", 22),
        ("Author Name", 26),
        ("ORCID", 22),
        ("Identity Confidence", 28),
        ("Profile Completeness", 30),
        ("Ranking Eligibility", 34),
    ),
    "PUBLICATIONS": (
        ("Venue ID", 22),
        ("Venue Name", 44),
        ("Venue Category", 22),
        ("Metric Scope", 42),
    ),
    "PAPERS": (
        ("Paper ID", 24),
        ("Paper Title", 48),
        ("Authors", 36),
        ("Author IDs", 24),
        ("Venue", 34),
        ("Venue Category", 20),
        ("Venue ID", 20),
        ("Year", 10),
        ("First Public Date", 16),
        ("Citation Snapshot Date", 18),
        ("Affiliation Metadata", 18),
        ("DOI", 28),
        ("Provider URL", 42),
        ("Repository / OA URL", 42),
        ("Date Precision", 14),
    ),
}

COMPACT_METRICS: dict[str, tuple[str, ...]] = {
    "AUTHORS": (
        "h-index",
        "i10-index",
        "Total citations",
        "Total publications",
        "Citations (1 year)",
        "Citations (3 years)",
        "Citations (5 years)",
        "Mean citations",
        "Citation velocity",
        "Citation acceleration",
    ),
    "PUBLICATIONS": (
        "h-index",
        "i10-index",
        "i100-index",
        "Total citations",
        "Total publications",
        "Mean citations per paper",
        "Two-year mean citedness",
        "Cited publication percentage",
    ),
    "PAPERS": (
        "Total citation count",
        "Influential citation count",
        "Reference count",
        "Citations (1 year)",
        "Citations (3 years)",
        "Citations (5 years)",
        "Citations per year",
        "Citation velocity",
        "Citation acceleration",
        "Author count",
        "Institution count",
        "Collaborating country count",
    ),
}

COMPACT_HIGHLIGHTS: dict[str, frozenset[str]] = {
    "AUTHORS": frozenset({"h-index", "i10-index", "Total citations", "Citation velocity"}),
    "PUBLICATIONS": frozenset(
        {
            "h-index",
            "i10-index",
            "i100-index",
            "Total citations",
            "Two-year mean citedness",
            "Cited publication percentage",
        }
    ),
    "PAPERS": frozenset({"Total citation count", "Citations per year", "Citation velocity"}),
}


def _safe_text(value: Any) -> Any:
    """Prevent untrusted metadata strings from becoming spreadsheet formulas."""
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)[:MAX_TEXT]
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) or text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _init_sheet(book: Workbook, name: str) -> Any:
    sheet = book.create_sheet(name)
    id_cols = COMPACT_IDENTITY_COLUMNS[name]
    metric_cols = COMPACT_METRICS[name]
    headers = (*(col for col, _w in id_cols), *metric_cols)
    highlights = COMPACT_HIGHLIGHTS[name]
    sheet.append(headers)
    sheet.freeze_panes = "C2"
    sheet.sheet_view.showGridLines = False
    sheet.row_dimensions[1].height = HEADER_ROW_HEIGHT
    for index, cell in enumerate(sheet[1], 1):
        is_metric = index > len(id_cols)
        header_name = str(cell.value or "")
        cell.fill = HEADER_HIGHLIGHT_FILL if is_metric and header_name in highlights else HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        width = METRIC_COL_WIDTH if is_metric else id_cols[index - 1][1]
        sheet.column_dimensions[get_column_letter(index)].width = width
        if is_metric:
            spec = METRIC_SPECS[name][header_name]
            cell.comment = Comment(
                f"Provider: {spec.primary_source}\n"
                f"Formula: {spec.formula}\n"
                f"Unit: {spec.unit}\n"
                f"Applicability: {spec.applicability}",
                SCHEMA_COMMENT_AUTHOR,
            )
    return sheet


def _append_row(
    sheet: Any,
    identity: list[Any],
    metrics: dict[str, Any],
    context: dict[str, Any],
    links: dict[int, str],
    cell_comments: dict[int, tuple[str, str]] | None = None,
) -> None:
    name = sheet.title
    id_len = len(COMPACT_IDENTITY_COLUMNS[name])
    metric_names = COMPACT_METRICS[name]
    highlights = COMPACT_HIGHLIGHTS[name]
    resolved_pairs: list[tuple[int | float | None, str | None]] = []
    for metric_name in metric_names:
        val, reason = resolve_metric_cell(name, metric_name, metrics.get(metric_name), context)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            resolved_pairs.append((val, None))
        elif isinstance(val, str) and val in STATUS_TOKENS:
            resolved_pairs.append((None, reason))
        else:
            resolved_pairs.append((None, reason))

    sheet.append(
        [
            *(_safe_text(value) for value in identity),
            *(val for val, _reason in resolved_pairs),
        ]
    )
    row_idx = sheet.max_row
    is_even = row_idx % 2 == 0
    sheet.row_dimensions[row_idx].height = DATA_ROW_HEIGHT

    for col_idx in range(1, id_len + len(metric_names) + 1):
        cell = sheet.cell(row_idx, col_idx)
        cell.border = ROW_BORDER
        if col_idx <= id_len:
            cell.font = BODY_FONT
            if is_even:
                cell.fill = ALT_FILL
            cell.alignment = Alignment(horizontal="left", vertical="center")
            if col_idx in links:
                cell.hyperlink = links[col_idx]
            if cell_comments and col_idx in cell_comments:
                text, author = cell_comments[col_idx]
                cell.comment = Comment(text, author)
            continue

        offset = col_idx - id_len - 1
        metric_name = metric_names[offset]
        val, reason = resolved_pairs[offset]
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            cell.number_format = "#,##0.00" if isinstance(val, float) else "#,##0"
            cell.alignment = Alignment(horizontal="right", vertical="center")
            if metric_name in highlights:
                cell.font = HIGHLIGHT_VALUE_FONT
                cell.fill = HIGHLIGHT_FILL_EVEN if is_even else HIGHLIGHT_FILL_ODD
            else:
                cell.font = BODY_FONT
                if is_even:
                    cell.fill = ALT_FILL
        else:
            cell.font = BODY_FONT
            if is_even:
                cell.fill = ALT_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if reason:
                cell.comment = Comment(reason, AVAILABILITY_COMMENT_AUTHOR)


def _compact_author_row(entry: dict[str, Any]) -> tuple[list[Any], dict[str, Any], dict[int, tuple[str, str]]]:
    obs: dict[str, Any] | None = entry.get("obs")
    resolved_obs = (
        obs
        if obs
        and obs.get("provider") in {"openalex", "semantic_scholar"}
        and obs.get("enrichment_status") == "AVAILABLE"
        else None
    )
    orcid = _bare_orcid((resolved_obs or obs or {}).get("orcid")) or entry.get("orcid")
    if resolved_obs is None:
        return (
            [
                entry["key"],
                entry["name"],
                orcid,
                "Unresolved",
                "Unavailable",
                "Excluded — identity unresolved",
            ],
            {"resolved": False},
            {6: (UNRESOLVED_GATE_COMMENT, RANKING_GATE_COMMENT_AUTHOR)},
        )
    prov = str(resolved_obs.get("provider") or "")
    oa_id = (_bare_oa_author(resolved_obs.get("id")) if prov == "openalex" else None) or entry.get("oa_id")
    label = "OpenAlex" if prov == "openalex" else "Semantic Scholar"
    confidence = "ORCID-linked (provider)" if orcid else f"Provider ID linked ({label})"
    completeness = (
        f"{label} profile (global; completeness unverified)"
        if oa_id or prov == "semantic_scholar"
        else "Unavailable"
    )
    return (
        [
            entry["key"],
            _unescape_display(resolved_obs.get("name") or entry["name"]),
            orcid,
            confidence,
            completeness,
            ELIGIBLE_GLOBAL_LABEL,
        ],
        {"resolved": True},
        {},
    )


def _compact_paper_row(
    paper: dict[str, Any],
    author_names: str,
    author_ids: str,
    venue_id: str | None,
    run: dict[str, Any],
) -> tuple[list[Any], dict[str, Any], dict[int, str]]:
    venue_details = paper.get("venue_details") or {}
    preprint = (
        is_preprint_venue(venue_details)
        or str(paper.get("published_vs_preprint") or "").casefold() == "preprint"
    )
    cat_label = format_venue_category(venue_details, paper)
    raw_year = paper.get("year")
    if isinstance(raw_year, int) and not isinstance(raw_year, bool):
        year_val: int | None = raw_year
    elif str(raw_year or "")[:MIN_YEAR_DIGITS].isdigit():
        year_val = int(str(raw_year)[:MIN_YEAR_DIGITS])
    else:
        year_val = None
    first_pub_raw = _select_first_pub(paper, year_val if year_val is not None else "")
    first_pub = first_pub_raw[:ISO_DATE_LEN] if first_pub_raw else (str(year_val) if year_val is not None else None)
    uncalibrated_type = str(paper.get("publication_type") or "").casefold() in UNCALIBRATED_WORK_TYPES
    snap_raw = str(paper.get("retrieved_at") or run.get("retrieved_at") or "").strip()
    snapshot_date = snap_raw[:ISO_DATE_LEN] if snap_raw else None
    has_affs = any(
        isinstance(a, dict) and (a.get("institutions") or [])
        for a in (paper.get("authors") or [])
    ) or bool(paper.get("institutions_distinct_count"))
    doi = str(paper.get("doi") or "").strip().removeprefix("https://doi.org/") or None
    ids = paper.get("identifiers") or {}
    provider_url = _safe_http_url(ids.get("openalex_id") or paper.get("url"))
    oa_url = _safe_http_url(paper.get("oa_url") or paper.get("pdf_url"))
    pmid = str(ids.get("pubmed_id") or ids.get("pmid") or "").strip()
    links: dict[int, str] = {}
    if doi:
        links[12] = f"https://doi.org/{doi}"
    if provider_url:
        links[13] = provider_url
    if oa_url:
        links[14] = oa_url
    venue_name = _unescape_display(paper.get("venue")) or None
    identity = [
        str(paper.get("paper_id") or ""),
        _unescape_display(paper.get("title")),
        _unescape_display(author_names),
        author_ids,
        venue_name,
        cat_label,
        venue_id,
        year_val,
        first_pub,
        snapshot_date,
        "Indexed" if has_affs else None,
        doi,
        provider_url,
        oa_url,
        _date_precision(first_pub_raw or (str(year_val) if year_val is not None else "")),
    ]
    return identity, {"preprint": preprint, "has_pmid": bool(pmid), "uncalibrated_work_type": uncalibrated_type}, links


def build_compact_workbook(run: dict[str, Any]) -> BytesIO:
    """Export the core 30-metric compact 3-sheet workbook matching bibliometric30.v1."""
    book = Workbook()
    default = book.active
    if default is not None:
        book.remove(default)
    sheets = {name: _init_sheet(book, name) for name in ("AUTHORS", "PUBLICATIONS", "PAPERS")}
    papers = distinct_standard_papers(run.get("papers") or [])
    observations: dict[str, dict[str, Any]] = {}
    for row in run.get("author_observations") or []:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        bare_id = (
            str(row["id"])
            .rsplit("/", 1)[-1]
            .strip()
            .removeprefix("s2:")
            .removeprefix("orcid:")
        )
        prov = str(row.get("provider") or "").strip().lower()
        if prov == "semantic_scholar":
            observations[f"s2:{bare_id}"] = row
        elif prov == "orcid":
            observations[f"orcid:{bare_id}"] = row
        else:
            observations[bare_id] = row

    authors = collect_authors(papers, observations)
    venues: dict[str, tuple[str, dict[str, Any], list[dict[str, Any]]]] = {}
    for paper in papers:
        vid = venue_key(paper)
        if not vid:
            continue
        details = paper.get("venue_details") or {}
        prior = venues.get(vid)
        if prior is None:
            venues[vid] = (str(paper.get("venue") or ""), details, [paper])
        else:
            prior[2].append(paper)
            if sum(v is not None for v in publication_metrics(details).values()) > sum(
                v is not None for v in publication_metrics(prior[1]).values()
            ):
                venues[vid] = (str(paper.get("venue") or ""), details, prior[2])

    for entry in authors.values():
        identity, ctx, comments = _compact_author_row(entry)
        obs = entry.get("obs") if ctx.get("resolved") else None
        _append_row(sheets["AUTHORS"], identity, author_metrics(obs, run), ctx, {}, comments)

    for vid, (name, details, venue_papers) in venues.items():
        preprint = is_preprint_venue(details) or (
            bool(venue_papers)
            and str(venue_papers[0].get("published_vs_preprint") or "").casefold() == "preprint"
        )
        cat_label = format_venue_category(details, venue_papers[0] if venue_papers else None)
        is_conference = cat_label == "Conference"
        if preprint:
            scope = "Not applicable (preprint repository)"
        elif is_conference:
            scope = "Conference-series OpenAlex indicator (global series; not edition- or topic-specific)"
        else:
            scope = "Whole-source OpenAlex indicator (not topic-specific)"
        _append_row(
            sheets["PUBLICATIONS"],
            [vid, _unescape_display(name), cat_label, scope],
            publication_metrics(details),
            {"preprint": preprint, "conference": is_conference},
            {},
        )

    for paper in papers:
        valid_pairs = [
            (author_key(paper, idx), str(author.get("name") or ""))
            for idx, author in enumerate(paper.get("authors") or [])
            if isinstance(author, dict) and _valid_author_name(author)
        ]
        author_names = "; ".join(name for _key, name in valid_pairs)
        author_ids = "; ".join(dict.fromkeys(key for key, _name in valid_pairs))
        identity, ctx, links = _compact_paper_row(paper, author_names, author_ids, venue_key(paper), run)
        _append_row(sheets["PAPERS"], identity, paper_metrics(paper, run), ctx, links)

    for sheet in sheets.values():
        sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    book.active = 0
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
