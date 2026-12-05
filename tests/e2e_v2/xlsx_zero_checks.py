"""Zero-vs-status and provenance validation helpers for R3 .xlsx workbooks."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import re
from typing import Any

from archipelago.scholarly.contracts.field_status import (
    VALUE_CARRYING_STATUSES,
    ZERO_ALLOWED_STATUSES,
    FieldStatus,
)

VALID_FIELD_STATUSES: frozenset[str] = frozenset(item.value for item in FieldStatus)
ZERO_ALLOWED_STATUS_NAMES: frozenset[str] = frozenset(item.value for item in ZERO_ALLOWED_STATUSES)
VALUE_CARRYING_STATUS_NAMES: frozenset[str] = frozenset(
    item.value for item in VALUE_CARRYING_STATUSES
)
ZERO_TEXT_RE = re.compile(r"0+(?:\.0+)?")

CIT_METRIC_COLS: tuple[str, ...] = (
    "total_citations",
    "cited by count",
    "reference_count",
    "citations_last_1y",
    "citations_last_3y",
    "citations_last_5y",
    "citations_per_year",
    "citation_velocity",
    "citation_acceleration",
    "fwci",
    "field_normalized_percentile",
    "influential_citations",
    "self_citations",
    "non_self_citations",
)
AUTHOR_BIB_METRIC_COLS: frozenset[str] = frozenset(
    {
        "h_index",
        "h-index",
        "i10_index",
        "i10-index",
        "i20_index",
        "i20-index",
        "i100_index",
        "i100-index",
        "g_index",
        "m_quotient",
        "e_index",
        "total_publications",
        "total_citations",
        "mean_citations",
        "median_citations",
        "max_citations",
        "pubs_last_1y",
        "pubs_last_3y",
        "pubs_last_5y",
        "cits_last_1y",
        "cits_last_3y",
        "cits_last_5y",
        "first_publication_year",
        "career_duration_years",
        "field_normalized_impact",
        "highly_cited_count",
        "highly_cited_threshold",
        "first_author_count",
        "last_author_count",
        "corresponding_author_count",
        "distinct_collaborators",
        "international_collaborations",
    }
)
VENUE_METRIC_STATUS_PAIRS: tuple[tuple[str, str], ...] = (
    ("openalex_2yr_mean_citedness", "openalex_2yr_citedness_status"),
    ("official_jif", "official_jif_status"),
    ("five_year_jif", "five_year_jif_status"),
    ("citescore", "scopus_metrics_status"),
    ("sjr", "sjr_status"),
    ("snip", "snip_status"),
    ("gs_h5_index", "gs_metrics_status"),
    ("gs_h5_median", "gs_metrics_status"),
    ("acceptance_rate", "acceptance_rate_status"),
)
INSTITUTION_METRIC_COLS: tuple[str, ...] = (
    "publication_count",
    "citation_count",
    "institution_h_index",
)


def sheet_headers(ws: Any) -> list[str]:
    """Return stripped header strings from row 1 of a worksheet."""
    rows = list(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    if not rows:
        return []
    return [str(cell).strip() if cell is not None else "" for cell in rows[0]]


def is_zero_cell(val: Any) -> bool:
    """Return True when a cell holds numeric 0/0.0 or string '0'/'0.0'."""
    if val is None or isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return val == 0
    if isinstance(val, str):
        return bool(ZERO_TEXT_RE.fullmatch(val.strip()))
    return False


def _col_index(norm_headers: list[str], *candidates: str) -> int | None:
    for cand in candidates:
        needle = cand.casefold()
        if needle in norm_headers:
            return norm_headers.index(needle)
    return None


def _row_has_data(row: tuple[Any, ...]) -> bool:
    return any(cell is not None and str(cell).strip() for cell in row)


def _prov_blocks_zero(
    prov_map: Mapping[tuple[str, str], set[str]],
    entity_id: str,
    field_candidates: Iterable[str],
) -> bool:
    if not entity_id:
        return False
    statuses: set[str] = set()
    for cand in field_candidates:
        statuses.update(prov_map.get((entity_id, cand.casefold()), ()))
    return bool(statuses) and not (statuses & ZERO_ALLOWED_STATUS_NAMES)


def assert_provenance_statuses(ws: Any) -> dict[tuple[str, str], set[str]]:
    """Validate Provenance and Field Status rows and return (entity_id, field_name) -> statuses."""
    norm = [h.casefold() for h in sheet_headers(ws)]
    status_idx = _col_index(norm, "field_status", "field status", "status")
    if status_idx is None:
        raise AssertionError("Provenance and Field Status sheet missing status column")
    val_idx = _col_index(norm, "value_summary", "value summary", "value")
    eid_idx = _col_index(norm, "entity_id", "entity id")
    fname_idx = _col_index(norm, "field_name", "field name")

    prov_map: dict[tuple[str, str], set[str]] = {}
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not _row_has_data(row):
            continue
        raw_status = str(row[status_idx] or "").strip()
        if raw_status not in VALID_FIELD_STATUSES:
            raise AssertionError(
                f"Invalid FieldStatus {raw_status!r} in Provenance sheet row {row_idx}"
            )
        if (
            val_idx is not None
            and is_zero_cell(row[val_idx])
            and raw_status not in ZERO_ALLOWED_STATUS_NAMES
        ):
            raise AssertionError(
                f"Unverified zero in Provenance row {row_idx} with status {raw_status!r}"
            )
        if eid_idx is not None and fname_idx is not None:
            eid = str(row[eid_idx] or "").strip()
            fname = str(row[fname_idx] or "").strip().casefold()
            if eid and fname:
                prov_map.setdefault((eid, fname), set()).add(raw_status)
    return prov_map


def _check_papers_zeros(ws: Any, prov_map: Mapping[tuple[str, str], set[str]]) -> None:
    norm = [h.casefold() for h in sheet_headers(ws)]
    pid_idx = _col_index(norm, "paper_id", "paper id")
    cit_idx = _col_index(norm, "primary_citation_count")
    cst_idx = _col_index(norm, "citation_status")
    if cit_idx is None:
        return
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not _row_has_data(row) or not is_zero_cell(row[cit_idx]):
            continue
        if cst_idx is not None:
            cst = str(row[cst_idx] or "").strip()
            if cst not in ZERO_ALLOWED_STATUS_NAMES:
                raise AssertionError(
                    f"Unverified zero primary_citation_count in Papers row {row_idx}: {cst!r}"
                )
        pid = str(row[pid_idx] or "").strip() if pid_idx is not None else ""
        if _prov_blocks_zero(prov_map, pid, ("citation_count", "primary_citation_count")):
            raise AssertionError(
                f"Papers row {row_idx} ({pid}) has 0 citations blocked by Provenance status"
            )


def _check_citation_metrics_zeros(ws: Any, prov_map: Mapping[tuple[str, str], set[str]]) -> None:
    norm = [h.casefold() for h in sheet_headers(ws)]
    pid_idx = _col_index(norm, "paper_id", "paper id")
    tot_idx = _col_index(norm, "total_citations", "cited by count")
    st_idx = _col_index(norm, "field_status", "field status", "status")
    metric_indices = [
        (col, idx) for col in CIT_METRIC_COLS if (idx := _col_index(norm, col)) is not None
    ]
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not _row_has_data(row):
            continue
        row_status = str(row[st_idx] or "").strip() if st_idx is not None else ""
        if tot_idx is not None and is_zero_cell(row[tot_idx]):
            if st_idx is not None and row_status not in ZERO_ALLOWED_STATUS_NAMES:
                raise AssertionError(
                    f"Unverified zero total_citations in Citation Metrics row {row_idx}: {row_status!r}"
                )
            pid = str(row[pid_idx] or "").strip() if pid_idx is not None else ""
            if _prov_blocks_zero(
                prov_map,
                pid,
                ("total_citations", "citation_count", "cited by count", "primary_citation_count"),
            ):
                raise AssertionError(
                    f"Citation Metrics row {row_idx} ({pid}) 0 blocked by Provenance status"
                )
        if st_idx is not None and row_status not in VALUE_CARRYING_STATUS_NAMES:
            for col, idx in metric_indices:
                if is_zero_cell(row[idx]):
                    raise AssertionError(
                        f"Unverified zero {col} in Citation Metrics row {row_idx}: {row_status!r}"
                    )


def _check_author_bib_zeros(ws: Any, prov_map: Mapping[tuple[str, str], set[str]]) -> None:
    norm = [h.casefold() for h in sheet_headers(ws)]
    aid_idx = _col_index(norm, "author_id", "author id")
    st_idx = _col_index(norm, "field_status", "field status", "status")
    metric_cols = [(idx, col) for idx, col in enumerate(norm) if col in AUTHOR_BIB_METRIC_COLS]
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not _row_has_data(row):
            continue
        row_status = str(row[st_idx] or "").strip() if st_idx is not None else ""
        aid = str(row[aid_idx] or "").strip() if aid_idx is not None else ""
        for idx, col in metric_cols:
            if not is_zero_cell(row[idx]):
                continue
            if st_idx is not None and row_status not in ZERO_ALLOWED_STATUS_NAMES:
                raise AssertionError(
                    f"Unverified zero {col} in Author Bibliometrics row {row_idx}: {row_status!r}"
                )
            if _prov_blocks_zero(prov_map, aid, (col,)):
                raise AssertionError(
                    f"Author Bibliometrics row {row_idx} ({aid}.{col}) 0 blocked by Provenance"
                )


def _check_venue_bib_zeros(ws: Any) -> None:
    norm = [h.casefold() for h in sheet_headers(ws)]
    pairs: list[tuple[str, int, int]] = []
    for metric_col, status_col in VENUE_METRIC_STATUS_PAIRS:
        m_idx = _col_index(norm, metric_col)
        s_idx = _col_index(norm, status_col)
        if m_idx is not None and s_idx is not None:
            pairs.append((metric_col, m_idx, s_idx))
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not _row_has_data(row):
            continue
        for metric_col, m_idx, s_idx in pairs:
            if is_zero_cell(row[m_idx]):
                status_val = str(row[s_idx] or "").strip()
                if status_val not in ZERO_ALLOWED_STATUS_NAMES:
                    raise AssertionError(
                        f"Unverified zero {metric_col} in Venue Bibliometrics row {row_idx}: {status_val!r}"
                    )


def _check_institution_zeros(ws: Any, prov_map: Mapping[tuple[str, str], set[str]]) -> None:
    norm = [h.casefold() for h in sheet_headers(ws)]
    iid_idx = _col_index(norm, "institution_id", "institution id")
    st_idx = _col_index(norm, "field_status", "field status", "status")
    metric_cols = [
        (col, idx) for col in INSTITUTION_METRIC_COLS if (idx := _col_index(norm, col)) is not None
    ]
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not _row_has_data(row):
            continue
        row_status = str(row[st_idx] or "").strip() if st_idx is not None else ""
        iid = str(row[iid_idx] or "").strip() if iid_idx is not None else ""
        for col, idx in metric_cols:
            if not is_zero_cell(row[idx]):
                continue
            if st_idx is not None and row_status not in ZERO_ALLOWED_STATUS_NAMES:
                raise AssertionError(
                    f"Unverified zero {col} in Institutions row {row_idx}: {row_status!r}"
                )
            if _prov_blocks_zero(prov_map, iid, (col,)):
                raise AssertionError(
                    f"Institutions row {row_idx} ({iid}.{col}) 0 blocked by Provenance"
                )


def assert_metric_sheet_zeros(
    resolved: Mapping[str, Any],
    prov_map: Mapping[tuple[str, str], set[str]],
) -> None:
    """Enforce ZERO_ALLOWED_STATUSES across scholarly metric sheets without failing operational 0s."""
    _check_papers_zeros(resolved["Papers"], prov_map)
    _check_citation_metrics_zeros(resolved["Citation Metrics"], prov_map)
    _check_author_bib_zeros(resolved["Author Bibliometrics"], prov_map)
    _check_venue_bib_zeros(resolved["Venue Bibliometrics"])
    _check_institution_zeros(resolved["Institutions"], prov_map)
