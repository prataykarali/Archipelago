"""Status tokens, display sanitization, and metric cell resolution rules for Excel exports."""

from __future__ import annotations

import html
from typing import Any

from .metric_registry import METRIC_SPECS

STATUS_IDENTITY_UNRESOLVED = "IDENTITY_UNRESOLVED"
STATUS_INSUFFICIENT_DATA = "INSUFFICIENT_SOURCE_DATA"
STATUS_LICENSE_RESTRICTED = "LICENSE_RESTRICTED"
STATUS_NOT_APPLICABLE = "NOT_APPLICABLE"
STATUS_NOT_PUBLICLY_REPORTED = "NOT_PUBLICLY_REPORTED"
STATUS_SOURCE_NOT_ACCESSIBLE = "SOURCE_NOT_ACCESSIBLE"

STATUS_TOKENS = frozenset(
    {
        STATUS_IDENTITY_UNRESOLVED,
        STATUS_INSUFFICIENT_DATA,
        STATUS_LICENSE_RESTRICTED,
        STATUS_NOT_APPLICABLE,
        STATUS_NOT_PUBLICLY_REPORTED,
        STATUS_SOURCE_NOT_ACCESSIBLE,
    }
)

_INVENTORY_REQUIRED_AUTHOR_METRICS = frozenset(
    {
        "g-index",
        "m-quotient",
        "h5-index",
        "Median citations",
        "Career duration",
    }
)

_MAX_UNESCAPE_PASSES = 3
_YEAR_PREFIX_LEN = 4
ELIGIBLE_GLOBAL_LABEL = "Eligible (global profile only; not auto-qualified for topic ranking)"
UNCALIBRATED_WORK_TYPES = frozenset({"editorial", "book-review"})
JOURNAL_ONLY_VENUE_METRICS = frozenset({
    "Journal Impact Factor (JIF)",
    "Five-year Impact Factor",
    "Eigenfactor Score",
    "Normalized Eigenfactor Score",
    "Article Influence Score",
    "Immediacy Index",
    "Journal Quartile (1–4)",  # noqa: RUF001
    "Cited half-life",
    "Citing half-life",
})


def _unescape_display(raw: Any) -> str:
    """Decode single- or double-encoded HTML entities in exported labels."""
    text = str(raw or "")
    for _ in range(_MAX_UNESCAPE_PASSES):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    return " ".join(text.split()).strip()


def _select_first_pub(paper: dict[str, Any], year_val: int | str) -> str:
    """Choose the earliest genuine publication date, ignoring late archive migration dates."""
    pub = str(paper.get("publication_date") or "").strip()
    online = str(paper.get("first_online_date") or "").strip()
    target_year = year_val if isinstance(year_val, int) else None
    if online and (
        target_year is None
        or (online[:_YEAR_PREFIX_LEN].isdigit() and int(online[:_YEAR_PREFIX_LEN]) <= target_year)
    ):
        return online
    if pub:
        return pub
    if target_year is not None:
        return str(target_year)
    return online


def resolve_metric_cell(
    sheet_name: str,
    metric_name: str,
    value: Any,
    context: dict[str, Any],
) -> tuple[int | float | str, str | None]:
    """Return (cell_value, optional_provenance_comment) for one metric cell."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value, None
    if isinstance(value, str) and value in STATUS_TOKENS:
        if sheet_name == "PAPERS" and metric_name == "Self-citation rate (%)" and value == STATUS_NOT_APPLICABLE:
            return value, "Not applicable: zero classified incoming citations."
        if sheet_name == "PAPERS" and metric_name in {"Non-self citation count", "Self-citation count", "Self-citation rate (%)"}:
            return value, "Unavailable: classified same-universe citation graph not available."
        return value, "Not reported by connected providers."

    spec = METRIC_SPECS[sheet_name][metric_name]
    if sheet_name == "AUTHORS":
        if not context.get("resolved"):
            return STATUS_IDENTITY_UNRESOLVED, "Author identity unresolved or unlinked to an OpenAlex profile."
        if metric_name in _INVENTORY_REQUIRED_AUTHOR_METRICS:
            return STATUS_INSUFFICIENT_DATA, "Requires complete verified author publication inventory."
        return STATUS_INSUFFICIENT_DATA, "Not reported on the linked provider profile."

    if sheet_name == "PUBLICATIONS":
        if context.get("conference") and (
            metric_name in JOURNAL_ONLY_VENUE_METRICS or metric_name == "Two-year mean citedness"
        ):
            return (
                STATUS_NOT_APPLICABLE,
                "Not applicable: journal-only metric is not defined for conference series.",
            )
        if spec.missing_status == STATUS_LICENSE_RESTRICTED:
            return STATUS_LICENSE_RESTRICTED, "Not reported by connected providers for this venue."
        if context.get("preprint"):
            return (
                STATUS_NOT_APPLICABLE,
                "Not applicable: preprint repositories are not evaluated with journal/conference metrics.",
            )
        return spec.missing_status, "Not reported by connected providers for this venue."

    # PAPERS
    if metric_name == "RCR" and not context.get("has_pmid"):
        return STATUS_NOT_APPLICABLE, "Not applicable: work is not PubMed-indexed (no PMID)."
    if metric_name == "Publication-year citation percentile":
        return (
            STATUS_INSUFFICIENT_DATA,
            "Disabled: coarse OpenAlex all-field integer band lacks precision and discrimination.",
        )
    if metric_name == "Influential citation count":
        return (
            STATUS_NOT_PUBLICLY_REPORTED,
            "Semantic Scholar-specific indicator (distinct from OpenAlex Total citation count); "
            "not reported for this identifier (never replaced with 0).",
        )
    if metric_name in {"Non-self citation count", "Self-citation count", "Self-citation rate (%)"}:
        return STATUS_INSUFFICIENT_DATA, "Unavailable: classified same-universe citation graph not available."
    if metric_name in {"FWCI", "Field-normalized citation percentile"}:
        if context.get("preprint"):
            return STATUS_NOT_APPLICABLE, "Not applicable: preprint works are excluded from calibrated field normalization."
        if context.get("uncalibrated_work_type"):
            return STATUS_NOT_APPLICABLE, "Not applicable: editorial and book-review items are excluded from calibrated field normalization."
        return STATUS_NOT_PUBLICLY_REPORTED, "Not reported by OpenAlex for this work."
    return spec.missing_status, "Not reported by connected providers."
