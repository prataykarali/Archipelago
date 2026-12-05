"""Styling constants and helper functions for workbook_standard.py."""

from __future__ import annotations

from datetime import date
import math
import re
from typing import Any

from openpyxl.styles import (  # type: ignore[import-untyped]
    Alignment,
    Border,
    Font,
    PatternFill,
    Side,
)
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]

MAX_CELL_CHARS = 32000
HEADER_ROW_HEIGHT = 26
MIN_ROW_HEIGHT = 20
LINE_HEIGHT_PT = 14.5
ROW_PADDING_PT = 6
MAX_WRAP_LINES = 12
MIN_WRAP_COL_WIDTH = 12
WRAP_WIDTH_PADDING = 2
YEAR_PREFIX_LEN = 4
SHORT_DATE_LEN = 10
START_LABEL_WIDTH = 30
START_VALUE_WIDTH = 80
START_TITLE_HEIGHT = 28
DEFAULT_SORT_PRIORITY = 99
TOP_TOPIC_LIMIT = 3
TITLE_FONT_SIZE = 15
SUBTITLE_FONT_SIZE = 11
BODY_FONT_SIZE = 10

COL_W_WIDE_TEXT = 46
COL_W_TITLE = 44
COL_W_VENUE_NAME = 38
COL_W_AFFIL = 36
COL_W_AUTHOR = 30
COL_W_SUBJECT = 28
COL_W_BENCH = 27
COL_W_METHOD = 26
COL_W_EXP = 25
COL_W_CATEGORY = 24
COL_W_PCT = 23
COL_W_SRC = 22
COL_W_RECENT = 21
COL_W_AVG = 20
COL_W_TYPE = 18
COL_W_REF = 17
COL_W_LINK = 16
COL_W_CIT = 15
COL_W_DATE = 14
COL_W_M_QUOT = 13
COL_W_I10 = 12
COL_W_H_IDX = 11
COL_W_YEAR = 10

FONT_FAMILY = "Calibri"
HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(name=FONT_FAMILY, size=SUBTITLE_FONT_SIZE, bold=True, color="FFFFFF")
TITLE_FONT = Font(name=FONT_FAMILY, size=TITLE_FONT_SIZE, bold=True, color="1F4E78")
SUBTITLE_FONT = Font(name=FONT_FAMILY, size=SUBTITLE_FONT_SIZE, bold=True, color="1F4E78")
BODY_FONT = Font(name=FONT_FAMILY, size=BODY_FONT_SIZE, color="1A1A1A")
LINK_FONT = Font(name=FONT_FAMILY, size=BODY_FONT_SIZE, color="0563C1", underline="single")
ZEBRA_FILL = PatternFill("solid", fgColor="F7F9FC")
THIN_BORDER = Border(
    left=Side(style="thin", color="D9E1F2"),
    right=Side(style="thin", color="D9E1F2"),
    top=Side(style="thin", color="D9E1F2"),
    bottom=Side(style="thin", color="D9E1F2"),
)

PROVIDER_LABELS: dict[str, str] = {
    "openalex": "OpenAlex",
    "crossref": "Crossref",
    "semantic_scholar": "Semantic Scholar",
    "openaire": "OpenAIRE",
    "datacite": "DataCite",
    "arxiv": "arXiv",
    "opencitations": "OpenCitations",
    "orcid": "ORCID",
    "dblp": "DBLP",
    "europe_pmc": "Europe PMC",
    "pubmed": "PubMed",
}
PAPER_TYPE_LABELS: dict[str, str] = {
    "article": "Journal article",
    "journal-article": "Journal article",
    "proceedings-article": "Conference paper",
    "posted-content": "Preprint",
    "preprint": "Preprint",
    "report": "Report",
    "dissertation": "Dissertation",
    "review": "Review article",
    "peer-review": "Peer review",
    "dataset": "Dataset",
    "software": "Software",
    "book-chapter": "Book chapter",
    "publication": "Publication",
}
VENUE_CATEGORY_LABELS: dict[str, str] = {
    "peer_reviewed_journal": "Peer-reviewed journal",
    "peer_reviewed_conference": "Peer-reviewed conference",
    "workshop": "Workshop",
    "preprint_repository": "Preprint repository",
    "institutional_listing": "Institutional listing",
    "unknown": "Unverified",
}
_PLACEHOLDER_TOKENS = frozenset(
    {
        "none",
        "null",
        "n/a",
        "na",
        "unknown",
        "not_available",
        "provider_unavailable",
        "license_restricted",
        "identity_review_required",
        "unavailable",
    }
)
_ORGANIZATION_AUTHOR_TERMS = frozenset(
    {"association", "conference", "journal", "proceedings", "publisher", "university"}
)
_YEAR_IN_NAME = re.compile(r"\b(?:19|20)\d{2}\b")


