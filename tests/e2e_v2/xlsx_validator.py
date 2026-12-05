"""Strict binary .xlsx validator for R3 14-sheet relational exports."""

from __future__ import annotations

from collections.abc import Mapping
from io import BytesIO
import re
from typing import Any

import openpyxl

from archipelago.scholarly.contracts.field_status import MISSING_PLACEHOLDER_STRINGS
from tests.e2e_v2.xlsx_zero_checks import (
    assert_metric_sheet_zeros,
    assert_provenance_statuses,
    sheet_headers,
)

PKZIP_MAGIC = b"PK\x03\x04"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORBIDDEN_RANK_HEADERS: frozenset[str] = frozenset(
    {
        "discovery fit score",
        "discovery fit score (%)",
        "discovery rank",
        "composite score",
        "overall rank",
        "paper rank",
        "author rank",
        "venue rank",
    }
)
RELATIONAL_SHEETS: tuple[str, ...] = (
    "Papers",
    "Authors",
    "Paper-Author Relationships",
    "Venues",
    "Institutions",
    "Citation Metrics",
    "Citation Relationships",
    "Author Bibliometrics",
    "Venue Bibliometrics",
    "Methods and Datasets",
    "Research Artifacts",
    "Funding and Grants",
    "Provenance and Field Status",
    "Provider Health and Extraction Errors",
)
REFERENCE_SHEETS: tuple[str, ...] = ("Data Dictionary", "Metric Definitions")
SHEET_NAME_ALIASES: dict[str, tuple[str, ...]] = {
    "Provider Health and Extraction Errors": ("Provider Health & Errors",),
}
REQUIRED_ENTITY_ID_HEADERS: dict[str, tuple[str, ...]] = {
    "Papers": ("paper_id", "Paper ID"),
    "Authors": ("author_id", "Author ID"),
    "Paper-Author Relationships": ("paper_id", "Paper ID"),
    "Venues": ("venue_id", "Venue ID"),
    "Institutions": ("institution_id", "Institution ID"),
    "Citation Metrics": ("paper_id", "Paper ID"),
    "Citation Relationships": ("citing_paper_id", "Source Paper ID", "paper_id"),
    "Author Bibliometrics": ("author_id", "Author ID"),
    "Venue Bibliometrics": ("venue_id", "Venue ID"),
    "Methods and Datasets": ("paper_id", "Paper ID"),
    "Research Artifacts": ("paper_id", "Paper ID"),
    "Funding and Grants": ("paper_id", "Paper ID"),
    "Provenance and Field Status": ("entity_id", "Entity ID"),
}
DISALLOWED_PLACEHOLDERS: frozenset[str] = MISSING_PLACEHOLDER_STRINGS - {""}
FORMULA_LEADING_CHARS = ("=", "+", "-", "@", "\t", "\r")
ISO_DATE_RE = re.compile(r"20\d{2}-\d{2}-\d{2}")
MAX_HEADER_TEXT_PREVIEW = 160
EXCEL_MAX_SHEET_TITLE_LEN = 31


def _normalize_sheet_key(name: str) -> str:
    return name.replace("\u2013", "-").strip().casefold()


def _resolve_sheet(sheet_map: Mapping[str, Any], req_name: str) -> Any | None:
    candidates = (req_name, *SHEET_NAME_ALIASES.get(req_name, ()))
    for cand in candidates:
        key = _normalize_sheet_key(cand)
        if key in sheet_map:
            return sheet_map[key]
        if len(key) > EXCEL_MAX_SHEET_TITLE_LEN:
            trunc = key[:EXCEL_MAX_SHEET_TITLE_LEN].strip()
            if trunc in sheet_map:
                return sheet_map[trunc]
    return None


def _header_lookup(headers: Mapping[str, str], target: str) -> str | None:
    needle = target.casefold()
    for key, value in headers.items():
        if key.casefold() == needle:
            return value
    return None


def _assert_binary_and_headers(
    data: bytes,
    expected_schema: str | None,
    headers: Mapping[str, str] | None,
) -> None:
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise AssertionError("XLSX payload is empty or not bytes")
    raw = bytes(data)
    if not raw.startswith(PKZIP_MAGIC):
        preview = raw[:MAX_HEADER_TEXT_PREVIEW].decode("utf-8", errors="replace").lstrip()
        lowered = preview.casefold()
        if lowered.startswith(("<!doctype", "<html")):
            raise AssertionError(f"Expected binary .xlsx, got HTML payload: {preview!r}")
        if lowered.startswith(("{", "[")):
            raise AssertionError(f"Expected binary .xlsx, got JSON payload: {preview!r}")
        raise AssertionError(f"Expected PKZIP .xlsx magic bytes, got: {preview!r}")

    if headers is not None:
        content_type = (_header_lookup(headers, "Content-Type") or "").casefold()
        if "text/csv" in content_type or XLSX_MIME not in content_type:
            raise AssertionError(f"Invalid Content-Type for .xlsx export: {content_type!r}")
        cache_control = (_header_lookup(headers, "Cache-Control") or "").casefold()
        if "no-store" not in cache_control:
            raise AssertionError(f"Missing no-store in Cache-Control: {cache_control!r}")
        if expected_schema is not None:
            actual_schema = _header_lookup(headers, "X-Archipelago-Export-Schema")
            if actual_schema != expected_schema:
                raise AssertionError(
                    f"Expected X-Archipelago-Export-Schema={expected_schema!r}, got {actual_schema!r}"
                )


