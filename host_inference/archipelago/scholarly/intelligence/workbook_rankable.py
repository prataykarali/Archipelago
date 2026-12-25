"""Create the three-sheet research workbook with 83 stable metric columns."""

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
from .metric_registry import METRIC_SPECS, REGISTRY
from .standard_validation import distinct_standard_papers
from .workbook_standard import _valid_author_name

IDENTITY_COLUMNS = {
    "AUTHORS": ("Author ID", "Author Name"),
    "PUBLICATIONS": ("Venue ID", "Venue Name"),
    "PAPERS": (
        "Paper ID", "Paper Title", "Authors", "Author IDs", "Venue", "Venue ID",
        "Year", "DOI", "Paper Link",
    ),
}
HEADER_FILL = PatternFill("solid", fgColor="233B50")
HEADER_FONT = Font(name="Helvetica Neue", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Helvetica Neue", size=10, color="1A1A1A")
ALT_FILL = PatternFill("solid", fgColor="F3F7F8")
ACCENT_FILL = PatternFill("solid", fgColor="DCEFEA")
RULE = Side(style="hair", color="DCE5E8")
MAX_TEXT = 32000


def _safe_text(value: Any) -> str:
    """Keep untrusted provider names from becoming spreadsheet formulas."""
    text = str(value or "")[:MAX_TEXT]
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def _observation(
    observations: dict[str, dict[str, Any]], paper: dict[str, Any], index: int
) -> dict[str, Any] | None:
    metadata = paper.get("source_metadata") or {}
    ids = metadata.get("author_openalex_ids") or []
    author_id = ids[index] if index < len(ids) else None
    if author_id:
        return observations.get(str(author_id).rsplit("/", 1)[-1])
    return None


def _metric_row(metrics: dict[str, Any], sheet_name: str) -> list[int | float | str]:
    return [metrics[name] if metrics.get(name) is not None else REGISTRY[sheet_name][name][2]
            for name in SHEET_METRICS[sheet_name]]


def _init_sheet(book: Workbook, name: str) -> Any:
    sheet = book.create_sheet(name)
    headers = (*IDENTITY_COLUMNS[name], *SHEET_METRICS[name])
    sheet.append(headers)
    sheet.freeze_panes = f"{get_column_letter(len(IDENTITY_COLUMNS[name]) + 1)}2"
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.tabColor = {"AUTHORS": "598989", "PUBLICATIONS": "598989", "PAPERS": "166B65"}[name]
    sheet.row_dimensions[1].height = 46
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_options.horizontalCentered = True
    sheet.print_title_rows = "1:1"
    for index, cell in enumerate(sheet[1], 1):
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        paper_widths = {2: 52, 3: 40, 5: 34, 8: 28, 9: 52}
        sheet.column_dimensions[get_column_letter(index)].width = (
            paper_widths.get(index, 24)
            if name == "PAPERS" and index <= len(IDENTITY_COLUMNS[name])
            else 24 if index <= len(IDENTITY_COLUMNS[name]) else 27
        )
    return sheet


def _append(sheet: Any, identity: list[str | None], metrics: dict[str, Any]) -> None:
    name = sheet.title
    sheet.append(
        [
            *(_safe_text(value) if value is not None else None for value in identity),
            *_metric_row(metrics, name),
        ]
    )
    row = sheet.max_row
    sheet.row_dimensions[row].height = 20
    for cell in sheet[row]:
        cell.font = BODY_FONT
        if row % 2 == 0:
            cell.fill = ALT_FILL
        cell.border = Border(bottom=RULE)
        cell.alignment = Alignment(
            horizontal="left" if cell.column <= len(IDENTITY_COLUMNS[name]) else "right",
            vertical="center",
        )
        if cell.column > len(IDENTITY_COLUMNS[name]):
            metric = SHEET_METRICS[name][cell.column - len(IDENTITY_COLUMNS[name]) - 1]
            spec = METRIC_SPECS[name][metric]
            status_label = (
                "NUMERIC OBSERVATION/DERIVATION"
                if isinstance(cell.value, (int, float))
                else str(cell.value)
            )
            cell.comment = Comment(
                f"Provider: {spec.primary_source}\n"
                f"Formula: {spec.formula}\n"
                f"Unit: {spec.unit}\n"
                f"Completeness: {spec.required_inventory_completeness}\n"
                f"Licensing: {spec.licensing_restrictions}\n"
                f"Status: {status_label}",
                "Archipelago provenance",
            )
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.00" if isinstance(cell.value, float) else "#,##0"
            else:
                sheet.row_dimensions[row].height = 31
                cell.font = Font(name="Helvetica Neue", size=9, color="657786")
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _overview(book: Workbook, run: dict[str, Any], counts: dict[str, int]) -> None:
    sheet = book.create_sheet("OVERVIEW", 0)
    sheet.sheet_properties.tabColor = "166B65"
    sheet.sheet_view.showGridLines = False
    sheet.column_dimensions["A"].width = 4
    sheet.column_dimensions["B"].width = 28
    sheet.column_dimensions["C"].width = 24
    sheet.column_dimensions["D"].width = 20
    sheet.column_dimensions["E"].width = 23
    sheet.column_dimensions["F"].width = 4
    sheet.merge_cells("B2:E3")
    title = sheet["B2"]
    title.value = "RESEARCH / BIBLIOMETRICS"
    title.fill = HEADER_FILL
    title.font = Font(name="Helvetica Neue", size=19, bold=True, color="FFFFFF")
    title.alignment = Alignment(vertical="center", indent=1)
    sheet.row_dimensions[2].height = 25
    sheet.row_dimensions[3].height = 22
    sheet.merge_cells("B5:E5")
    sheet["B5"] = _safe_text((run.get("options") or {}).get("topic") or "Research export")
    sheet["B5"].font = Font(name="Helvetica Neue", size=17, bold=True, color="166B65")
    sheet.row_dimensions[5].height = 30
    labels = [
        (7, "Retrieved (UTC)", run.get("retrieved_at") or "Unknown"),
        (8, "Papers", counts["PAPERS"]),
        (9, "Authors", counts["AUTHORS"]),
        (10, "Publication venues", counts["PUBLICATIONS"]),
        (11, "Metric columns", sum(map(len, SHEET_METRICS.values()))),
        (12, "Export schema", run.get("export_format_version") or "bibliometric83.v1"),
    ]
    for row, label, value in labels:
        sheet.cell(row, 2, label)
        sheet.cell(row, 3, _safe_text(value) if isinstance(value, str) else value)
        for cell in sheet[row][1:5]:
            cell.fill = ALT_FILL if row % 2 == 0 else PatternFill("solid", fgColor="FFFFFF")
            cell.border = Border(bottom=RULE)
            cell.font = Font(name="Helvetica Neue", size=10, bold=cell.column == 2, color="233B50")
        sheet.row_dimensions[row].height = 25
    sheet.merge_cells("B15:E15")
    sheet["B15"] = "HOW TO READ THIS FILE"
    sheet["B15"].fill = ACCENT_FILL
    sheet["B15"].font = Font(name="Helvetica Neue", size=11, bold=True, color="166B65")
    notes = [
        "PAPERS, AUTHORS and PUBLICATIONS have one row per distinct identity.",
        "Each metric is a separate observed field; empty cells mean unavailable data.",
        "Zero is an observed value. It is not interchangeable with an empty cell.",
        "SOURCES records provider status at the time this search was run.",
        "Use the filters in the data sheets to explore individual records.",
    ]
    for row, note in enumerate(notes, 17):
        sheet.merge_cells(start_row=row, start_column=2, end_row=row, end_column=5)
        cell = sheet.cell(row, 2, note)
        cell.font = BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.row_dimensions[row].height = 25
    sheet.freeze_panes = "B7"
    sheet.print_area = "B2:E22"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1


def _sources(book: Workbook, run: dict[str, Any]) -> None:
    sheet = book.create_sheet("SOURCES")
    sheet.sheet_properties.tabColor = "7B8F9B"
    sheet.sheet_view.showGridLines = False
    headers = ("Provider", "Status", "Records found", "Pages fetched", "Requested (UTC)", "HTTP", "Note")
    sheet.append(headers)
    sheet.row_dimensions[1].height = 32
    for index, cell in enumerate(sheet[1], 1):
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.column_dimensions[get_column_letter(index)].width = (24, 22, 18, 18, 32, 12, 48)[index - 1]
    for source in run.get("sources") or []:
        if not isinstance(source, dict):
            continue
        sheet.append([
            _safe_text(source.get("source")),
            _safe_text(source.get("status")),
            source.get("record_count"),
            source.get("pages_fetched"),
            _safe_text(source.get("requested_at")),
            source.get("http_status"),
            _safe_text(source.get("error")),
        ])
        row = sheet.max_row
        sheet.row_dimensions[row].height = 22
        for cell in sheet[row]:
            cell.font = BODY_FONT
            cell.border = Border(bottom=RULE)
            if row % 2 == 0:
                cell.fill = ALT_FILL
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = f"A1:G{sheet.max_row}"
    sheet.print_title_rows = "1:1"


def build_rankable_workbook(run: dict[str, Any]) -> BytesIO:
    """Export one row per verified identity, venue and canonical work."""
    book = Workbook()
    default = book.active
    if default is not None:
        book.remove(default)
    sheets = {name: _init_sheet(book, name) for name in SHEET_METRICS}
    papers = distinct_standard_papers(run.get("papers") or [])
    observations = {
        str(row.get("id")): row
        for row in run.get("author_observations") or []
        if isinstance(row, dict) and row.get("id")
    }
    authors: dict[str, tuple[str, dict[str, Any] | None]] = {}
    venues: dict[str, tuple[str, dict[str, Any]]] = {}
    for paper in papers:
        author_ids: list[str] = []
        for index, author in enumerate(paper.get("authors") or []):
            if not isinstance(author, dict) or not _valid_author_name(author):
                continue
            key = author_key(paper, index)
            author_ids.append(key)
            observation = _observation(observations, paper, index)
            previous = authors.get(key)
            if previous is None or (previous[1] is None and observation is not None):
                authors[key] = (str(author.get("name") or ""), observation)
        venue_id = venue_key(paper)
        if venue_id:
            details = paper.get("venue_details") or {}
            prior = venues.get(venue_id)
            if prior is None or sum(
                value is not None for value in publication_metrics(details).values()
            ) > sum(value is not None for value in publication_metrics(prior[1]).values()):
                venues[venue_id] = (str(paper.get("venue") or ""), details)
        _append(
            sheets["PAPERS"],
            [
                str(paper.get("paper_id") or ""),
                str(paper.get("title") or ""),
                "; ".join(
                    author.get("name") or ""
                    for author in paper.get("authors") or []
                    if isinstance(author, dict) and _valid_author_name(author)
                ),
                "; ".join(dict.fromkeys(author_ids)),
                str(paper.get("venue") or ""),
                venue_id,
                str(paper.get("year") or ""),
                str(paper.get("doi") or ""),
                str(paper.get("url") or paper.get("oa_url") or ""),
            ],
            paper_metrics(paper, run),
        )
    for key, (name, observation) in authors.items():
        _append(sheets["AUTHORS"], [key, name], author_metrics(observation, run))
    for key, (name, details) in venues.items():
        _append(sheets["PUBLICATIONS"], [key, name], publication_metrics(details))
    for sheet in sheets.values():
        sheet.auto_filter.ref = f"A1:{get_column_letter(sheet.max_column)}{sheet.max_row}"
    book.active = 0
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