def safe_standard_cell(value: Any) -> Any:
    """Prevent spreadsheet formula execution from untrusted metadata."""
    if value is None or isinstance(value, (int, float, bool, date)):
        return value
    text = str(value)[:MAX_CELL_CHARS]
    if text.strip().casefold() in _PLACEHOLDER_TOKENS:
        return None
    stripped = text.lstrip(" \t\r\n")
    if text.startswith(("=", "+", "-", "@", "\t", "\r")) or stripped.startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + text
    return text


def clean_list_field(items: Any) -> str | None:
    """Join list items excluding missing-data placeholders."""
    if not isinstance(items, (list, tuple)):
        return None
    cleaned: list[str] = []
    for item in items:
        value = item.get("name") if isinstance(item, dict) else item
        if value and str(value).strip().casefold() not in _PLACEHOLDER_TOKENS:
            cleaned.append(str(value).strip())
    return ", ".join(dict.fromkeys(cleaned)) or None


def valid_author_name(author: Any) -> bool:
    """Exclude obvious provider venue strings mistaken for personal authors."""
    if not isinstance(author, dict):
        return False
    name = str(author.get("name") or "").strip()
    words = set(re.findall(r"[a-z]+", name.casefold()))
    return bool(name) and not (
        _YEAR_IN_NAME.search(name) and bool(words.intersection(_ORGANIZATION_AUTHOR_TERMS))
    )


def provider_label(raw: str | None) -> str | None:
    """Return display label for a provider key."""
    if not raw:
        return None
    low = str(raw).strip().casefold()
    if low in ("paper metadata", "provider", "unknown", "n/a"):
        return None
    return PROVIDER_LABELS.get(low, str(raw).strip())


def clean_human_type(raw: str | None) -> str | None:
    """Return human-readable paper type label."""
    if not raw:
        return None
    low = str(raw).strip().casefold()
    return PAPER_TYPE_LABELS.get(low, str(raw).replace("-", " ").replace("_", " ").capitalize())


def init_data_sheet(sheet: Any, headers: list[str], widths: list[int]) -> None:
    """Write formatted header row and column widths."""
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    sheet.views.sheetView[0].showGridLines = True
    for col_idx, cell in enumerate(sheet[1], 1):
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
        sheet.column_dimensions[get_column_letter(col_idx)].width = widths[col_idx - 1]
    sheet.row_dimensions[1].height = HEADER_ROW_HEIGHT


def style_data_sheet(
    sheet: Any,
    headers: list[str],
    widths: list[int],
    wrap_cols: set[int],
    int_cols: dict[int, str],
) -> None:
    """Style data rows with zebra fill, numeric formats, and wrapped heights."""
    sheet.auto_filter.ref = f"A1:{sheet.cell(1, len(headers)).coordinate}"
    for row_idx in range(2, sheet.max_row + 1):
        max_lines = 1
        fill = ZEBRA_FILL if row_idx % 2 == 1 else PatternFill(fill_type=None)
        for col_idx in range(1, len(headers) + 1):
            cell = sheet.cell(row_idx, col_idx)
            if not cell.hyperlink:
                cell.font = BODY_FONT
            if fill.fill_type:
                cell.fill = fill
            cell.border = THIN_BORDER
            is_wrap = col_idx in wrap_cols
            horiz = "right" if col_idx in int_cols else "left"
            cell.alignment = Alignment(horizontal=horiz, vertical="top", wrap_text=is_wrap)
            if col_idx in int_cols and isinstance(cell.value, (int, float)):
                cell.number_format = int_cols[col_idx]
            if is_wrap and isinstance(cell.value, str) and cell.value:
                col_w = max(MIN_WRAP_COL_WIDTH, widths[col_idx - 1] - WRAP_WIDTH_PADDING)
                lines = sum(
                    max(1, math.ceil(len(part) / col_w)) for part in cell.value.splitlines() or [""]
                )
                max_lines = max(max_lines, min(lines, MAX_WRAP_LINES))
        sheet.row_dimensions[row_idx].height = max(
            MIN_ROW_HEIGHT, max_lines * LINE_HEIGHT_PT + ROW_PADDING_PT
        )


def set_link(cell: Any, url: str | None, display_text: str | None = None) -> None:
    """Attach a clickable HTTP/HTTPS hyperlink to a cell."""
    if not url or not isinstance(url, str) or not url.startswith(("https://", "http://")):
        return
    if display_text is not None:
        cell.value = safe_standard_cell(display_text)
    cell.hyperlink = url
    cell.font = LINK_FONT
