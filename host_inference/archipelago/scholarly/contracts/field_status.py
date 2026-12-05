"""Unified 13-status provenance and missing-data contract for scholarly fields."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
import math
from typing import Any

COVERAGE_ROUND_DIGITS = 4
_UNSET: Any = object()


class FieldStatus(StrEnum):
    """Explicit lifecycle and provenance status for every enriched field."""

    VERIFIED = "VERIFIED"
    DERIVED = "DERIVED"
    PARTIAL_COVERAGE = "PARTIAL_COVERAGE"
    ENRICHMENT_PENDING = "ENRICHMENT_PENDING"
    NOT_REPORTED = "NOT_REPORTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    PROVIDER_UNSUPPORTED = "PROVIDER_UNSUPPORTED"
    LICENSE_RESTRICTED = "LICENSE_RESTRICTED"
    RATE_LIMITED = "RATE_LIMITED"
    FETCH_FAILED = "FETCH_FAILED"
    IDENTITY_AMBIGUOUS = "IDENTITY_AMBIGUOUS"
    CONFLICTING_SOURCES = "CONFLICTING_SOURCES"


ZERO_ALLOWED_STATUSES: frozenset[FieldStatus] = frozenset(
    {FieldStatus.VERIFIED, FieldStatus.DERIVED}
)
VALUE_CARRYING_STATUSES: frozenset[FieldStatus] = frozenset(
    {
        FieldStatus.VERIFIED,
        FieldStatus.DERIVED,
        FieldStatus.PARTIAL_COVERAGE,
        FieldStatus.CONFLICTING_SOURCES,
    }
)
MISSING_PLACEHOLDER_STRINGS: frozenset[str] = frozenset(
    {
        "",
        "-",
        "—",
        "--",
        "n/a",
        "na",
        "none",
        "null",
        "unknown",
        "not reported",
        "not available",
        "provider_field_absent",
    }
)
PROVENANCE_KEYS: tuple[str, ...] = (
    "provider",
    "source_id",
    "source_url",
    "retrieval_timestamp",
    "reporting_year",
    "method",
    "formula_name",
    "formula_version",
    "formula_inputs",
    "inventory_size",
    "expected_size",
    "coverage",
    "completeness_status",
    "time_window",
)
LEGACY_STATUS_MAP: dict[str, FieldStatus] = {
    "observed": FieldStatus.VERIFIED,
    "verified": FieldStatus.VERIFIED,
    "quote_matched": FieldStatus.VERIFIED,
    "abstract_quote_matched": FieldStatus.VERIFIED,
    "derived": FieldStatus.DERIVED,
    "computed": FieldStatus.DERIVED,
    "inferred": FieldStatus.PARTIAL_COVERAGE,
    "partial": FieldStatus.PARTIAL_COVERAGE,
    "partial_coverage": FieldStatus.PARTIAL_COVERAGE,
    "pending": FieldStatus.ENRICHMENT_PENDING,
    "enrichment_pending": FieldStatus.ENRICHMENT_PENDING,
    "unknown": FieldStatus.NOT_REPORTED,
    "not_reported": FieldStatus.NOT_REPORTED,
    "not_available": FieldStatus.NOT_REPORTED,
    "provider_field_absent": FieldStatus.NOT_REPORTED,
    "not_applicable": FieldStatus.NOT_APPLICABLE,
    "source_unavailable": FieldStatus.SOURCE_UNAVAILABLE,
    "unavailable": FieldStatus.SOURCE_UNAVAILABLE,
    "provider_unsupported": FieldStatus.PROVIDER_UNSUPPORTED,
    "unsupported": FieldStatus.PROVIDER_UNSUPPORTED,
    "license_restricted": FieldStatus.LICENSE_RESTRICTED,
    "rate_limited": FieldStatus.RATE_LIMITED,
    "fetch_failed": FieldStatus.FETCH_FAILED,
    "failed": FieldStatus.FETCH_FAILED,
    "identity_ambiguous": FieldStatus.IDENTITY_AMBIGUOUS,
    "ambiguous": FieldStatus.IDENTITY_AMBIGUOUS,
    "conflicting_sources": FieldStatus.CONFLICTING_SOURCES,
    "conflict": FieldStatus.CONFLICTING_SOURCES,
}


@dataclass(frozen=True)
class FieldProvenance:
    """Complete provenance and completeness metadata for a single observation."""

    provider: str | None = None
    source_id: str | None = None
    source_url: str | None = None
    retrieval_timestamp: str | None = None
    reporting_year: int | None = None
    method: str | None = None
    formula_name: str | None = None
    formula_version: str | None = None
    formula_inputs: dict[str, Any] | None = None
    inventory_size: int | None = None
    expected_size: int | None = None
    coverage: float | None = None
    completeness_status: str | None = None
    time_window: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize all 14 provenance pointer keys into a JSON-safe dictionary."""
        return {
            "provider": self.provider,
            "source_id": self.source_id,
            "source_url": self.source_url,
            "retrieval_timestamp": self.retrieval_timestamp,
            "reporting_year": self.reporting_year,
            "method": self.method,
            "formula_name": self.formula_name,
            "formula_version": self.formula_version,
            "formula_inputs": self.formula_inputs,
            "inventory_size": self.inventory_size,
            "expected_size": self.expected_size,
            "coverage": self.coverage,
            "completeness_status": self.completeness_status,
            "time_window": self.time_window,
        }


