"""Deterministic scholarly bibliometric and temporal citation computation.

Zero LLM estimation: every derived indicator uses explicit, versioned
mathematical formulas on single-provider inventories with completeness and
lower-bound tracking. Missing inputs remain None alongside an explicit
FieldStatus code rather than synthetic zeros.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
import math
from statistics import median
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

FORMULA_VERSION = "1.0.0"
I10_THRESHOLD = 10
I20_THRESHOLD = 20
I100_THRESHOLD = 100
HIGHLY_CITED_THRESHOLD = 100
RECENT_1Y_WINDOW = 1
RECENT_3Y_WINDOW = 3
RECENT_5Y_WINDOW = 5
ACCEL_SUBWINDOW_YEARS = 2
MIN_ACCEL_YEARS = 2
EARLIEST_VALID_YEAR = 1800
ROUND_RATIO_DIGITS = 3
ROUND_PCT_DIGITS = 2
FULL_COVERAGE_RATIO = 1.0
PERCENT_MULTIPLIER = 100.0
CAREER_DURATION_CONVENTION = "inclusive: max(1, reporting_year - first_publication_year + 1)"


def _clean_counts(citations: Sequence[int | float] | None) -> list[int] | None:
    if citations is None:
        return None
    cleaned: list[int] = []
    for raw in citations:
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        if not math.isfinite(raw) or raw < 0:
            return None
        cleaned.append(int(raw))
    cleaned.sort(reverse=True)
    return cleaned


def compute_h_index(citations: Sequence[int]) -> int:
    """Return largest h such that the top h publications each have >= h citations."""
    desc = sorted((max(0, int(c)) for c in citations), reverse=True)
    h = 0
    for rank, count in enumerate(desc, start=1):
        if count >= rank:
            h = rank
        else:
            break
    return h


def compute_i_index(citations: Sequence[int], threshold: int) -> int:
    """Return number of publications with citations >= threshold."""
    if threshold <= 0:
        raise ValueError("threshold_must_be_positive")
    return sum(1 for c in citations if int(c) >= threshold)


def compute_g_index(citations: Sequence[int]) -> int:
    """Return largest g such that the cumulative citations of top g works >= g^2."""
    desc = sorted((max(0, int(c)) for c in citations), reverse=True)
    cumulative = 0
    g = 0
    for rank, count in enumerate(desc, start=1):
        cumulative += count
        if cumulative >= rank * rank:
            g = rank
    return g


def compute_m_quotient(
    h_index: int | None,
    first_publication_year: int | None,
    reporting_year: int,
) -> float | None:
    """Compute m-quotient = h_index / inclusive career duration in years."""
    if (
        h_index is None
        or isinstance(h_index, bool)
        or h_index < 0
        or first_publication_year is None
        or isinstance(first_publication_year, bool)
        or not (EARLIEST_VALID_YEAR <= first_publication_year <= reporting_year)
    ):
        return None
    duration = max(1, reporting_year - first_publication_year + 1)
    return round(h_index / duration, ROUND_RATIO_DIGITS)


def compute_e_index(citations: Sequence[int], h_index: int) -> float:
    """Compute e-index = sqrt(sum_{k=1..h} (c_k - h)) for excess h-core citations."""
    if h_index <= 0 or not citations:
        return 0.0
    desc = sorted((max(0, int(c)) for c in citations), reverse=True)
    h_core_sum = sum(desc[:h_index])
    excess = max(0, h_core_sum - (h_index * h_index))
    return round(math.sqrt(excess), ROUND_RATIO_DIGITS)


def compute_citation_distribution(
    citations: Sequence[int] | None,
) -> dict[str, int | float | None]:
    """Compute deterministic total, mean, median, and max citation statistics."""
    cleaned = _clean_counts(citations)
    if cleaned is None or not cleaned:
        return {
            "total_citations": None,
            "mean_citations": None,
            "median_citations": None,
            "max_citations": None,
        }
    total = sum(cleaned)
    return {
        "total_citations": total,
        "mean_citations": round(total / len(cleaned), ROUND_RATIO_DIGITS),
        "median_citations": round(float(median(cleaned)), ROUND_RATIO_DIGITS),
        "max_citations": cleaned[0],
    }


def _year_count_map(
    counts_by_year: Sequence[Any] | None,
    count_key: str = "cited_by_count",
) -> dict[int, int]:
    mapping: dict[int, int] = {}
    if not counts_by_year:
        return mapping
    for row in counts_by_year:
        if not isinstance(row, dict):
            continue
        yr = row.get("year")
        val = row.get(count_key)
        if (
            isinstance(yr, int)
            and not isinstance(yr, bool)
            and yr >= EARLIEST_VALID_YEAR
            and isinstance(val, int)
            and not isinstance(val, bool)
            and val >= 0
        ):
            mapping[yr] = mapping.get(yr, 0) + val
    return mapping


def _window_sum(year_map: dict[int, int], start_year: int, end_year: int) -> int | None:
    observed = [val for yr, val in year_map.items() if start_year <= yr <= end_year]
    if not observed:
        return None
    return sum(observed)


def compute_temporal_citations(
    counts_by_year: Sequence[dict[str, Any]] | None,
    *,
    reporting_year: int,
    publication_year: int | None = None,
    total_citations: int | None = None,
) -> dict[str, int | float | None]:
    """Compute 1y/3y/5y windows, citations/year, velocity, and acceleration."""
    year_map = _year_count_map(counts_by_year, "cited_by_count")
    last_1y = _window_sum(year_map, reporting_year - RECENT_1Y_WINDOW + 1, reporting_year)
    last_3y = _window_sum(year_map, reporting_year - RECENT_3Y_WINDOW + 1, reporting_year)
    last_5y = _window_sum(year_map, reporting_year - RECENT_5Y_WINDOW + 1, reporting_year)

    cpy: float | None = None
    if (
        total_citations is not None
        and not isinstance(total_citations, bool)
        and total_citations >= 0
        and publication_year is not None
        and not isinstance(publication_year, bool)
        and EARLIEST_VALID_YEAR <= publication_year <= reporting_year
    ):
        cpy = round(
            total_citations / max(1, reporting_year - publication_year + 1), ROUND_RATIO_DIGITS
        )

    velocity: float | None = None
    if last_3y is not None:
        velocity = round(last_3y / float(RECENT_3Y_WINDOW), ROUND_RATIO_DIGITS)

    recent_2y_start = reporting_year - ACCEL_SUBWINDOW_YEARS + 1
    prior_2y_end = recent_2y_start - 1
    prior_2y_start = prior_2y_end - ACCEL_SUBWINDOW_YEARS + 1
    recent_2y = _window_sum(year_map, recent_2y_start, reporting_year)
    prior_2y = _window_sum(year_map, prior_2y_start, prior_2y_end)
    acceleration: float | None = None
    if recent_2y is not None and prior_2y is not None and len(year_map) >= MIN_ACCEL_YEARS:
        recent_rate = recent_2y / float(ACCEL_SUBWINDOW_YEARS)
        prior_rate = prior_2y / float(ACCEL_SUBWINDOW_YEARS)
        acceleration = round(recent_rate - prior_rate, ROUND_RATIO_DIGITS)

    return {
        "last_1y": last_1y,
        "last_3y": last_3y,
        "last_5y": last_5y,
        "citations_per_year": cpy,
        "citation_velocity": velocity,
        "citation_acceleration": acceleration,
    }


def _build_derived_metrics_from_inventory(
    cleaned: list[int],
    *,
    first_year: int | None,
    reporting_year: int,
    highly_cited_threshold: int,
) -> dict[str, int | float | None]:
    dist = compute_citation_distribution(cleaned)
    h_val = compute_h_index(cleaned)
    return {
        "h_index": h_val,
        "i10_index": compute_i_index(cleaned, I10_THRESHOLD),
        "i20_index": compute_i_index(cleaned, I20_THRESHOLD),
        "i100_index": compute_i_index(cleaned, I100_THRESHOLD),
        "g_index": compute_g_index(cleaned),
        "m_quotient": compute_m_quotient(h_val, first_year, reporting_year),
        "e_index": compute_e_index(cleaned, h_val),
        "total_publications": len(cleaned),
        "total_citations": dist["total_citations"],
        "mean_citations": dist["mean_citations"],
        "median_citations": dist["median_citations"],
        "max_citations": dist["max_citations"],
        "highly_cited_count": compute_i_index(cleaned, highly_cited_threshold),
        "highly_cited_threshold": highly_cited_threshold,
    }


def _compute_partial_summary_metrics(
    summary: dict[str, Any],
    *,
    first_year: int | None,
    reporting_year: int,
    highly_cited_threshold: int,
) -> dict[str, Any]:
    pubs = summary.get("publication_count")
    cits = summary.get("citation_count")
    h_val = summary.get("h_index")
    i10_val = summary.get("i10_index")
    mean_cit = (
        round(float(cits) / float(pubs), ROUND_RATIO_DIGITS)
        if isinstance(cits, int) and isinstance(pubs, int) and pubs > 0 and cits >= 0
        else None
    )
    return {
        "h_index": h_val if isinstance(h_val, int) and not isinstance(h_val, bool) else None,
        "i10_index": i10_val
        if isinstance(i10_val, int) and not isinstance(i10_val, bool)
        else None,
        "i20_index": None,
        "i100_index": None,
        "g_index": None,
        "m_quotient": compute_m_quotient(
            h_val if isinstance(h_val, int) else None, first_year, reporting_year
        ),
        "e_index": None,
        "total_publications": pubs if isinstance(pubs, int) else None,
        "total_citations": cits if isinstance(cits, int) else None,
        "mean_citations": mean_cit,
        "median_citations": None,
        "max_citations": None,
        "highly_cited_count": None,
        "highly_cited_threshold": highly_cited_threshold,
    }


def compute_author_bibliometrics(
    work_citations: Sequence[int] | None,
    *,
    provider: str,
    reporting_year: int,
    expected_works_count: int | None = None,
    summary_metrics: dict[str, Any] | None = None,
    counts_by_year: Sequence[dict[str, Any]] | None = None,
    first_publication_year: int | None = None,
    role_counts: dict[str, int | None] | None = None,
    collaborator_stats: dict[str, int | None] | None = None,
    highly_cited_threshold: int = HIGHLY_CITED_THRESHOLD,
    computed_at: str | None = None,
) -> dict[str, Any]:
    """Compute deterministic author bibliometrics with explicit inventory coverage."""
    timestamp = computed_at or datetime.now(UTC).isoformat()
    summary = dict(summary_metrics or {})
    cleaned = _clean_counts(work_citations)
    cit_map = _year_count_map(counts_by_year, "cited_by_count")
    pub_map = _year_count_map(counts_by_year, "works_count")
    inferred_first = (
        first_publication_year
        if isinstance(first_publication_year, int) and not isinstance(first_publication_year, bool)
        else (min(pub_map) if pub_map else (min(cit_map) if cit_map else None))
    )
    career_duration = (
        max(1, reporting_year - inferred_first + 1)
        if inferred_first is not None and EARLIEST_VALID_YEAR <= inferred_first <= reporting_year
        else None
    )

    inv_size: int | None
    exp_size: int | None
    coverage_ratio: float | None
    if cleaned is not None:
        inv_size = len(cleaned)
        resolved_exp = expected_works_count if expected_works_count is not None else inv_size
        exp_size = resolved_exp
        is_complete = resolved_exp == 0 or inv_size >= resolved_exp
        coverage_ratio = (
            min(FULL_COVERAGE_RATIO, round(inv_size / resolved_exp, ROUND_RATIO_DIGITS))
            if resolved_exp > 0
            else FULL_COVERAGE_RATIO
        )
        completeness_status = "complete" if is_complete else "incomplete_lower_bound"
        overall_status = (
            FieldStatus.DERIVED.value if is_complete else FieldStatus.PARTIAL_COVERAGE.value
        )
        core = _build_derived_metrics_from_inventory(
            cleaned,
            first_year=inferred_first,
            reporting_year=reporting_year,
            highly_cited_threshold=highly_cited_threshold,
        )
        # Preserve provider totals when work inventory is partial.
        if not is_complete and isinstance(summary.get("publication_count"), int):
            core["total_publications"] = summary["publication_count"]
        if not is_complete and isinstance(summary.get("citation_count"), int):
            core["total_citations"] = summary["citation_count"]
    else:
        inv_size = None
        exp_size = expected_works_count
        coverage_ratio = None
        completeness_status = "provider_summary_only" if summary else "unavailable"
        overall_status = (
            FieldStatus.PARTIAL_COVERAGE.value if summary else FieldStatus.NOT_REPORTED.value
        )
        core = _compute_partial_summary_metrics(
            summary,
            first_year=inferred_first,
            reporting_year=reporting_year,
            highly_cited_threshold=highly_cited_threshold,
        )

    roles = role_counts or {}
    collabs = collaborator_stats or {}
    return {
        **core,
        "publications_by_year": [
            {"year": yr, "works_count": pub_map[yr]} for yr in sorted(pub_map, reverse=True)
        ],
        "citations_by_year": [
            {"year": yr, "cited_by_count": cit_map[yr]} for yr in sorted(cit_map, reverse=True)
        ],
        "pubs_last_1y": _window_sum(pub_map, reporting_year - RECENT_1Y_WINDOW + 1, reporting_year),
        "pubs_last_3y": _window_sum(pub_map, reporting_year - RECENT_3Y_WINDOW + 1, reporting_year),
        "pubs_last_5y": _window_sum(pub_map, reporting_year - RECENT_5Y_WINDOW + 1, reporting_year),
        "cits_last_1y": _window_sum(cit_map, reporting_year - RECENT_1Y_WINDOW + 1, reporting_year),
        "cits_last_3y": _window_sum(cit_map, reporting_year - RECENT_3Y_WINDOW + 1, reporting_year),
        "cits_last_5y": _window_sum(cit_map, reporting_year - RECENT_5Y_WINDOW + 1, reporting_year),
        "first_publication_year": inferred_first,
        "career_duration_years": career_duration,
        "career_duration_convention": CAREER_DURATION_CONVENTION,
        "field_normalized_impact": summary.get("2yr_mean_citedness"),
        "first_author_count": roles.get("first_author_count"),
        "last_author_count": roles.get("last_author_count"),
        "corresponding_author_count": roles.get("corresponding_author_count"),
        "distinct_collaborators": collabs.get("distinct_collaborators"),
        "international_collaborations": collabs.get("international_collaborations"),
        "formula_version": FORMULA_VERSION,
        "provider": provider,
        "computed_at": timestamp,
        "inventory_size": inv_size,
        "expected_size": exp_size,
        "coverage": coverage_ratio,
        "coverage_pct": (
            round(coverage_ratio * PERCENT_MULTIPLIER, ROUND_PCT_DIGITS)
            if coverage_ratio is not None
            else None
        ),
        "completeness_status": completeness_status,
        "field_status": overall_status,
        "time_window": "all_years",
    }
