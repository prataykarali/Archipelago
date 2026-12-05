"""Populate relational-v3 Sheets 8-13 (Author/Venue Bibliometrics and Evidence)."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

from .workbook_cells import clean_str, finite_float, resolve_status, safe_int, status_value
from .workbook_entities import WorkbookContext
from .workbook_schema import FORMULA_VERSION
from .workbook_sheets_evidence import populate_evidence_sheets


def _metric_pair(
    metrics: dict[str, Any], key: str, st: FieldStatus, *, as_float: bool = False
) -> Any:
    raw = finite_float(metrics.get(key)) if as_float else safe_int(metrics.get(key))
    val, _ = status_value(raw, st if raw is not None else FieldStatus.NOT_REPORTED)
    return val


def _populate_author_bibliometrics(
    add: Callable[[str, list[Any]], None], ctx: WorkbookContext
) -> None:
    for author in ctx.authors:
        aid = author["author_id"]
        obs_list = author["observations"] or [{}]
        seen_providers: set[str] = set()
        for obs in obs_list:
            prov = clean_str(obs.get("provider")) or "paper_metadata"
            if prov in seen_providers:
                continue
            seen_providers.add(prov)
            metrics = obs.get("metrics") or {}
            st = resolve_status(
                obs.get("enrichment_status") if obs else None,
                default=(
                    FieldStatus.ENRICHMENT_PENDING
                    if (author["openalex_id"] or author["semantic_scholar_id"] or author["orcid"])
                    else FieldStatus.IDENTITY_AMBIGUOUS
                ),
            )
            pub_yr = metrics.get("publications_by_year")
            cit_yr = metrics.get("citations_by_year") or metrics.get("counts_by_year")
            m_key = "m_quotient" if "m_quotient" in metrics else "m_index"
            pub_key = (
                "total_publications" if "total_publications" in metrics else "publication_count"
            )
            cit_key = "total_citations" if "total_citations" in metrics else "citation_count"
            first_yr_key = (
                "first_publication_year" if "first_publication_year" in metrics else "earliest_year"
            )
            career_key = (
                "career_duration_years" if "career_duration_years" in metrics else "career_duration"
            )
            verified_or_derived = st in {FieldStatus.VERIFIED, FieldStatus.DERIVED}
            first_c = (
                author["first_author_count"]
                if verified_or_derived
                else safe_int(metrics.get("first_author_count"))
            )
            last_c = (
                author["last_author_count"]
                if verified_or_derived
                else safe_int(metrics.get("last_author_count"))
            )
            corr_c = (
                author["corresponding_author_count"]
                if verified_or_derived
                else safe_int(metrics.get("corresponding_author_count"))
            )
            collab_c = (
                safe_int(metrics.get("distinct_collaborators"))
                if metrics.get("distinct_collaborators") is not None
                else (len(author["coauthor_ids"]) if author["coauthor_ids"] else None)
            )
            cov_val = (
                finite_float(metrics.get("coverage"))
                if isinstance(metrics.get("coverage"), (int, float))
                else None
            )
            add(
                "Author Bibliometrics",
                [
                    aid,
                    prov,
                    _metric_pair(metrics, "h_index", st),
                    _metric_pair(metrics, "i10_index", st),
                    _metric_pair(metrics, "i20_index", st),
                    _metric_pair(metrics, "i100_index", st),
                    _metric_pair(metrics, "g_index", st),
                    _metric_pair(metrics, m_key, st, as_float=True),
                    _metric_pair(metrics, "e_index", st, as_float=True),
                    _metric_pair(metrics, pub_key, st),
                    _metric_pair(metrics, cit_key, st),
                    _metric_pair(metrics, "mean_citations", st, as_float=True),
                    _metric_pair(metrics, "median_citations", st, as_float=True),
                    _metric_pair(metrics, "max_citations", st),
                    json.dumps(pub_yr, sort_keys=True) if pub_yr else None,
                    json.dumps(cit_yr, sort_keys=True) if cit_yr else None,
                    _metric_pair(metrics, "pubs_last_1y", st),
                    _metric_pair(metrics, "pubs_last_3y", st),
                    _metric_pair(metrics, "pubs_last_5y", st),
                    _metric_pair(metrics, "cits_last_1y", st),
                    _metric_pair(metrics, "cits_last_3y", st),
                    _metric_pair(metrics, "cits_last_5y", st),
                    _metric_pair(metrics, first_yr_key, st),
                    _metric_pair(metrics, career_key, st),
                    _metric_pair(metrics, "field_normalized_impact", st, as_float=True),
                    _metric_pair(metrics, "highly_cited_count", st),
                    _metric_pair(metrics, "highly_cited_threshold", st),
                    first_c,
                    last_c,
                    corr_c,
                    collab_c,
                    _metric_pair(metrics, "international_collaborations", st),
                    clean_str(metrics.get("formula_version")) or FORMULA_VERSION,
                    safe_int(metrics.get("inventory_size")),
                    safe_int(metrics.get("expected_size")),
                    cov_val,
                    clean_str(metrics.get("completeness_status") or metrics.get("coverage")),
                    clean_str(metrics.get("time_window")),
                    st.value,
                    clean_str(obs.get("retrieved_at") or ctx.retrieved_at),
                ],
            )


def _populate_venue_bibliometrics(
    add: Callable[[str, list[Any]], None], ctx: WorkbookContext
) -> None:
    for venue in ctx.venues:
        det = venue["details"]
        prov = clean_str(det.get("provider")) or "paper_metadata"
        base_st = FieldStatus.VERIFIED if det else FieldStatus.NOT_REPORTED
        oa_2yr, oa_2yr_st = status_value(
            finite_float(det.get("openalex_2yr_mean_citedness")),
            FieldStatus.VERIFIED
            if det.get("openalex_2yr_mean_citedness") is not None
            else FieldStatus.NOT_REPORTED,
        )
        lic_default = resolve_status(
            det.get("licensed_metrics_status"), default=FieldStatus.LICENSE_RESTRICTED
        )
        raw_jif = det.get("official_jif") if "official_jif" in det else det.get("impact_factor")
        jif_num = finite_float(raw_jif)
        jif_val, jif_st = status_value(
            jif_num,
            det.get("official_jif_status")
            or (
                FieldStatus.VERIFIED
                if jif_num is not None and lic_default != FieldStatus.LICENSE_RESTRICTED
                else lic_default
            ),
        )
        jif5_num = finite_float(det.get("five_year_jif"))
        jif5_val, jif5_st = status_value(
            jif5_num,
            det.get("five_year_jif_status")
            or (
                FieldStatus.VERIFIED
                if jif5_num is not None and lic_default != FieldStatus.LICENSE_RESTRICTED
                else lic_default
            ),
        )
        raw_cs = det.get("citescore") if "citescore" in det else det.get("CiteScore")
        cs_num = finite_float(raw_cs)
        cs_val, cs_st = status_value(
            cs_num,
            det.get("citescore_status")
            or (
                FieldStatus.VERIFIED
                if cs_num is not None and lic_default != FieldStatus.LICENSE_RESTRICTED
                else lic_default
            ),
        )
        sjr_num = finite_float(det.get("sjr"))
        sjr_val, sjr_st = status_value(
            sjr_num,
            det.get("sjr_status")
            or (
                FieldStatus.VERIFIED
                if sjr_num is not None and lic_default != FieldStatus.LICENSE_RESTRICTED
                else lic_default
            ),
        )
        snip_num = finite_float(det.get("snip"))
        snip_val, snip_st = status_value(
            snip_num,
            det.get("snip_status")
            or (
                FieldStatus.VERIFIED
                if snip_num is not None and lic_default != FieldStatus.LICENSE_RESTRICTED
                else lic_default
            ),
        )
        gs_h5, gs_st = status_value(
            safe_int(det.get("gs_h5_index")),
            det.get("gs_metrics_status") or FieldStatus.SOURCE_UNAVAILABLE,
        )
        gs_med, _ = status_value(
            safe_int(det.get("gs_h5_median")),
            det.get("gs_metrics_status") or FieldStatus.SOURCE_UNAVAILABLE,
        )
        core_val = clean_str(det.get("core_classification") or det.get("core_rank"))
        core_st = resolve_status(
            det.get("core_status"), value=core_val, default=FieldStatus.NOT_REPORTED
        ).value
        acc_val, acc_st = status_value(
            finite_float(det.get("acceptance_rate")),
            det.get("acceptance_rate_status") or FieldStatus.NOT_REPORTED,
        )
        add(
            "Venue Bibliometrics",
            [
                venue["venue_id"],
                prov,
                _metric_pair(det, "works_count", base_st),
                _metric_pair(det, "cited_by_count", base_st),
                _metric_pair(det, "h_index", base_st),
                _metric_pair(det, "i10_index", base_st),
                oa_2yr,
                oa_2yr_st,
                jif_val,
                jif_st,
                jif5_val,
                jif5_st,
                cs_val,
                cs_st,
                sjr_val,
                sjr_st,
                snip_val,
                snip_st,
                clean_str(det.get("sjr_quartile")),
                clean_str(det.get("sjr_subject_category")),
                safe_int(det.get("sjr_year")),
                clean_str(det.get("jcr_quartile")),
                clean_str(det.get("jcr_subject_category")),
                safe_int(det.get("jcr_year")),
                gs_h5,
                gs_med,
                gs_st,
                core_val,
                core_st,
                acc_val,
                safe_int(det.get("acceptance_edition_year")),
                acc_st,
                lic_default.value,
                clean_str(det.get("retrieved_at") or ctx.retrieved_at),
            ],
        )


def populate_detail_sheets(add: Callable[[str, list[Any]], None], ctx: WorkbookContext) -> None:
    """Populate relational-v3 Sheets 8-13."""
    _populate_author_bibliometrics(add, ctx)
    _populate_venue_bibliometrics(add, ctx)
    populate_evidence_sheets(add, ctx)