def _assert_no_formula_or_placeholders(wb: openpyxl.Workbook) -> None:
    """Scan all cells for unescaped formulas and disallowed placeholder strings."""
    for ws in wb.worksheets:
        for row_idx, row in enumerate(ws.iter_rows(values_only=False), start=1):
            for cell in row:
                if cell.data_type == "f":
                    raise AssertionError(
                        f"Unescaped formula cell in {ws.title}!{cell.coordinate}: {cell.value!r}"
                    )
                val = cell.value
                if val is None or isinstance(val, (int, float, bool)):
                    continue
                text = str(val)
                stripped = text.lstrip(" \t\r\n")
                if not text.startswith("'") and (
                    text.startswith(FORMULA_LEADING_CHARS)
                    or stripped.startswith(("=", "+", "-", "@"))
                ):
                    raise AssertionError(
                        f"Potential formula injection in {ws.title}!{cell.coordinate}: {text!r}"
                    )
                if row_idx > 1 and stripped.strip().casefold() in DISALLOWED_PLACEHOLDERS:
                    raise AssertionError(
                        f"Disallowed placeholder {text!r} in {ws.title}!{cell.coordinate}"
                    )


def _assert_snapshot_timestamp(
    resolved: Mapping[str, Any],
    sheet_map: Mapping[str, Any],
) -> None:
    """Verify Data Dictionary / Metadata contains a non-empty ISO snapshot timestamp."""
    dd_ws = resolved["Data Dictionary"]
    dd_norm = [h.casefold() for h in sheet_headers(dd_ws)]
    if {"section", "sheet_name", "column_name"}.issubset(dd_norm):
        sec_idx = dd_norm.index("section")
        sheet_idx = dd_norm.index("sheet_name")
        col_idx = dd_norm.index("column_name")
        for row in dd_ws.iter_rows(min_row=2, values_only=True):
            sec = str(row[sec_idx] or "").strip().casefold()
            sname = str(row[sheet_idx] or "").strip().casefold()
            ts_val = str(row[col_idx] or "").strip()
            if (
                sec == "run snapshot"
                and sname == "snapshot_timestamp"
                and ISO_DATE_RE.search(ts_val)
            ):
                return

    for ws_cand in (dd_ws, sheet_map.get("metadata")):
        if ws_cand is None:
            continue
        norm = [h.casefold() for h in sheet_headers(ws_cand)]
        for ts_col in ("snapshot_timestamp", "snapshot timestamp"):
            if ts_col in norm:
                ts_idx = norm.index(ts_col)
                for row in ws_cand.iter_rows(min_row=2, values_only=True):
                    if ISO_DATE_RE.search(str(row[ts_idx] or "")):
                        return

    raise AssertionError("Workbook missing ISO snapshot timestamp in Data Dictionary / Metadata")


def assert_valid_xlsx_bytes(
    data: bytes,
    expected_schema: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> openpyxl.Workbook:
    """Validate binary .xlsx bytes against the R3 14-sheet relational schema."""
    _assert_binary_and_headers(data, expected_schema, headers)
    wb = openpyxl.load_workbook(BytesIO(bytes(data)), data_only=False)

    sheet_map: dict[str, Any] = {_normalize_sheet_key(name): wb[name] for name in wb.sheetnames}
    resolved: dict[str, Any] = {}
    for req_name in (*RELATIONAL_SHEETS, *REFERENCE_SHEETS):
        ws = _resolve_sheet(sheet_map, req_name)
        if ws is None:
            raise AssertionError(f"Missing required sheet {req_name!r}; found {wb.sheetnames!r}")
        resolved[req_name] = ws

    for ws in resolved.values():
        hdrs = sheet_headers(ws)
        non_empty = [h for h in hdrs if h]
        if not non_empty:
            raise AssertionError(f"Sheet {ws.title!r} has an empty header row")
        for col_name in non_empty:
            if col_name.casefold() in FORBIDDEN_RANK_HEADERS:
                raise AssertionError(
                    f"Forbidden ranking column {col_name!r} present in sheet {ws.title!r}"
                )

    for sheet_name, id_candidates in REQUIRED_ENTITY_ID_HEADERS.items():
        ws = resolved[sheet_name]
        norm_hdrs = {h.casefold() for h in sheet_headers(ws) if h}
        if not any(cand.casefold() in norm_hdrs for cand in id_candidates):
            raise AssertionError(f"Sheet {ws.title!r} missing stable ID header {id_candidates!r}")

    prov_map = assert_provenance_statuses(resolved["Provenance and Field Status"])
    assert_metric_sheet_zeros(resolved, prov_map)
    _assert_no_formula_or_placeholders(wb)
    _assert_snapshot_timestamp(resolved, sheet_map)
    return wb
