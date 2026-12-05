"""Expose non-ranked paper and author parameter sheets from the export."""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from typing import Any

from openpyxl import load_workbook  # type: ignore[import-untyped]

from .workbook import build_workbook

PREVIEW_SHEETS = ("Papers", "Authors")
RANKING_SHEETS = PREVIEW_SHEETS
BANNED_RANKING_HEADERS = frozenset(
    {
        "Discovery Fit Score (%)",
        "Discovery Rank",
        "Recency Within Search (%)",
        "Source Corroboration Within Search (%)",
    }
)


def preview_workbook(workbook: BytesIO, topic: str, retrieved_at: str) -> dict[str, Any]:
    """Read visible non-ranked values and safe source links in retrieval order."""
    workbook.seek(0)
    book = load_workbook(workbook, data_only=True)
    sheets: dict[str, dict[str, Any]] = {}
    for name in PREVIEW_SHEETS:
        sheet = book[name]
        raw_headers = [str(cell.value or "") for cell in sheet[1]]
        keep_indices = [
            idx for idx, header in enumerate(raw_headers) if header not in BANNED_RANKING_HEADERS
        ]
        headers = [raw_headers[idx] for idx in keep_indices]
        rows: list[dict[str, Any]] = []
        for row_index, cells in enumerate(sheet.iter_rows(min_row=2)):
            kept_cells = [cells[idx] for idx in keep_indices if idx < len(cells)]
            values = [
                value.isoformat() if isinstance(value := cell.value, (date, datetime)) else value
                for cell in kept_cells
            ]
            if not any(value is not None for value in values):
                continue
            links = {
                str(col_index): cell.hyperlink.target
                for col_index, cell in enumerate(kept_cells)
                if cell.hyperlink is not None
                and cell.hyperlink.target
                and cell.hyperlink.target.startswith("https://")
            }
            rows.append({"index": row_index, "values": values, "links": links})
        sheets[name] = {"headers": headers, "rows": rows}
    book.close()
    return {"topic": topic, "retrieved_at": retrieved_at, "sheets": sheets}


def preview_run(run: dict[str, Any]) -> dict[str, Any]:
    """Build a non-ranked parameter preview using the export's exact cleansing rules."""
    return preview_workbook(
        build_workbook(run, mode="standard"),
        str((run.get("options") or {}).get("topic") or "Research"),
        str(run.get("retrieved_at") or ""),
    )
