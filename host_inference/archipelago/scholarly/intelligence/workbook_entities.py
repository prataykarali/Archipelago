"""Normalized entity extraction and deduplication for relational-v3 workbooks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from archipelago.scholarly.contracts.field_status import FieldStatus

from .graph import author_key, build_graph, venue_key
from .workbook_cells import clean_str, resolve_status, valid_author_name
from .workbook_entity_helpers import (
    index_observations,
    match_observations,
    paper_year,
    register_institution,
    short_hash,
)

__all__ = ["WorkbookContext", "build_workbook_context", "paper_year"]


@dataclass
class WorkbookContext:
    """Normalized entities and cross-reference lookups for a single run snapshot."""

    run_id: str
    topic: str
    retrieved_at: str
    papers: list[dict[str, Any]]
    paper_lookup: dict[str, dict[str, Any]]
    graph: dict[str, Any]
    authors: list[dict[str, Any]]
    paper_author_rows: list[dict[str, Any]]
    venues: list[dict[str, Any]]
    institutions: list[dict[str, Any]]
    enrichment_pending_count: int = 0
    author_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)


def _build_paper_lookup(papers: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for p in papers:
        pids = p.get("identifiers") or {}
        for cand in (
            pids.get("openalex_id"),
            str(pids.get("openalex_id") or "").rsplit("/", 1)[-1],
            pids.get("semantic_scholar_id"),
            pids.get("arxiv_id"),
        ):
            if cand:
                lookup[str(cand)] = p
        doi = clean_str(pids.get("doi") or p.get("doi"))
        if doi:
            dn = doi.casefold().removeprefix("https://doi.org/")
            lookup[dn] = p
            lookup[f"https://doi.org/{dn}"] = p
    return lookup


def build_workbook_context(run: dict[str, Any]) -> WorkbookContext:
    """Build deduplicated canonical entities while preserving paper retrieval order."""
    topic = str((run.get("options") or {}).get("topic") or run.get("topic") or "Research")
    retrieved_at = str(run.get("retrieved_at") or "")
    run_id = str(run.get("run_id") or f"snapshot:{retrieved_at}")
    raw_papers = [p for p in (run.get("papers") or []) if isinstance(p, dict)]
    papers = [
        {
            "paper_id": p.get("paper_id") or f"paper-{i}",
            "title": p.get("title") or "",
            "url": p.get("url") or "",
            "authors": p.get("authors") or [],
            **p,
        }
        for i, p in enumerate(raw_papers, 1)
    ]
    safe_run = {
        **run,
        "options": {"topic": topic, **(run.get("options") or {})},
        "retrieved_at": retrieved_at,
        "papers": papers,
    }
    graph = build_graph(safe_run)
    coauthors: dict[str, set[str]] = {}
    for edge in graph.get("edges") or []:
        if edge.get("type") == "COAUTHORED_WITH":
            coauthors.setdefault(edge["source"], set()).add(edge["target"])
            coauthors.setdefault(edge["target"], set()).add(edge["source"])

    obs_index = index_observations(run)
    authors_by_id: dict[str, dict[str, Any]] = {}
    paper_author_rows: list[dict[str, Any]] = []
    venues_by_id: dict[str, dict[str, Any]] = {}
    insts_by_id: dict[str, dict[str, Any]] = {}
    inst_name_to_id: dict[str, str] = {}

    for raw_inst in run.get("institutions") or []:
        if isinstance(raw_inst, dict):
            register_institution(
                insts_by_id,
                inst_name_to_id,
                raw_inst,
                None,
                None,
                clean_str(raw_inst.get("provider")),
                retrieved_at,
            )

    for paper in papers:
        pid = str(paper["paper_id"])
        smeta = paper.get("source_metadata") or {}
        oa_ids = smeta.get("author_openalex_ids") or []
        s2_ids = smeta.get("author_s2_ids") or []
        corr_set = {
            str(c).strip().casefold()
            for c in (paper.get("corresponding_authors") or [])
            if clean_str(c)
        }
        raw_authors = paper.get("authors") or []
        total_authors = len(raw_authors)
        author_inst_lists = paper.get("author_institutions") or []
        prov = clean_str(paper.get("citation_provider") or paper.get("source"))

        for idx, author in enumerate(raw_authors):
            if not isinstance(author, dict):
                continue
            aid = author_key(paper, idx)
            oa_id = clean_str(oa_ids[idx] if idx < len(oa_ids) else author.get("openalex_id"))
            s2_id = clean_str(
                s2_ids[idx] if idx < len(s2_ids) else author.get("semantic_scholar_id")
            )
            orcid = clean_str(author.get("orcid"))
            matched_obs = match_observations(obs_index, aid, oa_id, s2_id, orcid)
            entry = authors_by_id.setdefault(
                aid,
                {
                    "author_id": aid,
                    "full_name": clean_str(author.get("name")) or "Unknown",
                    "aliases": [],
                    "orcid": orcid,
                    "openalex_id": oa_id,
                    "semantic_scholar_id": s2_id,
                    "dblp_id": clean_str(author.get("dblp_id")),
                    "homepage_url": clean_str(author.get("homepage_url")),
                    "google_scholar_url": None,
                    "current_affiliations": [],
                    "historical_affiliations": [],
                    "institution_ids": [],
                    "country_codes": [],
                    "research_interests": [],
                    "coauthor_ids": sorted(coauthors.get(aid, ())),
                    "observations": [],
                    "papers": [],
                    "first_author_count": 0,
                    "last_author_count": 0,
                    "corresponding_author_count": 0,
                    "valid_name": valid_author_name(author),
                },
            )
            if pid not in {p["paper_id"] for p in entry["papers"]}:
                entry["papers"].append(paper)
            role = (
                "sole"
                if total_authors == 1
                else ("first" if idx == 0 else ("last" if idx == total_authors - 1 else "middle"))
            )
            if idx == 0:
                entry["first_author_count"] += 1
            if idx == total_authors - 1 and total_authors > 0:
                entry["last_author_count"] += 1
            is_corr = author.get("is_corresponding")
            if is_corr is None and entry["full_name"].casefold() in corr_set:
                is_corr = True
            if is_corr is True:
                entry["corresponding_author_count"] += 1

            for obs in matched_obs:
                if obs not in entry["observations"]:
                    entry["observations"].append(obs)
                entry["orcid"] = entry["orcid"] or clean_str(obs.get("orcid"))
                entry["openalex_id"] = entry["openalex_id"] or clean_str(obs.get("openalex_id"))
                entry["semantic_scholar_id"] = entry["semantic_scholar_id"] or clean_str(
                    obs.get("semantic_scholar_id")
                )
                entry["dblp_id"] = entry["dblp_id"] or clean_str(obs.get("dblp_id"))
                entry["homepage_url"] = entry["homepage_url"] or clean_str(
                    obs.get("homepage_url") or obs.get("source_url")
                )
                entry["google_scholar_url"] = entry["google_scholar_url"] or clean_str(
                    obs.get("google_scholar_profile_url") or obs.get("google_scholar_search_url")
                )

            p_inst_ids, p_ccs, aff_names = _collect_author_institutions(
                insts_by_id,
                inst_name_to_id,
                entry,
                author,
                author_inst_lists[idx] if idx < len(author_inst_lists) else [],
                pid,
                aid,
                prov,
                retrieved_at,
            )
            paper_author_rows.append(
                {
                    "paper_id": pid,
                    "author_id": aid,
                    "author_name": clean_str(author.get("name")) or "Unknown",
                    "author_position": idx + 1,
                    "author_role": role,
                    "is_corresponding": is_corr if isinstance(is_corr, bool) else None,
                    "affiliation_at_publication": "; ".join(aff_names) or None,
                    "institution_id": "; ".join(p_inst_ids) or None,
                    "country_code": "; ".join(p_ccs) or None,
                    "orcid": orcid,
                    "identity_status": "provider_linked"
                    if (oa_id or s2_id or orcid)
                    else "unverified_name_only",
                    "provider": prov or "paper_metadata",
                }
            )

        vid = venue_key(paper)
        if vid:
            ventry = venues_by_id.setdefault(
                vid,
                {
                    "venue_id": vid,
                    "paper": paper,
                    "papers": [],
                    "details": dict(paper.get("venue_details") or {}),
                },
            )
            ventry["papers"].append(paper)
            if len(paper.get("venue_details") or {}) > len(ventry["details"]):
                ventry["details"] = dict(paper.get("venue_details") or {})

    _append_unlinked_entities(run, authors_by_id, venues_by_id)
    pending_count = len(run.get("enrichment_queue") or [])
    for entry in authors_by_id.values():
        obs = entry["observations"][0] if entry["observations"] else {}
        st = resolve_status(
            obs.get("enrichment_status"),
            default=FieldStatus.ENRICHMENT_PENDING
            if (entry["openalex_id"] or entry["semantic_scholar_id"] or entry["orcid"])
            else FieldStatus.IDENTITY_AMBIGUOUS,
        )
        if st == FieldStatus.ENRICHMENT_PENDING:
            pending_count += 1

    return WorkbookContext(
        run_id=run_id,
        topic=topic,
        retrieved_at=retrieved_at,
        papers=papers,
        paper_lookup=_build_paper_lookup(papers),
        graph=graph,
        authors=list(authors_by_id.values()),
        paper_author_rows=paper_author_rows,
        venues=list(venues_by_id.values()),
        institutions=list(insts_by_id.values()),
        enrichment_pending_count=pending_count,
        author_by_id=authors_by_id,
    )


def _collect_author_institutions(
    insts_by_id: dict[str, dict[str, Any]],
    inst_name_to_id: dict[str, str],
    entry: dict[str, Any],
    author: dict[str, Any],
    inst_entries: list[Any],
    pid: str,
    aid: str,
    prov: str | None,
    retrieved_at: str,
) -> tuple[list[str], list[str], list[str]]:
    p_inst_ids: list[str] = []
    p_ccs: list[str] = []
    aff_names: list[str] = []
    for inst_obj in list(inst_entries or []) + list(author.get("institutions") or []):
        iid, cc = register_institution(
            insts_by_id, inst_name_to_id, inst_obj, pid, aid, prov, retrieved_at
        )
        if iid and iid not in p_inst_ids:
            p_inst_ids.append(iid)
        if iid and iid not in entry["institution_ids"]:
            entry["institution_ids"].append(iid)
        if cc and cc not in p_ccs:
            p_ccs.append(cc)
        if cc and cc not in entry["country_codes"]:
            entry["country_codes"].append(cc)
        name = clean_str(inst_obj.get("name") if isinstance(inst_obj, dict) else inst_obj)
        if name and name not in aff_names:
            aff_names.append(name)
    return p_inst_ids, p_ccs, aff_names


def _append_unlinked_entities(
    run: dict[str, Any],
    authors_by_id: dict[str, dict[str, Any]],
    venues_by_id: dict[str, dict[str, Any]],
) -> None:
    matched_obs_ids = {id(obs) for entry in authors_by_id.values() for obs in entry["observations"]}
    for extra in run.get("authors") or []:
        if not isinstance(extra, dict) or id(extra) in matched_obs_ids:
            continue
        aid = clean_str(extra.get("author_id") or extra.get("id")) or short_hash(
            "author", str(extra.get("full_name") or extra.get("name") or "unknown")
        )
        if aid not in authors_by_id:
            authors_by_id[aid] = {
                "author_id": aid,
                "full_name": clean_str(extra.get("full_name") or extra.get("name")) or "Unknown",
                "aliases": extra.get("aliases") or [],
                "orcid": clean_str(extra.get("orcid")),
                "openalex_id": clean_str(extra.get("openalex_id")),
                "semantic_scholar_id": clean_str(extra.get("semantic_scholar_id")),
                "dblp_id": clean_str(extra.get("dblp_id")),
                "homepage_url": clean_str(extra.get("homepage_url")),
                "google_scholar_url": clean_str(extra.get("google_scholar_url")),
                "current_affiliations": extra.get("current_affiliations") or [],
                "historical_affiliations": extra.get("historical_affiliations") or [],
                "institution_ids": extra.get("institution_ids") or [],
                "country_codes": extra.get("country_codes") or [],
                "research_interests": extra.get("research_interests") or [],
                "coauthor_ids": extra.get("coauthor_ids") or [],
                "observations": [extra],
                "papers": [],
                "first_author_count": 0,
                "last_author_count": 0,
                "corresponding_author_count": 0,
                "valid_name": True,
            }
    for extra_v in run.get("venues") or []:
        if not isinstance(extra_v, dict):
            continue
        vid = clean_str(extra_v.get("venue_id") or extra_v.get("id"))
        if vid and vid not in venues_by_id:
            venues_by_id[vid] = {
                "venue_id": vid,
                "paper": {"venue": extra_v.get("venue_name") or extra_v.get("name")},
                "papers": [],
                "details": extra_v,
            }
