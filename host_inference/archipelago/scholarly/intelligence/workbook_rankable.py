"""Create the gold-standard 3-sheet research workbook (AUTHORS, PUBLICATIONS, PAPERS)."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .bibliometric_schema import SHEET_METRICS
from .bibliometric_values import author_metrics, paper_metrics, publication_metrics
from .graph import author_key, venue_key
from .metric_registry import METRIC_SPECS
from .standard_validation import distinct_standard_papers
from .workbook_rankable_rows import (
    IDENTITY_COLUMNS,
    PRIMARY_HIGHLIGHT_METRICS,
    STATUS_TOKENS,
    build_author_identity,
    build_paper_identity,
    build_publication_identity,
    collect_authors,
    resolve_metric_cell,
)
from .workbook_standard import _valid_author_name

__all__ = ["IDENTITY_COLUMNS", "build_rankable_workbook"]

FONT_FAMILY = "Helvetica Neue"
HEADER_FILL = PatternFill("solid", fgColor="233B50")
HEADER_HIGHLIGHT_FILL = PatternFill("solid", fgColor="0E5E5E")
HEADER_FONT = Font(name=FONT_FAMILY, size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name=FONT_FAMILY, size=10, color="1A1A1A")
HIGHLIGHT_VALUE_FONT = Font(name=FONT_FAMILY, size=10, bold=True, color="0A3D3D")
STATUS_FONT = Font(name=FONT_FAMILY, size=9, color="7A4E1D")
ALT_FILL = PatternFill("solid", fgColor="F3F7F8")
HIGHLIGHT_FILL_EVEN = PatternFill("solid", fgColor="D9F1EC")
HIGHLIGHT_FILL_ODD = PatternFill("solid", fgColor="E5F6F3")
RULE = Side(style="hair", color="DCE5E8")
ROW_BORDER = Border(bottom=RULE)
HEADER_ROW_HEIGHT = 42
DATA_ROW_HEIGHT = 21
COL_WIDTH_ID = 22
COL_WIDTH_NAME = 28
COL_WIDTH_METRIC = 20
MAX_TEXT = 32000
HEADER_COMMENT_AUTHOR = "Archipelago 83-metric schema"
PROVENANCE_COMMENT_AUTHOR = "Archipelago provenance"


def _safe_text(value: Any) -> Any:
    """Keep untrusted provider names from becoming spreadsheet formulas."""
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)[:MAX_TEXT]
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) or text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _init_sheet(book: Workbook, name: str) -> Any:
    sheet = book.create_sheet(name)
    id_cols = IDENTITY_COLUMNS[name]
    metric_cols = SHEET_METRICS[name]
    headers = (*id_cols, *metric_cols)
    highlights = PRIMARY_HIGHLIGHT_METRICS[name]
    sheet.append(headers)
    sheet.freeze_panes = "C2"
    sheet.sheet_view.showGridLines = False
    sheet.row_dimensions[1].height = HEADER_ROW_HEIGHT
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
    for index, cell in enumerate(sheet[1], 1):
        is_metric = index > len(id_cols)
        header_name = str(cell.value or "")
        cell.fill = HEADER_HIGHLIGHT_FILL if is_metric and header_name in highlights else HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        if index == 2:
            width = COL_WIDTH_NAME
        elif is_metric:
            width = COL_WIDTH_METRIC
        else:
            width = COL_WIDTH_ID
        sheet.column_dimensions[get_column_letter(index)].width = width
        if is_metric:
            spec = METRIC_SPECS[name][header_name]
            cell.comment = Comment(
                f"Provider: {spec.primary_source}\n"
                f"Formula: {spec.formula}\n"
                f"Unit: {spec.unit}\n"
                f"Applicability: {spec.applicability}",
                HEADER_COMMENT_AUTHOR,
            )
    return sheet


def _append_row(
    sheet: Any,
    identity: list[Any],
    metrics: dict[str, Any],
    context: dict[str, Any],
    links: dict[int, str],
) -> None:
    name = sheet.title
    id_len = len(IDENTITY_COLUMNS[name])
    metric_names = SHEET_METRICS[name]
    highlights = PRIMARY_HIGHLIGHT_METRICS[name]
    resolved_metrics = [
        resolve_metric_cell(name, metric_name, metrics.get(metric_name), context)
        for metric_name in metric_names
    ]
    sheet.append(
        [
            *(_safe_text(value) for value in identity),
            *(val for val, _reason in resolved_metrics),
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
            continue

        metric_offset = col_idx - id_len - 1
        metric_name = metric_names[metric_offset]
        val, reason = resolved_metrics[metric_offset]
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
            cell.font = STATUS_FONT if isinstance(val, str) and val in STATUS_TOKENS else BODY_FONT
            if is_even:
                cell.fill = ALT_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if reason:
                cell.comment = Comment(reason, PROVENANCE_COMMENT_AUTHOR)


def build_rankable_workbook(run: dict[str, Any]) -> BytesIO:
    """Export one row per verified author, venue, and canonical paper in gold 3-sheet format."""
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
        venue_id = venue_key(paper)
        if venue_id:
            details = paper.get("venue_details") or {}
            prior = venues.get(venue_id)
            if prior is None:
                venues[venue_id] = (str(paper.get("venue") or ""), details, [paper])
            else:
                prior[2].append(paper)
                if sum(v is not None for v in publication_metrics(details).values()) > sum(
                    v is not None for v in publication_metrics(prior[1]).values()
                ):
                    venues[venue_id] = (str(paper.get("venue") or ""), details, prior[2])

    for entry in authors.values():
        identity, ctx, profile_url = build_author_identity(entry)
        obs = entry.get("obs") if ctx.get("resolved") else None
        links = {9: profile_url} if profile_url else {}
        _append_row(sheets["AUTHORS"], identity, author_metrics(obs, run), ctx, links)

    for venue_id, (name, details, venue_papers) in venues.items():
        identity, ctx, website = build_publication_identity(venue_id, name, details, venue_papers)
        links = {7: website} if website else {}
        _append_row(sheets["PUBLICATIONS"], identity, publication_metrics(details), ctx, links)

    for paper in papers:
        valid_pairs = [
            (author_key(paper, idx), str(author.get("name") or ""))
            for idx, author in enumerate(paper.get("authors") or [])
            if isinstance(author, dict) and _valid_author_name(author)
        ]
        author_names = "; ".join(name for _key, name in valid_pairs)
        author_ids = "; ".join(dict.fromkeys(key for key, _name in valid_pairs))
        venue_id = venue_key(paper)
        identity, ctx, links = build_paper_identity(paper, author_names, author_ids, venue_id, run)
        _append_row(sheets["PAPERS"], identity, paper_metrics(paper, run), ctx, links)

    for sheet in sheets.values():
        sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    book.active = 0
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
