"""Formula-safe cell sanitization, 13-status typing, and openpyxl styling helpers."""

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

from archipelago.scholarly.contracts.field_status import (
    ZERO_ALLOWED_STATUSES,
    FieldStatus,
    is_missing_placeholder,
    normalize_legacy_status,
    sanitize_field_value,
)

from .workbook_schema import (
    DATE_COLUMN_NAMES,
    DATE_FORMAT,
    DEFAULT_COL_WIDTH,
    EXTRA_WIDE_COL_WIDTH,
    FLOAT_COLUMN_FORMATS,
    HEADER_ROW_HEIGHT,
    INT_COLUMN_FORMATS,
    LINE_HEIGHT_PT,
    LINK_COLUMN_NAMES,
    MAX_CELL_CHARS,
    MAX_COL_WIDTH,
    MAX_WRAP_LINES,
    MIN_COL_WIDTH,
    MIN_ROW_HEIGHT,
    MIN_WRAP_COL_WIDTH,
    ROW_PADDING_PT,
    URL_PREFIXES,
    WIDE_COL_WIDTH,
    WIDE_COLUMN_NAMES,
    WRAP_COLUMN_NAMES,
    WRAP_WIDTH_PADDING,
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_STRIPPED_FORMULA_PREFIXES = ("=", "+", "-", "@")
_ORGANIZATION_AUTHOR_TERMS = frozenset(
    {"association", "conference", "journal", "proceedings", "publisher", "university"}
)
_YEAR_IN_NAME = re.compile(r"\b(?:19|20)\d{2}\b")
_ISO_DATE_PREFIX_LEN = 10
_HEADER_WIDTH_PADDING = 4
_UNSET: Any = object()
_AVAILABLE_LEGACY_TOKENS = frozenset(
    {"available", "live", "complete", "completed", "verified_record"}
)

FONT_FAMILY = "Calibri"
HEADER_FILL = PatternFill("solid", fgColor="17365D")
HEADER_FONT = Font(name=FONT_FAMILY, size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name=FONT_FAMILY, size=10, color="1A1A1A")
LINK_FONT = Font(name=FONT_FAMILY, size=10, color="0563C1", underline="single")
ZEBRA_FILL = PatternFill("solid", fgColor="F7F9FC")
THIN_BORDER = Border(
    left=Side(style="thin", color="D9E1F2"),
    right=Side(style="thin", color="D9E1F2"),
    top=Side(style="thin", color="D9E1F2"),
    bottom=Side(style="thin", color="D9E1F2"),
)


def safe_cell(value: Any) -> Any:
    """Prevent spreadsheet formula execution from untrusted metadata."""
    if value is None or isinstance(value, (bool, int, date)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    text = str(value)[:MAX_CELL_CHARS]
    stripped = text.lstrip(" \t\r\n")
    if text.startswith(_FORMULA_PREFIXES) or stripped.startswith(_STRIPPED_FORMULA_PREFIXES):
        return "'" + text
    return text


def valid_author_name(author: Any) -> bool:
    """Exclude obvious provider venue strings mistaken for personal authors."""
    if not isinstance(author, dict):
        return False
    name = str(author.get("name") or "").strip()
    words = set(re.findall(r"[a-z]+", name.casefold()))
    return bool(name) and not (
        _YEAR_IN_NAME.search(name) and bool(words.intersection(_ORGANIZATION_AUTHOR_TERMS))
    )


def parse_date_cell(value: Any) -> date | str | None:
    """Convert ISO date strings into datetime.date cells when valid."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    try:
        return date.fromisoformat(raw[:_ISO_DATE_PREFIX_LEN])
    except ValueError:
        return None if is_missing_placeholder(raw) else raw


def clean_str(value: Any) -> str | None:
    """Return stripped text or None when value is a missing-data placeholder."""
    if value is None or is_missing_placeholder(value):
        return None
    text = str(value).strip()
    return text or None


def safe_int(value: Any) -> int | None:
    """Return int (excluding bool) or None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return int(value)
    return None


def finite_float(value: Any) -> float | None:
    """Return finite float (excluding bool) or None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) else None
    return None


def resolve_status(
    raw_status: Any,
    *,
    value: Any = _UNSET,
    default: FieldStatus = FieldStatus.NOT_REPORTED,
    has_verified_evidence: bool = False,
) -> FieldStatus:
    """Resolve dict, legacy string, or FieldStatus into a canonical 13-status code."""
    candidate = raw_status
    if isinstance(candidate, dict):
        candidate = (
            candidate.get("status")
            if candidate.get("status") is not None
            else candidate.get("field_status")
        )
    if isinstance(candidate, str) and candidate.strip().casefold() in _AVAILABLE_LEGACY_TOKENS:
        candidate = FieldStatus.VERIFIED
    if value is _UNSET:
        return normalize_legacy_status(
            candidate,
            has_verified_evidence=has_verified_evidence,
            default=default,
        )
    return normalize_legacy_status(
        candidate,
        value=value,
        has_verified_evidence=has_verified_evidence,
        default=default,
    )


def status_value(
    value: Any,
    raw_status: Any = None,
    *,
    default_status: FieldStatus = FieldStatus.NOT_REPORTED,
    has_verified_evidence: bool = False,
) -> tuple[Any, str]:
    """Resolve a value + explicit FieldStatus pair honoring the 13-status zero rule."""
    resolved = resolve_status(
        raw_status,
        value=value,
        has_verified_evidence=has_verified_evidence,
        default=default_status,
    )
    sanitized = sanitize_field_value(value, resolved)
    if (
        not isinstance(sanitized, bool)
        and isinstance(sanitized, (int, float))
        and sanitized == 0
        and resolved not in ZERO_ALLOWED_STATUSES
    ):
        sanitized = None
    return sanitized, resolved.value


def clean_join(items: Any, *, sep: str = "; ") -> str | None:
    """Join list/dict items into a deduplicated string without placeholders."""
    if not isinstance(items, (list, tuple, set)):
        return clean_str(items)
    parts: list[str] = []
    for item in items:
        raw = (
            item.get("name") or item.get("display_name") or item.get("value")
            if isinstance(item, dict)
            else item
        )
        cleaned = clean_str(raw)
        if cleaned and cleaned not in parts:
            parts.append(cleaned)
    return sep.join(parts) or None


def init_relational_sheet(sheet: Any, headers: list[str]) -> list[int]:
    """Write header row, freeze panes, enable auto-filter, and set column widths."""
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    sheet.views.sheetView[0].showGridLines = True
    widths: list[int] = []
    for col_idx, cell in enumerate(sheet[1], 1):
        header = str(cell.value or "")
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
        base_width = (
            EXTRA_WIDE_COL_WIDTH
            if header in WIDE_COLUMN_NAMES
            else (WIDE_COL_WIDTH if header in WRAP_COLUMN_NAMES else DEFAULT_COL_WIDTH)
        )
        width = min(
            MAX_COL_WIDTH, max(MIN_COL_WIDTH, base_width, len(header) + _HEADER_WIDTH_PADDING)
        )
        widths.append(width)
        sheet.column_dimensions[get_column_letter(col_idx)].width = width
    sheet.row_dimensions[1].height = HEADER_ROW_HEIGHT
    sheet.auto_filter.ref = f"A1:{sheet.cell(1, len(headers)).coordinate}"
    return widths


def finalize_sheet(sheet: Any, name: str, headers: list[str], widths: list[int]) -> None:
    """Apply typed cell number formats, hyperlinks, zebra striping, and row heights."""
    link_cols = {idx for idx, h in enumerate(headers, 1) if h in LINK_COLUMN_NAMES.get(name, ())}
    date_cols = {idx for idx, h in enumerate(headers, 1) if h in DATE_COLUMN_NAMES.get(name, ())}
    num_formats: dict[int, str] = {}
    for idx, header in enumerate(headers, 1):
        if header in INT_COLUMN_FORMATS:
            num_formats[idx] = INT_COLUMN_FORMATS[header]
        elif header in FLOAT_COLUMN_FORMATS:
            num_formats[idx] = FLOAT_COLUMN_FORMATS[header]
    wrap_cols = {idx for idx, h in enumerate(headers, 1) if h in WRAP_COLUMN_NAMES}
    doi_col = headers.index("doi") + 1 if name == "Papers" and "doi" in headers else None

    for row_idx in range(2, sheet.max_row + 1):
        max_lines = 1
        fill = ZEBRA_FILL if row_idx % 2 == 1 else PatternFill(fill_type=None)
        for col_idx in range(1, len(headers) + 1):
            cell = sheet.cell(row_idx, col_idx)
            val = cell.value
            if col_idx in link_cols and isinstance(val, str):
                if val.startswith(URL_PREFIXES):
                    cell.hyperlink = val
                    cell.font = LINK_FONT
                elif col_idx == doi_col and val and not val.startswith("'"):
                    cell.hyperlink = f"https://doi.org/{val}"
                    cell.font = LINK_FONT
                else:
                    cell.font = BODY_FONT
            else:
                cell.font = BODY_FONT
            if fill.fill_type:
                cell.fill = fill
            cell.border = THIN_BORDER
            is_numeric = not isinstance(val, bool) and isinstance(val, (int, float))
            horiz = "right" if col_idx in num_formats or is_numeric else "left"
            is_wrap = col_idx in wrap_cols
            cell.alignment = Alignment(horizontal=horiz, vertical="top", wrap_text=is_wrap)
            if col_idx in date_cols and isinstance(val, date):
                cell.number_format = DATE_FORMAT
            elif col_idx in num_formats and is_numeric:
                cell.number_format = num_formats[col_idx]
            if is_wrap and isinstance(val, str) and val:
                col_w = max(MIN_WRAP_COL_WIDTH, widths[col_idx - 1] - WRAP_WIDTH_PADDING)
                lines = sum(
                    max(1, math.ceil(len(part) / col_w)) for part in (val.splitlines() or [""])
                )
                max_lines = max(max_lines, min(lines, MAX_WRAP_LINES))
        sheet.row_dimensions[row_idx].height = max(
            MIN_ROW_HEIGHT, max_lines * LINE_HEIGHT_PT + ROW_PADDING_PT
        )
