"""Populate relational-v3 Sheets 6-7 (Citation Metrics & Citation Relationships)."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.contracts.okf_v2_fields import OKF_SEMANTIC_RELATIONS

from .workbook_cells import (
    clean_join,
    clean_str,
    finite_float,
    resolve_status,
    safe_int,
    status_value,
)
from .workbook_entities import WorkbookContext
from .workbook_schema import FORMULA_VERSION


def _cit_num(val: Any, fstatuses: dict[str, Any], key: str) -> Any:
    if val is None:
        return None
    resolved, _ = status_value(val, fstatuses.get(key) or FieldStatus.VERIFIED)
    return resolved


def _resolve_cited_paper(
    ref: Any, paper_lookup: dict[str, dict[str, Any]]
) -> dict[str, Any] | None:
    if not isinstance(ref, str) or not ref.strip():
        return None
    norm = ref.strip()
    return (
        paper_lookup.get(norm)
        or paper_lookup.get(norm.rsplit("/", 1)[-1])
        or paper_lookup.get(norm.casefold().removeprefix("https://doi.org/"))
    )


def populate_citation_sheets(add: Callable[[str, list[Any]], None], ctx: WorkbookContext) -> None:
    """Populate Citation Metrics (per provider) and Citation Relationships (CITES + OKF 6 relations)."""
    in_run_ids = {str(p["paper_id"]) for p in ctx.papers}
    for paper in ctx.papers:
        pid = str(paper["paper_id"])
        obs_list = [o for o in (paper.get("citation_observations") or []) if isinstance(o, dict)]
        distinct_counts = {
            safe_int(o.get("count")) for o in obs_list if safe_int(o.get("count")) is not None
        }
        conflict = len(distinct_counts) > 1
        cm = paper.get("citation_metrics") or {}
        if not obs_list:
            obs_list = [
                {
                    "provider": paper.get("citation_provider") or paper.get("source") or "provider",
                    "count": paper.get("citation_count"),
                }
            ]
        for obs in obs_list:
            prov = clean_str(obs.get("provider")) or "provider"
            raw_total = (
                obs.get("count") if obs.get("count") is not None else cm.get("total_citations")
            )
            st = (
                FieldStatus.CONFLICTING_SOURCES
                if conflict
                else (FieldStatus.VERIFIED if raw_total is not None else FieldStatus.NOT_REPORTED)
            )
            tot_val, st_str = status_value(safe_int(raw_total), st)
            ref_val, _ = status_value(
                safe_int(paper.get("reference_count") or cm.get("reference_count")),
                FieldStatus.VERIFIED
                if paper.get("reference_count") is not None
                else FieldStatus.NOT_REPORTED,
            )
            cby = obs.get("counts_by_year") or cm.get("counts_by_year")
            raw_pct = paper.get("citation_normalized_percentile")
            pct_val = raw_pct.get("value") if isinstance(raw_pct, dict) else raw_pct
            single = len(obs_list) == 1
            fstatuses = paper.get("field_statuses") or {}
            l1 = safe_int(
                obs.get("last_1y") if obs.get("last_1y") is not None else cm.get("last_1y")
            )
            l3 = safe_int(
                obs.get("last_3y") if obs.get("last_3y") is not None else cm.get("last_3y")
            )
            l5 = safe_int(
                obs.get("last_5y") if obs.get("last_5y") is not None else cm.get("last_5y")
            )
            cpy = finite_float(
                obs.get("citations_per_year")
                if obs.get("citations_per_year") is not None
                else paper.get("citations_per_year")
            )
            inf = safe_int(
                obs.get("influential_citations")
                if obs.get("influential_citations") is not None
                else (
                    paper.get("influential_citations")
                    if prov == "semantic_scholar" or single
                    else None
                )
            )
            add(
                "Citation Metrics",
                [
                    pid,
                    prov,
                    tot_val,
                    ref_val,
                    json.dumps(cby, sort_keys=True) if cby else None,
                    _cit_num(l1, fstatuses, "citations_last_1y"),
                    _cit_num(l3, fstatuses, "citations_last_3y"),
                    _cit_num(l5, fstatuses, "citations_last_5y"),
                    _cit_num(cpy, fstatuses, "citations_per_year"),
                    _cit_num(
                        finite_float(cm.get("citation_velocity")), fstatuses, "citation_velocity"
                    ),
                    _cit_num(
                        finite_float(cm.get("citation_acceleration")),
                        fstatuses,
                        "citation_acceleration",
                    ),
                    _cit_num(
                        finite_float(paper.get("fwci") if prov == "openalex" or single else None),
                        fstatuses,
                        "fwci",
                    ),
                    _cit_num(
                        finite_float(pct_val if prov == "openalex" or single else None),
                        fstatuses,
                        "field_normalized_percentile",
                    ),
                    _cit_num(inf, fstatuses, "influential_citations"),
                    _cit_num(safe_int(cm.get("self_citations")), fstatuses, "self_citations"),
                    _cit_num(
                        safe_int(cm.get("non_self_citations")), fstatuses, "non_self_citations"
                    ),
                    clean_join(cm.get("citation_contexts") or []),
                    clean_join(cm.get("citation_intents") or []),
                    conflict,
                    st_str,
                    FORMULA_VERSION,
                    clean_str(
                        obs.get("retrieved_at") or paper.get("retrieved_at") or ctx.retrieved_at
                    ),
                ],
            )

        prov = clean_str(paper.get("citation_provider") or paper.get("source")) or "provider"
        seen_edges: set[tuple[str, str, str, str]] = set()
        for ref in paper.get("references") or []:
            if not isinstance(ref, str) or not ref.strip():
                continue
            cited = _resolve_cited_paper(ref, ctx.paper_lookup)
            cited_in_run = str(cited["paper_id"]) if cited and cited["paper_id"] != pid else None
            ekey = (pid, ref.strip(), "outgoing", "CITES")
            if ekey not in seen_edges:
                seen_edges.add(ekey)
                add(
                    "Citation Relationships",
                    [
                        pid,
                        ref.strip(),
                        cited_in_run,
                        clean_str(cited.get("title")) if cited else None,
                        clean_str(cited.get("doi")) if cited else None,
                        "outgoing",
                        "CITES",
                        None,
                        None,
                        prov,
                        FieldStatus.VERIFIED.value,
                    ],
                )
        for direction, edge_list in (
            ("outgoing", cm.get("outgoing_edges") or []),
            ("incoming", cm.get("incoming_edges") or []),
        ):
            for edge in edge_list:
                if not isinstance(edge, dict):
                    continue
                target_ref = clean_str(
                    edge.get("target_id") or edge.get("cited_work_ref") or edge.get("source_id")
                )
                if not target_ref:
                    continue
                rel_type = clean_str(edge.get("relation_type")) or "CITES"
                ekey = (pid, target_ref, direction, rel_type)
                if ekey in seen_edges:
                    continue
                seen_edges.add(ekey)
                cited = _resolve_cited_paper(target_ref, ctx.paper_lookup)
                add(
                    "Citation Relationships",
                    [
                        pid,
                        target_ref,
                        str(cited["paper_id"]) if cited and cited["paper_id"] != pid else None,
                        clean_str(edge.get("title") or (cited.get("title") if cited else None)),
                        clean_str(edge.get("doi") or (cited.get("doi") if cited else None)),
                        direction,
                        rel_type,
                        clean_str(edge.get("citation_intent")),
                        clean_str(edge.get("citation_context")),
                        clean_str(edge.get("provider")) or prov,
                        resolve_status(
                            edge.get("field_status"), default=FieldStatus.VERIFIED
                        ).value,
                    ],
                )
        rel_map = paper.get("okf_relevance")
        if isinstance(rel_map, dict):
            for rel_type in sorted(OKF_SEMANTIC_RELATIONS):
                targets = rel_map.get(rel_type)
                if not targets:
                    continue
                for tgt in targets if isinstance(targets, list) else [targets]:
                    t_ref = clean_str(tgt.get("target_id") if isinstance(tgt, dict) else tgt)
                    if not t_ref:
                        continue
                    ekey = (pid, t_ref, "semantic", rel_type)
                    if ekey not in seen_edges:
                        seen_edges.add(ekey)
                        add(
                            "Citation Relationships",
                            [
                                pid,
                                t_ref,
                                t_ref if t_ref in in_run_ids else None,
                                None,
                                None,
                                "semantic",
                                rel_type,
                                rel_type,
                                clean_str(tgt.get("evidence") if isinstance(tgt, dict) else None),
                                "okf_relevance",
                                FieldStatus.VERIFIED.value,
                            ],
                        )
