"""Populate Sheet 14 (Provider Health & Errors) and Reference Tabs 15-16."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

from .workbook_cells import clean_str, resolve_status, safe_int
from .workbook_dictionary import build_data_dictionary_rows
from .workbook_entities import WorkbookContext
from .workbook_metrics import METRIC_DEFINITIONS_ROWS


def populate_health_and_reference_sheets(
    add: Callable[[str, list[Any]], None],
    run: dict[str, Any],
    ctx: WorkbookContext,
) -> None:
    """Populate Provider Health & Errors, Data Dictionary, and Metric Definitions."""
    for src in run.get("sources") or []:
        if not isinstance(src, dict):
            continue
        raw_status = clean_str(src.get("status")) or FieldStatus.SOURCE_UNAVAILABLE.value
        mapped_status = (
            raw_status
            if raw_status in {"live", "live_partial", "live_empty"}
            else resolve_status(raw_status, default=FieldStatus.SOURCE_UNAVAILABLE).value
        )
        add(
            "Provider Health & Errors",
            [
                clean_str(src.get("source")) or "unknown",
                "discovery",
                ctx.run_id,
                mapped_status,
                clean_str(src.get("http_status") or src.get("error_code")),
                clean_str(src.get("error") or f"records={src.get('record_count', 0)}"),
                safe_int(src.get("attempts")),
                safe_int(src.get("record_count")),
                0,
                mapped_status in {FieldStatus.RATE_LIMITED.value, FieldStatus.FETCH_FAILED.value},
                ctx.retrieved_at,
            ],
        )

    audit_providers = ((run.get("enrichment_audit") or {}).get("providers")) or {}
    for prov, stats in audit_providers.items():
        if not isinstance(stats, dict):
            continue
        failures = stats.get("failures") or []
        if not failures:
            add(
                "Provider Health & Errors",
                [
                    prov,
                    "enrichment",
                    ctx.run_id,
                    "live",
                    None,
                    "No enrichment errors recorded",
                    safe_int(stats.get("attempts")),
                    safe_int(stats.get("successes")),
                    0,
                    False,
                    ctx.retrieved_at,
                ],
            )
            continue
        for fail in failures:
            err = clean_str(fail.get("error") if isinstance(fail, dict) else fail) or "fetch_failed"
            st = (
                FieldStatus.RATE_LIMITED.value
                if "429" in err or "rate" in err.casefold()
                else FieldStatus.FETCH_FAILED.value
            )
            add(
                "Provider Health & Errors",
                [
                    prov,
                    "enrichment",
                    clean_str(fail.get("entity_id") if isinstance(fail, dict) else None)
                    or ctx.run_id,
                    st,
                    clean_str(fail.get("http_status") if isinstance(fail, dict) else None),
                    err,
                    safe_int(stats.get("attempts")),
                    safe_int(stats.get("successes")),
                    1,
                    True,
                    ctx.retrieved_at,
                ],
            )

    seen_health_keys = {
        (clean_str(src.get("source")) or "unknown", "discovery")
        for src in (run.get("sources") or [])
        if isinstance(src, dict)
    } | {(prov, "enrichment") for prov, stats in audit_providers.items() if isinstance(stats, dict)}

    for entry in run.get("provider_health") or []:
        if not isinstance(entry, dict):
            continue
        scope = clean_str(entry.get("scope_type") or entry.get("stage")) or "enrichment"
        prov_name = clean_str(entry.get("provider")) or "unknown"
        if (prov_name, scope) in seen_health_keys or (
            scope == "stage2_enrichment" and (prov_name, "enrichment") in seen_health_keys
        ):
            continue
        add(
            "Provider Health & Errors",
            [
                prov_name,
                scope,
                clean_str(entry.get("entity_id")) or ctx.run_id,
                resolve_status(
                    entry.get("health_status") or entry.get("status"),
                    default=FieldStatus.SOURCE_UNAVAILABLE,
                ).value,
                clean_str(entry.get("http_or_error_code") or entry.get("http_status")),
                clean_str(entry.get("issue_summary") or entry.get("error")),
                safe_int(entry.get("attempts")),
                safe_int(entry.get("successes")),
                safe_int(entry.get("pending_count")),
                bool(entry.get("retry_eligible", True)),
                clean_str(entry.get("recorded_at")) or ctx.retrieved_at,
            ],
        )

    for queued in run.get("enrichment_queue") or []:
        eid = (
            queued.get("entity_id") or queued.get("author_id")
            if isinstance(queued, dict)
            else queued
        )
        prov = queued.get("provider") if isinstance(queued, dict) else "author_queue"
        add(
            "Provider Health & Errors",
            [
                clean_str(prov) or "author_queue",
                "author_queue",
                clean_str(eid) or ctx.run_id,
                FieldStatus.ENRICHMENT_PENDING.value,
                None,
                "Queued for deferred author enrichment",
                0,
                0,
                1,
                True,
                ctx.retrieved_at,
            ],
        )

    for paper in ctx.papers:
        pid = str(paper["paper_id"])
        if paper.get("retraction_status") is True:
            add(
                "Provider Health & Errors",
                [
                    clean_str(paper.get("source")) or "provider",
                    "paper_field",
                    pid,
                    FieldStatus.VERIFIED.value,
                    "retracted",
                    "Provider marked work retracted",
                    None,
                    None,
                    0,
                    False,
                    ctx.retrieved_at,
                ],
            )
        for match in paper.get("identity_review") or []:
            add(
                "Provider Health & Errors",
                [
                    clean_str(paper.get("source")) or "provider",
                    "paper_field",
                    pid,
                    FieldStatus.IDENTITY_AMBIGUOUS.value,
                    "ambiguous_identity",
                    clean_str(match),
                    None,
                    None,
                    1,
                    True,
                    ctx.retrieved_at,
                ],
            )

    counts = {
        "papers": len(ctx.papers),
        "authors": len(ctx.authors),
        "venues": len(ctx.venues),
        "institutions": len(ctx.institutions),
        "enrichment_pending": ctx.enrichment_pending_count,
    }
    for row in build_data_dictionary_rows(ctx.run_id, ctx.topic, ctx.retrieved_at, counts):
        add("Data Dictionary", row)

    for metric_row in METRIC_DEFINITIONS_ROWS:
        add("Metric Definitions", list(metric_row))
