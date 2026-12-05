"""Provider health normalization and discovery waterfall telemetry."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

MAX_PROVIDER_ERRORS_PER_ROW = 5


def build_provider_health(
    sources_out: list[dict[str, Any]],
    enrichment_audit: dict[str, Any],
    *,
    recorded_at: str | None = None,
) -> list[dict[str, Any]]:
    """Build normalized discovery and enrichment provider health rows."""
    health: list[dict[str, Any]] = []
    ts = recorded_at or datetime.now(UTC).isoformat()
    for src in sources_out:
        st = src.get("field_status") or src.get("status") or FieldStatus.SOURCE_UNAVAILABLE.value
        rl = bool(src.get("rate_limited"))
        health.append(
            {
                "stage": "discovery",
                "scope_type": "discovery",
                "provider": src.get("source"),
                "status": st,
                "health_status": st,
                "http_status": src.get("http_status"),
                "http_or_error_code": src.get("http_status") or src.get("error_code"),
                "rate_limited": rl,
                "error": src.get("error"),
                "issue_summary": src.get("error") or f"records={src.get('record_count', 0)}",
                "record_count": src.get("record_count", 0),
                "successes": src.get("record_count", 0),
                "retry_eligible": (
                    rl or st in {FieldStatus.RATE_LIMITED.value, FieldStatus.FETCH_FAILED.value}
                ),
                "recorded_at": ts,
            }
        )
    for prov, stats in (enrichment_audit.get("providers") or {}).items():
        failures = stats.get("failures") or []
        attempts = stats.get("attempts", 0)
        if attempts or failures:
            st = (
                FieldStatus.RATE_LIMITED.value
                if any("429" in str(f.get("error", "")) for f in failures if isinstance(f, dict))
                else (
                    FieldStatus.PARTIAL_COVERAGE.value if failures else FieldStatus.VERIFIED.value
                )
            )
            health.append(
                {
                    "stage": "stage2_enrichment",
                    "scope_type": "enrichment",
                    "provider": prov,
                    "status": st,
                    "health_status": st,
                    "attempts": attempts,
                    "successes": stats.get("successes", 0),
                    "failure_count": len(failures),
                    "pending_count": len(failures),
                    "errors": failures[:MAX_PROVIDER_ERRORS_PER_ROW],
                    "issue_summary": "; ".join(
                        str(f.get("error") if isinstance(f, dict) else f)
                        for f in failures[:MAX_PROVIDER_ERRORS_PER_ROW]
                    )
                    or "No enrichment errors recorded",
                    "retry_eligible": bool(failures),
                    "recorded_at": ts,
                }
            )
    return health


def build_waterfall_selection(
    engine: Any,
    selected: list[dict[str, Any]],
    sources_out: list[dict[str, Any]],
    enrichment_audit: dict[str, Any],
    rel_eligible_by_prov: dict[str, int],
    rel_rejected_by_prov: dict[str, dict[str, int]],
) -> dict[str, Any]:
    """Assemble per-provider candidate waterfall & source contribution telemetry."""
    selected_primary_by_prov: dict[str, int] = {}
    source_contributions: dict[str, int] = {}
    for row in selected:
        psrc = str(row.get("source") or "unknown")
        selected_primary_by_prov[psrc] = selected_primary_by_prov.get(psrc, 0) + 1
        seen_provs = {
            p.get("source_type") for p in (row.get("provenance") or []) if p.get("source_type")
        }
        for sp in seen_provs:
            source_contributions[sp] = source_contributions.get(sp, 0) + 1

    selection = dict(getattr(engine, "last_selection", {}) or {})
    waterfall = dict(selection.get("waterfall") or {})
    for prov, w in waterfall.items():
        w["relevance_eligible"] = rel_eligible_by_prov.get(prov, 0)
        w["relevance_rejected"] = rel_rejected_by_prov.get(prov, {})
        w["selected_primary"] = selected_primary_by_prov.get(prov, 0)
        w["secondary_metadata_matches"] = enrichment_audit["secondary_matches"].get(prov, 0)
        audit_p = enrichment_audit["providers"].get(prov) or {}
        w["enrichment_attempts"] = audit_p.get("attempts", 0)
        w["enrichment_successes"] = audit_p.get("successes", 0)
        w["enrichment_failures"] = audit_p.get("failures", [])
        w["exported_provenance_count"] = source_contributions.get(prov, 0)
    selection["waterfall"] = waterfall
    selection["source_contributions"] = source_contributions
    selection["final_returned_count"] = len(selected)
    selection["rate_limits_encountered"] = [
        s["source"] for s in sources_out if s.get("rate_limited")
    ]
    return selection