@dataclass(frozen=True)
class FieldObservationRecord:
    """Value paired with an explicit 13-state FieldStatus and FieldProvenance."""

    value: Any
    status: FieldStatus
    provenance: FieldProvenance

    def to_dict(self) -> dict[str, Any]:
        """Return a flat observation payload with value, status, and 14 provenance keys."""
        return {
            "value": self.value,
            "status": self.status.value,
            **self.provenance.to_dict(),
        }


def is_missing_placeholder(value: Any) -> bool:
    """Return True when value is None, non-finite float, empty container, or placeholder."""
    if value is None:
        return True
    if isinstance(value, float) and not math.isfinite(value):
        return True
    if isinstance(value, str):
        return value.strip().casefold() in MISSING_PLACEHOLDER_STRINGS
    if isinstance(value, (list, dict, set, tuple)):
        return len(value) == 0
    return False


def sanitize_field_value(value: Any, status: FieldStatus) -> Any:
    """Preserve 0/0.0 only for VERIFIED/DERIVED and drop placeholders/unverified values."""
    if status not in VALUE_CARRYING_STATUSES:
        return None
    if is_missing_placeholder(value):
        return None
    if not isinstance(value, bool) and isinstance(value, (int, float)) and value == 0:
        return value if status in ZERO_ALLOWED_STATUSES else None
    return value


def normalize_legacy_status(
    raw_status: str | FieldStatus | None,
    *,
    value: Any = _UNSET,
    has_verified_evidence: bool = False,
    default: FieldStatus = FieldStatus.NOT_REPORTED,
) -> FieldStatus:
    """Map legacy contract or enum status strings into the canonical 13 FieldStatus values."""
    if isinstance(raw_status, FieldStatus):
        mapped = raw_status
    elif isinstance(raw_status, str):
        normalized = raw_status.strip()
        upper = normalized.upper()
        try:
            mapped = FieldStatus(upper)
        except ValueError:
            mapped = LEGACY_STATUS_MAP.get(normalized.casefold(), default)
        if (
            normalized.casefold() == "inferred"
            and has_verified_evidence
            and value is not _UNSET
            and not is_missing_placeholder(value)
        ):
            mapped = FieldStatus.VERIFIED
    else:
        mapped = default

    if value is not _UNSET and is_missing_placeholder(value) and mapped in ZERO_ALLOWED_STATUSES:
        return FieldStatus.NOT_REPORTED
    return mapped


def build_field_observation(
    value: Any,
    status: FieldStatus | str,
    *,
    provider: str | None = None,
    source_id: str | None = None,
    source_url: str | None = None,
    retrieval_timestamp: str | None = None,
    reporting_year: int | None = None,
    method: str | None = None,
    formula_name: str | None = None,
    formula_version: str | None = None,
    formula_inputs: dict[str, Any] | None = None,
    inventory_size: int | None = None,
    expected_size: int | None = None,
    coverage: float | None = None,
    completeness_status: str | None = None,
    time_window: str | None = None,
    has_verified_evidence: bool = False,
) -> FieldObservationRecord:
    """Construct a sanitized, provenance-complete FieldObservationRecord."""
    resolved_status = normalize_legacy_status(
        status,
        value=value,
        has_verified_evidence=has_verified_evidence,
    )
    cleaned_value = sanitize_field_value(value, resolved_status)
    computed_coverage = coverage if coverage is not None and math.isfinite(coverage) else None
    if (
        computed_coverage is None
        and inventory_size is not None
        and expected_size is not None
        and expected_size > 0
    ):
        computed_coverage = round(inventory_size / expected_size, COVERAGE_ROUND_DIGITS)
    timestamp = retrieval_timestamp
    if timestamp is None and cleaned_value is not None:
        timestamp = datetime.now(UTC).isoformat()
    provenance = FieldProvenance(
        provider=provider,
        source_id=source_id,
        source_url=source_url,
        retrieval_timestamp=timestamp,
        reporting_year=reporting_year,
        method=method,
        formula_name=formula_name,
        formula_version=formula_version,
        formula_inputs=formula_inputs,
        inventory_size=inventory_size,
        expected_size=expected_size,
        coverage=computed_coverage,
        completeness_status=completeness_status,
        time_window=time_window,
    )
    return FieldObservationRecord(
        value=cleaned_value,
        status=resolved_status,
        provenance=provenance,
    )
