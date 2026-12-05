"""Non-ranked 16-tab relational-v3 Excel export from a persisted research snapshot.

Metadata only: no ranking, composite scores, or retrieval reordering. Missing
numeric/date values stay blank alongside an explicit 13-status FieldStatus code;
zero is emitted only for VERIFIED or DERIVED observations.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook

from archipelago.scholarly.contracts.field_status import FieldStatus

from .workbook_cells import finalize_sheet, init_relational_sheet, safe_cell
from .workbook_entities import build_workbook_context
from .workbook_extra import populate_health_and_reference_sheets
from .workbook_rankable3 import build_rankable3_workbook
from .workbook_schema import EXPORT_SCHEMA_VERSION, RELATIONAL_HEADERS
from .workbook_sheets_core import populate_core_sheets
from .workbook_sheets_detail import populate_detail_sheets

NA = FieldStatus.NOT_REPORTED.value
LICENSE_RESTRICTED = FieldStatus.LICENSE_RESTRICTED.value
HEADERS = RELATIONAL_HEADERS
SUPPORTED_EXPORT_MODES = frozenset({"standard", "advanced", "relational"})
COMPACT_EXPORT_MODE = "rankable3"

__all__ = [
    "EXPORT_SCHEMA_VERSION",
    "HEADERS",
    "LICENSE_RESTRICTED",
    "NA",
    "SUPPORTED_EXPORT_MODES",
    "build_workbook",
    "safe_cell",
]


def build_workbook(run: dict[str, Any], mode: str = "standard") -> BytesIO:
    """Build the non-ranked 14-sheet + 2-reference-tab relational-v3 .xlsx workbook."""
    normalized_mode = (mode or "standard").strip().casefold()
    if normalized_mode == COMPACT_EXPORT_MODE:
        return build_rankable3_workbook(run, sanitizer=safe_cell)
    if normalized_mode not in SUPPORTED_EXPORT_MODES:
        raise ValueError("invalid_export_mode")

    book = Workbook()
    default_sheet = book.active
    if default_sheet is not None:
        book.remove(default_sheet)

    sheets = {name: book.create_sheet(name) for name in HEADERS}
    widths_by_sheet = {
        name: init_relational_sheet(sheets[name], cols) for name, cols in HEADERS.items()
    }

    # Use live module lookup on safe_cell so route-level guards/monkeypatches stay active.
    sanitizer = safe_cell

    def add(name: str, values: list[Any]) -> None:
        sheets[name].append([sanitizer(value) for value in values])

    ctx = build_workbook_context(run)
    populate_core_sheets(add, ctx)
    populate_detail_sheets(add, ctx)
    populate_health_and_reference_sheets(add, run, ctx)

    for name, cols in HEADERS.items():
        finalize_sheet(sheets[name], name, cols, widths_by_sheet[name])

    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
