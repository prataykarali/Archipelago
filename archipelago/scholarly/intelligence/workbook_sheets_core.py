"""Populate relational-v3 Sheets 1-5 (Papers, Authors, Paper-Author, Venues, Institutions)."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from archipelago.scholarly.contracts.field_status import (
    FieldStatus,
    is_missing_placeholder,
)
from archipelago.scholarly.contracts.okf_v2_fields import OKF_SEMANTIC_RELATIONS

from .graph import venue_key
from .workbook_cells import (
    clean_join,
    clean_str,
    parse_date_cell,
    resolve_status,
    safe_int,
    status_value,
)
from .workbook_entities import WorkbookContext, paper_year
from .workbook_sheets_citations import populate_citation_sheets


def _okf_summary(paper: dict[str, Any]) -> str | None:
    rel = paper.get("okf_relevance")
    if isinstance(rel, dict) and rel:
        parts = [f"{k}={rel[k]}" for k in sorted(OKF_SEMANTIC_RELATIONS) if rel.get(k)]
        if parts:
            return "; ".join(parts)
    rels = paper.get("relations")
    if isinstance(rels, list) and rels:
        parts = [
            f"{r.get('relation_type')}:{r.get('target_id') or r.get('target') or ''}"
            for r in rels
            if isinstance(r, dict) and r.get("relation_type")
        ]
        if parts:
            return "; ".join(parts)
    return None


def populate_core_sheets(add: Callable[[str, list[Any]], None], ctx: WorkbookContext) -> None:
    """Populate relational-v3 Sheets 1-7."""
    for idx, paper in enumerate(ctx.papers, 1):
        pid = str(paper["paper_id"])
        ids = paper.get("identifiers") or {}
        smeta = paper.get("source_metadata") or {}
        fstatuses = paper.get("field_statuses") or {}
        repro = paper.get("reproducibility_integrity") or {}
        vid = venue_key(paper)
        raw_cit = paper.get("citation_count")
        cit_status_raw = fstatuses.get("citation_count") or (
            FieldStatus.VERIFIED if raw_cit is not None else FieldStatus.NOT_REPORTED
        )
        cit_val, cit_status = status_value(safe_int(raw_cit), cit_status_raw)
        ref_val, _ = status_value(
            safe_int(paper.get("reference_count")),
            fstatuses.get("reference_count")
            or (
                FieldStatus.VERIFIED
                if paper.get("reference_count") is not None
                else FieldStatus.NOT_REPORTED
            ),
        )
        oa_val, _ = status_value(
            paper.get("is_open_access") if isinstance(paper.get("is_open_access"), bool) else None,
            FieldStatus.VERIFIED
            if isinstance(paper.get("is_open_access"), bool)
            else FieldStatus.NOT_REPORTED,
        )
        raw_title = paper.get("title")
        title_val = None if is_missing_placeholder(raw_title) else str(raw_title)
        ret_raw = paper.get("retraction_status")
        ret_str = (
            ("retracted" if ret_raw else "not_retracted")
            if isinstance(ret_raw, bool)
            else clean_str(ret_raw)
        )
        if ret_str is None and "retraction_status" in fstatuses:
            ret_str = resolve_status(fstatuses.get("retraction_status")).value
        ft_avail = clean_str(paper.get("full_text_availability"))
        if ft_avail is None and "full_text_availability" in fstatuses:
            ft_avail = resolve_status(fstatuses.get("full_text_availability")).value
        corr_str = clean_str(paper.get("correction_status") or repro.get("correction_status"))
        if corr_str is None and "correction_status" in fstatuses:
            corr_str = resolve_status(fstatuses.get("correction_status")).value
        eoc_str = clean_str(paper.get("eoc_status") or repro.get("eoc_status"))
        if eoc_str is None and "eoc_status" in fstatuses:
            eoc_str = resolve_status(fstatuses.get("eoc_status")).value
        pr_str = clean_str(paper.get("peer_review_status") or repro.get("peer_review_status"))
        if pr_str is None and "peer_review_status" in fstatuses:
            pr_str = resolve_status(fstatuses.get("peer_review_status")).value
        add(
            "Papers",
            [
                ctx.run_id,
                pid,
                safe_int(paper.get("collection_order")) or idx,
                title_val,
                clean_str(paper.get("abstract")),
                clean_join(paper.get("keywords") or paper.get("topics") or []),
                clean_join(
                    [
                        paper.get("research_domain"),
                        paper.get("research_field"),
                        paper.get("research_subfield"),
                    ]
                ),
                paper_year(paper),
                parse_date_cell(paper.get("publication_date")),
                parse_date_cell(paper.get("first_online_date")),
                clean_str(paper.get("publication_type")),
                clean_str(paper.get("published_vs_preprint") or paper.get("version_status")),
                clean_str(paper.get("preprint_published_link")),
                vid,
                clean_str(paper.get("venue")),
                clean_str(paper.get("publisher") or smeta.get("publisher")),
                clean_str(paper.get("volume") or smeta.get("volume")),
                clean_str(paper.get("issue") or smeta.get("issue")),
                clean_str(paper.get("pages") or smeta.get("pages")),
                clean_str(paper.get("language")),
                clean_str(ids.get("doi") or paper.get("doi")),
                clean_str(ids.get("openalex_id")),
                clean_str(ids.get("semantic_scholar_id")),
                clean_str(ids.get("arxiv_id")),
                clean_str(ids.get("dblp_key")),
                clean_str(ids.get("pmid")),
                clean_str(ids.get("pmcid")),
                clean_str(ids.get("openaire_id")),
                clean_str(ids.get("datacite_doi")),
                clean_str(
                    paper.get("official_url") or paper.get("url") or paper.get("landing_page_url")
                ),
                clean_str(paper.get("oa_status")),
                oa_val,
                clean_str(paper.get("oa_url") or paper.get("pdf_url")),
                clean_str(paper.get("license")),
                ft_avail,
                ref_val,
                cit_val,
                clean_str(paper.get("citation_provider")) if cit_val is not None else None,
                cit_status,
                _okf_summary(paper),
                ret_str,
                corr_str,
                eoc_str,
                pr_str,
                clean_str(paper.get("google_scholar_url")),
                clean_str(paper.get("retrieved_at") or ctx.retrieved_at),
                clean_str(paper.get("evidence_status")) or FieldStatus.NOT_REPORTED.value,
            ],
        )

    for author in ctx.authors:
        obs_list = author["observations"]
        primary = obs_list[0] if obs_list else {}
        default_st = (
            FieldStatus.ENRICHMENT_PENDING
            if (author["openalex_id"] or author["semantic_scholar_id"] or author["orcid"])
            else FieldStatus.IDENTITY_AMBIGUOUS
        )
        enr_status = resolve_status(
            primary.get("enrichment_status") if primary else None,
            default=default_st,
        ).value
        id_status = clean_str(
            primary.get("identity_review_status") or primary.get("identity_status")
        ) or (
            "provider_linked"
            if default_st == FieldStatus.ENRICHMENT_PENDING
            else "unverified_name_only"
        )
        id_conf = clean_str(primary.get("identity_confidence")) or (
            "high_provider_id" if default_st == FieldStatus.ENRICHMENT_PENDING else "low_name_only"
        )
        curr_affs = clean_join(
            [
                a.get("institution") if isinstance(a, dict) else a
                for o in obs_list
                for a in (o.get("current_affiliations") or [])
            ]
            or author["current_affiliations"]
        )
        hist_affs = clean_join(
            [
                a.get("institution") if isinstance(a, dict) else a
                for o in obs_list
                for a in (o.get("affiliations") or [])
            ]
            or author["historical_affiliations"]
        )
        interests = clean_join(
            [t for o in obs_list for t in (o.get("topics") or o.get("research_interests") or [])]
            or author["research_interests"]
        )
        aliases = clean_join(
            [al for o in obs_list for al in (o.get("aliases") or [])] or author["aliases"]
        )
        providers = (
            clean_join([o.get("provider") for o in obs_list if o.get("provider")])
            or "paper_metadata"
        )
        add(
            "Authors",
            [
                author["author_id"],
                author["full_name"],
                aliases,
                author["orcid"],
                author["openalex_id"],
                author["semantic_scholar_id"],
                author["dblp_id"],
                author["homepage_url"],
                author["google_scholar_url"],
                curr_affs,
                hist_affs,
                clean_join(author["institution_ids"]),
                clean_join(author["country_codes"]),
                interests,
                clean_join(author["coauthor_ids"]),
                id_status,
                id_conf,
                enr_status,
                providers,
                clean_str(primary.get("retrieved_at") or ctx.retrieved_at),
            ],
        )

    for row in ctx.paper_author_rows:
        add(
            "Paper-Author Relationships",
            [
                row["paper_id"],
                row["author_id"],
                row["author_name"],
                row["author_position"],
                row["author_role"],
                row["is_corresponding"],
                row["affiliation_at_publication"],
                row["institution_id"],
                row["country_code"],
                row["orcid"],
                row["identity_status"],
                row["provider"],
            ],
        )

    for venue in ctx.venues:
        det = venue["details"]
        paper = venue["paper"]
        is_oa = (
            det.get("open_access")
            if isinstance(det.get("open_access"), bool)
            else (
                det.get("is_open_access") if isinstance(det.get("is_open_access"), bool) else None
            )
        )
        add(
            "Venues",
            [
                venue["venue_id"],
                clean_str(det.get("name") or det.get("venue_name") or paper.get("venue")),
                clean_str(det.get("venue_category")),
                clean_str(det.get("type") or det.get("venue_type")),
                clean_str(det.get("publisher")),
                clean_join(det.get("issn")),
                clean_join(det.get("eissn")),
                clean_str(det.get("issn_l")),
                clean_str(det.get("id") or det.get("openalex_source_id")),
                clean_str(det.get("url") or det.get("homepage_url")),
                clean_join(det.get("topics") or det.get("subject_domains") or []),
                is_oa,
                clean_str(det.get("oa_model")),
                det.get("is_in_doaj") if isinstance(det.get("is_in_doaj"), bool) else None,
                det.get("scopus_indexed") if isinstance(det.get("scopus_indexed"), bool) else None,
                det.get("wos_indexed") if isinstance(det.get("wos_indexed"), bool) else None,
                clean_str(det.get("indexing_coverage_dates")),
                clean_str(det.get("peer_review_policy")),
                len(venue["papers"]),
                clean_str(det.get("provider")) or "paper_metadata",
                clean_str(det.get("retrieved_at") or ctx.retrieved_at),
            ],
        )

    for inst in ctx.institutions:
        st = resolve_status(inst["field_status"], default=FieldStatus.PARTIAL_COVERAGE)
        pub_c, _ = status_value(safe_int(inst["publication_count"]), st)
        cit_c, _ = status_value(safe_int(inst["citation_count"]), st)
        h_idx, _ = status_value(safe_int(inst["institution_h_index"]), st)
        add(
            "Institutions",
            [
                inst["institution_id"],
                inst["institution_name"],
                inst["ror_id"],
                inst["openalex_institution_id"],
                inst["website_url"],
                inst["institution_type"],
                inst["country_code"],
                clean_join(inst["research_domains"]),
                pub_c,
                cit_c,
                h_idx,
                json.dumps(inst["yearly_output"], sort_keys=True)
                if inst["yearly_output"]
                else None,
                clean_str(inst["collaboration_network"]),
                clean_join(sorted(inst["linked_paper_ids"])),
                clean_join(sorted(inst["linked_author_ids"])),
                st.value,
                inst["provider"],
                inst["retrieved_at"],
            ],
        )

    populate_citation_sheets(add, ctx)
