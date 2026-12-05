"""Populate relational-v3 Sheets 10-13 (Methods, Artifacts, Grants, Provenance)."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

from .workbook_cells import clean_str, finite_float, resolve_status, safe_int, status_value
from .workbook_entities import WorkbookContext

REPRO_ARTIFACT_TYPES: tuple[tuple[str, str], ...] = (
    ("code_repo_urls", "code_repo"),
    ("dataset_repo_urls", "dataset_repo"),
    ("checkpoint_urls", "checkpoint"),
    ("checkpoints", "checkpoint"),
    ("experimental_details_url", "config_hyperparameters"),
    ("supplementary_material", "supplementary_material"),
)

INTEGRITY_ARTIFACT_KEYS: tuple[tuple[str, str], ...] = (
    ("dataset_doi", "dataset_doi"),
    ("coi_declaration", "coi_declaration"),
    ("retraction_status", "retraction_notice"),
    ("correction_status", "correction_notice"),
    ("eoc_status", "eoc_notice"),
    ("peer_review_status", "peer_review_record"),
)

SCIENTIFIC_CATEGORIES: tuple[str, ...] = (
    "problem",
    "objective",
    "research_question",
    "hypothesis",
    "methodology",
    "model_architecture",
    "algorithm",
    "theoretical_contribution",
    "claimed_novelty",
    "dataset",
    "benchmark",
    "baseline",
    "evaluation_metric",
    "reported_result",
    "statistical_significance",
    "ablation",
    "compute_hardware",
    "parameter_count",
    "training_time",
    "inference_latency",
    "limitation",
    "failure_case",
    "future_direction",
)


def _populate_paper_methods(
    add: Callable[[str, list[Any]], None], paper: dict[str, Any], pid: str, ret: str | None
) -> None:
    for item in paper.get("verified_extractions") or []:
        if not isinstance(item, dict):
            continue
        verified = bool(item.get("independently_verified"))
        kind = clean_str(item.get("claim_kind")) or (
            "independently_verified" if verified else "reported_claim"
        )
        add(
            "Methods and Datasets",
            [
                pid,
                clean_str(item.get("field") or item.get("group")) or "methodology",
                clean_str(item.get("value") or item.get("name")),
                clean_str(item.get("normalized_value") or item.get("value")),
                kind,
                verified,
                clean_str(item.get("evidence_text")),
                clean_str(item.get("section") or item.get("pdf_page")),
                clean_str(item.get("pdf_sha256")),
                finite_float(item.get("extraction_confidence")),
                clean_str(item.get("extraction_method") or "slm_quote_match"),
                resolve_status(
                    item.get("field_status") or item.get("verification_status"),
                    default=FieldStatus.VERIFIED,
                ).value,
                clean_str(item.get("source_url") or paper.get("url")),
                ret,
            ],
        )

    sci = paper.get("scientific_metadata") or {}
    if isinstance(sci, dict):
        for cat in SCIENTIFIC_CATEGORIES:
            entries = sci.get(cat)
            if not entries:
                continue
            for entry in entries if isinstance(entries, list) else [entries]:
                val = entry.get("name") or entry.get("value") if isinstance(entry, dict) else entry
                if not clean_str(val):
                    continue
                is_d = isinstance(entry, dict)
                verified = bool(entry.get("independently_verified")) if is_d else False
                add(
                    "Methods and Datasets",
                    [
                        pid,
                        cat,
                        clean_str(val),
                        clean_str(val),
                        clean_str(entry.get("claim_kind")) if is_d else "reported_claim",
                        verified,
                        clean_str(entry.get("evidence_text")) if is_d else None,
                        clean_str(entry.get("location") or entry.get("section")) if is_d else None,
                        clean_str(entry.get("pdf_sha256")) if is_d else None,
                        finite_float(entry.get("confidence")) if is_d else None,
                        clean_str(entry.get("extraction_method"))
                        if is_d
                        else "full_text_extraction",
                        FieldStatus.VERIFIED.value,
                        clean_str(paper.get("url")),
                        ret,
                    ],
                )

    for field, cat in (
        ("methods", "methodology"),
        ("datasets", "dataset"),
        ("evaluation_metrics", "evaluation_metric"),
        ("benchmark_performance", "reported_result"),
    ):
        for item in paper.get(field) or []:
            name = item.get("name") if isinstance(item, dict) else item
            if not clean_str(name):
                continue
            ev = (
                clean_str(item.get("evidence") or item.get("exact_evidence"))
                if isinstance(item, dict)
                else None
            )
            loc = clean_str(item.get("location")) if isinstance(item, dict) else None
            add(
                "Methods and Datasets",
                [
                    pid,
                    cat,
                    clean_str(name),
                    clean_str(name),
                    "reported_claim",
                    False,
                    ev,
                    loc,
                    None,
                    None,
                    "abstract_evidence",
                    FieldStatus.VERIFIED.value,
                    clean_str(paper.get("url")),
                    ret,
                ],
            )

    for claim in paper.get("claims") or []:
        if not isinstance(claim, dict):
            continue
        add(
            "Methods and Datasets",
            [
                pid,
                clean_str(claim.get("claim_type")) or "claim",
                clean_str(claim.get("normalized_value")),
                clean_str(claim.get("normalized_value")),
                clean_str(claim.get("claim_kind")) or "reported_claim",
                bool(claim.get("independently_verified")),
                clean_str(claim.get("exact_evidence")),
                clean_str(claim.get("location")),
                None,
                finite_float(claim.get("confidence")),
                clean_str(claim.get("extraction_method")),
                resolve_status(claim.get("status"), default=FieldStatus.VERIFIED).value,
                clean_str(claim.get("source_url") or paper.get("url")),
                clean_str(claim.get("reviewed_at") or ret),
            ],
        )


def _populate_paper_provenance(
    add: Callable[[str, list[Any]], None],
    paper: dict[str, Any],
    pid: str,
    prov: str,
    ret: str | None,
) -> None:
    for fname, rec in (paper.get("field_statuses") or {}).items():
        if isinstance(rec, dict):
            raw_val = rec.get("value")
            sanitized_val, st_str = status_value(raw_val, rec)
            f_inputs = (
                json.dumps(rec.get("formula_inputs"), sort_keys=True)
                if rec.get("formula_inputs")
                else None
            )
            add(
                "Provenance and Field Status",
                [
                    "paper",
                    pid,
                    fname,
                    clean_str(sanitized_val) if sanitized_val is not None else None,
                    st_str,
                    clean_str(rec.get("provider")) or prov,
                    clean_str(rec.get("source_id")),
                    clean_str(rec.get("source_url")),
                    clean_str(rec.get("retrieval_timestamp") or ret),
                    safe_int(rec.get("reporting_year")),
                    clean_str(rec.get("method")),
                    clean_str(rec.get("formula_name")),
                    clean_str(rec.get("formula_version")),
                    f_inputs,
                    safe_int(rec.get("inventory_size")),
                    safe_int(rec.get("expected_size")),
                    finite_float(rec.get("coverage")),
                    clean_str(rec.get("completeness_status")),
                    clean_str(rec.get("time_window")),
                ],
            )
        else:
            st = resolve_status(rec)
            add(
                "Provenance and Field Status",
                [
                    "paper",
                    pid,
                    fname,
                    None,
                    st.value,
                    prov,
                    None,
                    clean_str(paper.get("url")),
                    ret,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                ],
            )
    for src in paper.get("provenance") or []:
        if not isinstance(src, dict):
            continue
        ctype = clean_str(src.get("contribution_type"))
        add(
            "Provenance and Field Status",
            [
                "paper",
                pid,
                ctype or "discovery",
                clean_str(src.get("source_record_id")),
                FieldStatus.VERIFIED.value,
                clean_str(src.get("source_type")) or prov,
                clean_str(src.get("source_record_id")),
                clean_str(src.get("source_url")),
                clean_str(src.get("fetched_at") or ret),
                None,
                ctype,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            ],
        )


def populate_evidence_sheets(add: Callable[[str, list[Any]], None], ctx: WorkbookContext) -> None:
    """Populate Methods and Datasets, Research Artifacts, Funding and Grants, Provenance."""
    for paper in ctx.papers:
        pid = str(paper["paper_id"])
        prov = clean_str(paper.get("citation_provider") or paper.get("source")) or "provider"
        ret = clean_str(paper.get("retrieved_at") or ctx.retrieved_at)
        _populate_paper_methods(add, paper, pid, ret)

        repro = paper.get("reproducibility_integrity") or {}
        for key, atype in REPRO_ARTIFACT_TYPES:
            vals = paper.get(key) or repro.get(key)
            if not vals:
                continue
            for val in vals if isinstance(vals, list) else [vals]:
                if not clean_str(val):
                    continue
                add(
                    "Research Artifacts",
                    [
                        pid,
                        atype,
                        clean_str(val),
                        "available",
                        clean_str(repro.get("artifact_licenses") or paper.get("license")),
                        clean_str(repro.get("hyperparameters_seeds_hardware")),
                        clean_str(repro.get("reproduction_instructions")),
                        clean_str(paper.get("retraction_status")),
                        FieldStatus.VERIFIED.value,
                        prov,
                        ret,
                    ],
                )
        for key, atype in INTEGRITY_ARTIFACT_KEYS:
            val = repro.get(key) if repro.get(key) is not None else paper.get(key)
            if val is not None and clean_str(val) is not None:
                add(
                    "Research Artifacts",
                    [
                        pid,
                        atype,
                        clean_str(val),
                        "reported",
                        clean_str(repro.get("artifact_licenses")),
                        clean_str(repro.get("hyperparameters_seeds_hardware")),
                        clean_str(repro.get("reproduction_instructions")),
                        clean_str(val),
                        FieldStatus.VERIFIED.value,
                        prov,
                        ret,
                    ],
                )

        for grant in (paper.get("grants") or []) + (repro.get("funding_grants") or []):
            if not isinstance(grant, dict):
                continue
            add(
                "Funding and Grants",
                [
                    pid,
                    clean_str(grant.get("funder_name")),
                    clean_str(grant.get("funder_id") or grant.get("funder_id_or_doi")),
                    clean_str(grant.get("award_id")),
                    clean_str(grant.get("grant_title")),
                    clean_str(grant.get("grant_country")),
                    resolve_status(grant.get("field_status"), default=FieldStatus.VERIFIED).value,
                    clean_str(grant.get("provider")) or prov,
                    ret,
                ],
            )
        _populate_paper_provenance(add, paper, pid, prov, ret)
