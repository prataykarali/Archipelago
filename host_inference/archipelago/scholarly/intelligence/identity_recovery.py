"""Resumable OpenAlex and Semantic Scholar author/venue identity recovery."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
import os
from typing import Any

import requests

from .budget_guard import reserve_budget
from .enrichment import (
    _author_observation_from_oa,
    _merge_openalex_work_item,
    classify_venue_category,
    venue_observation,
)
from .http_pool import bulk_upsert_cache, pooled_session

LOGGER = logging.getLogger(__name__)

KIND_PAPER_OA = "paper_oa"
KIND_AUTHOR_OA = "author_oa_profile"
KIND_VENUE_OA = "venue_oa_profile"
KIND_AUTHOR_S2 = "author_s2_profile"

OA_DOI_BATCH_SIZE = 25
OA_ID_BATCH_SIZE = 50
S2_AUTHOR_BATCH_SIZE = 40
OA_TIMEOUT_SECONDS = 8
S2_TIMEOUT_SECONDS = 12
CACHE_READ_LIMIT = 50
CACHE_TIMEOUT_SECONDS = 10
OA_RATE_LIMIT_STATUS = 429
OA_AUTH_ERROR_STATUSES = frozenset({401, 403})
OA_KEY_FALLBACK_STATUSES = frozenset({401, 403, 429})
S2_AUTHOR_FIELDS = "authorId,name,url,affiliations,homepage,paperCount,citationCount,hIndex,externalIds,papers.paperId,papers.citationCount,papers.year"
DEFAULT_MAILTO = "researcher@archipelago.local"
RATE_LIMITED_STATUS = "rate_limited"
BUDGET_EXHAUSTED_STATUS = "budget_exhausted"


def _normalize_doi(raw: Any) -> str:
    return str(raw or "").strip().lower().removeprefix("https://doi.org/").removeprefix("http://doi.org/")


def _oa_entity_id(raw: Any, prefix: str) -> str:
    val = str(raw or "").rsplit("/", 1)[-1].strip()
    return val if val.startswith(prefix) and val[1:].isdigit() else ""


def _read_cached_map(kind: str, ids: list[str], session: requests.Session) -> dict[str, dict[str, Any]]:
    from .inventory_enrichment import CACHE_TABLE, _cache_headers, _cache_key, _credentials

    creds = _credentials()
    if not creds or not ids:
        return {}
    url, key = creds
    unique = list(dict.fromkeys(i for i in ids if i))
    by_key: dict[str, dict[str, Any]] = {}
    now = datetime.now(UTC)
    for start in range(0, len(unique), CACHE_READ_LIMIT):
        chunk = unique[start : start + CACHE_READ_LIMIT]
        keys = [_cache_key(kind, item_id) for item_id in chunk]
        try:
            resp = session.get(
                f"{url}/rest/v1/{CACHE_TABLE}",
                headers=_cache_headers(key),
                params={
                    "cache_key": f"in.({','.join(keys)})",
                    "select": "cache_key,response,expires_at",
                    "limit": CACHE_READ_LIMIT,
                },
                timeout=CACHE_TIMEOUT_SECONDS,
            )
            if not resp.ok:
                continue
            rows = resp.json()
        except (requests.RequestException, ValueError):
            LOGGER.warning("identity_recovery cache read failed for %s", kind, exc_info=True)
            continue
        for row in rows if isinstance(rows, list) else []:
            try:
                expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if expiry > now and isinstance(row.get("response"), dict):
                by_key[str(row["cache_key"])] = row["response"]
    return {item_id: by_key[_cache_key(kind, item_id)] for item_id in unique if _cache_key(kind, item_id) in by_key}


def _oa_get(session: requests.Session, url: str, params: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    mailto = (
        os.getenv("OPENALEX_MAILTO", "").strip()
        or os.getenv("ARCHIPELAGO_CONTACT_EMAIL", "").strip()
        or DEFAULT_MAILTO
    )
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    headers = {"User-Agent": f"Archipelago-Research/2.0 (mailto:{mailto})"}
    base_params = {**params, "mailto": mailto}
    req_params = {**base_params, "api_key": api_key} if api_key else base_params
    try:
        resp = session.get(url, params=req_params, headers=headers, timeout=OA_TIMEOUT_SECONDS)
        if api_key and resp.status_code in OA_KEY_FALLBACK_STATUSES:
            LOGGER.warning("OpenAlex rejected/limited OPENALEX_API_KEY (%s); retrying with mailto only", resp.status_code)
            resp = session.get(url, params=base_params, headers=headers, timeout=OA_TIMEOUT_SECONDS)
        if resp.status_code == OA_RATE_LIMIT_STATUS:
            return None, RATE_LIMITED_STATUS
        if not resp.ok:
            return None, f"http_{resp.status_code}"
        data = resp.json()
        return (data if isinstance(data, dict) else None), None
    except (requests.RequestException, ValueError) as exc:
        return None, type(exc).__name__


def _extract_oa_paper_cache(item: dict[str, Any], doi: str, now: str) -> dict[str, Any]:
    authorships = item.get("authorships") or []
    prim_loc = item.get("primary_location") or {}
    src = prim_loc.get("source") or {}
    oa_info = item.get("open_access") or {}
    return {
        "status": "COMPLETE",
        "doi": doi,
        "retrieved_at": now,
        "openalex_id": item.get("id"),
        "cited_by_count": item.get("cited_by_count"),
        "fwci": item.get("fwci"),
        "citation_normalized_percentile": item.get("citation_normalized_percentile"),
        "counts_by_year": item.get("counts_by_year"),
        "cited_by_percentile_year": item.get("cited_by_percentile_year"),
        "referenced_works": item.get("referenced_works") if isinstance(item.get("referenced_works"), list) else None,
        "institutions_distinct_count": item.get("institutions_distinct_count"),
        "countries_distinct_count": item.get("countries_distinct_count"),
        "topics": [t.get("display_name") for t in (item.get("topics") or [])[:5] if t.get("display_name")],
        "oa_url": oa_info.get("oa_url"),
        "venue_id": src.get("id"),
        "author_openalex_ids": [(a.get("author") or {}).get("id") for a in authorships],
        "corresponding_author_indices": [
            idx for idx, a in enumerate(authorships) if isinstance(a, dict) and a.get("is_corresponding")
        ],
        "authorships": authorships,
        "raw_item": {
            "id": item.get("id"),
            "cited_by_count": item.get("cited_by_count"),
            "fwci": item.get("fwci"),
            "citation_normalized_percentile": item.get("citation_normalized_percentile"),
            "counts_by_year": item.get("counts_by_year"),
            "cited_by_percentile_year": item.get("cited_by_percentile_year"),
            "referenced_works": item.get("referenced_works"),
            "institutions_distinct_count": item.get("institutions_distinct_count"),
            "countries_distinct_count": item.get("countries_distinct_count"),
            "topics": item.get("topics"),
            "open_access": oa_info,
            "primary_location": {
                "source": {
                    "id": src.get("id"),
                    "display_name": src.get("display_name"),
                    "type": src.get("type"),
                }
            },
            "authorships": authorships,
        },
    }


def _normalize_oa_venue(item: dict[str, Any], now: str) -> dict[str, Any]:
    sid = str(item.get("id") or "").rsplit("/", 1)[-1]
    stats = item.get("summary_stats") or {}
    name = item.get("display_name") or item.get("name")
    vtype = item.get("type")
    return {
        "status": "COMPLETE",
        "id": f"https://openalex.org/{sid}" if sid else "",
        "short_id": sid,
        "name": name,
        "display_name": name,
        "type": vtype,
        "venue_category": classify_venue_category(name, vtype),
        "publisher": item.get("host_organization_name") or item.get("publisher"),
        "issn_l": item.get("issn_l"),
        "issn": item.get("issn") or [],
        "url": item.get("homepage_url") or item.get("url"),
        "source_metadata_url": f"https://openalex.org/{sid}" if sid else None,
        "open_access": item.get("is_oa") if "is_oa" in item else item.get("open_access"),
        "is_in_doaj": item.get("is_in_doaj"),
        "works_count": item.get("works_count"),
        "cited_by_count": item.get("cited_by_count"),
        "h_index": stats.get("h_index") if "h_index" in stats else item.get("h_index"),
        "i10_index": stats.get("i10_index") if "i10_index" in stats else item.get("i10_index"),
        "openalex_2yr_mean_citedness": (
            stats.get("2yr_mean_citedness")
            if "2yr_mean_citedness" in stats
            else item.get("openalex_2yr_mean_citedness")
        ),
        "topics": [t.get("display_name") if isinstance(t, dict) else str(t) for t in (item.get("topics") or [])[:6] if t],
        "provider": "openalex",
        "retrieved_at": now,
        "licensed_metrics_status": "LICENSE_RESTRICTED",
    }


def _normalize_s2_author(item: dict[str, Any], now: str) -> dict[str, Any]:
    aid = str(item.get("authorId") or "").strip()
    aff_names = [str(a).strip() for a in (item.get("affiliations") or []) if str(a).strip()]
    aff_objs = [{"institution": name, "country_code": None, "years": []} for name in aff_names]
    ext = item.get("externalIds") or {}
    orcid = ext.get("ORCID") or None
    works_inventory = [
        {"id": str(p["paperId"]), "cited_by_count": int(p["citationCount"]), "publication_year": p.get("year")}
        for p in (item.get("papers") or [])
        if isinstance(p, dict)
        and p.get("paperId")
        and isinstance(p.get("citationCount"), int)
        and not isinstance(p.get("citationCount"), bool)
        and p["citationCount"] >= 0
    ]
    reported_count = item.get("paperCount")
    is_complete = bool(works_inventory) and isinstance(reported_count, int) and len(works_inventory) >= reported_count
    metrics: dict[str, Any] = {
        "h_index": item.get("hIndex"),
        "citation_count": item.get("citationCount"),
        "publication_count": reported_count,
        "definition": "Semantic Scholar indexed works and citations at retrieval time",
        "author_id": aid,
    }
    if is_complete:
        metrics["inventory_status"] = "COMPLETE"
        metrics["works_inventory"] = works_inventory
    return {
        "status": "COMPLETE",
        "papers_checked": True,
        "id": aid,
        "name": str(item.get("name") or "").strip() or aid,
        "orcid": orcid,
        "provider": "semantic_scholar",
        "identity_status": "provider_linked",
        "identity_confidence": "high_provider_id",
        "enrichment_status": "AVAILABLE",
        "source_url": str(item.get("url") or f"https://www.semanticscholar.org/author/{aid}"),
        "retrieved_at": now,
        "affiliations": aff_objs,
        "current_affiliations": aff_objs[:2],
        "metrics": metrics,
        "topics": [],
    }


def _collect_run_ids(run: dict[str, Any], s2_states: dict[str, dict[str, Any]]) -> tuple[list[str], list[str], list[str], list[str]]:
    missing_oa_dois: list[str] = []
    oa_author_ids: list[str] = []
    oa_venue_ids: list[str] = []
    s2_author_ids: list[str] = []
    for paper in run.get("papers") or []:
        doi = _normalize_doi(paper.get("doi"))
        meta = paper.get("source_metadata") or {}
        has_oa_auth = any(_oa_entity_id(x, "A") for x in (meta.get("author_openalex_ids") or []))
        has_oa_venue = bool(_oa_entity_id(meta.get("venue_id"), "S"))
        if doi and (not has_oa_auth or not has_oa_venue):
            missing_oa_dois.append(doi)
        for raw_aid in meta.get("author_openalex_ids") or []:
            if aid := _oa_entity_id(raw_aid, "A"):
                oa_author_ids.append(aid)
        if vid := _oa_entity_id(meta.get("venue_id"), "S"):
            oa_venue_ids.append(vid)
        for raw_s2 in meta.get("author_s2_ids") or []:
            s2_val = str(raw_s2 or "").strip()
            if s2_val.isdigit():
                s2_author_ids.append(s2_val)
        if doi and isinstance(s2_states.get(doi), dict):
            for raw_s2 in s2_states[doi].get("author_s2_ids") or []:
                s2_val = str(raw_s2 or "").strip()
                if s2_val.isdigit():
                    s2_author_ids.append(s2_val)
    return (
        list(dict.fromkeys(missing_oa_dois)),
        list(dict.fromkeys(oa_author_ids)),
        list(dict.fromkeys(oa_venue_ids)),
        list(dict.fromkeys(s2_author_ids)),
    )


def advance_identity_recovery(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, Any]:
    """Recover OpenAlex DOI/author/venue and Semantic Scholar author profiles into Supabase cache."""
    from .citation_graph_enrichment import load_semantic_scholar_states
    from .inventory_enrichment import CACHE_TABLE, _cache_headers, _credentials, build_cache_row

    client = session or pooled_session()
    creds = _credentials()
    if not creds:
        return {"status": "unavailable", "oa_papers": 0, "oa_authors": 0, "oa_venues": 0, "s2_authors": 0}
    try:
        s2_states = load_semantic_scholar_states(run, client)
    except (RuntimeError, requests.RequestException, ValueError):
        s2_states = {}

    missing_dois, oa_aids, oa_vids, s2_aids = _collect_run_ids(run, s2_states)
    cached_oa_papers = _read_cached_map(KIND_PAPER_OA, missing_dois, client)
    for rec in cached_oa_papers.values():
        for raw_aid in rec.get("author_openalex_ids") or []:
            if aid := _oa_entity_id(raw_aid, "A"):
                oa_aids.append(aid)
        if vid := _oa_entity_id(rec.get("venue_id"), "S"):
            oa_vids.append(vid)
    oa_aids = list(dict.fromkeys(oa_aids))
    oa_vids = list(dict.fromkeys(oa_vids))

    rows_to_save: list[dict[str, Any]] = []
    now = datetime.now(UTC).isoformat()
    counts = {"oa_papers": 0, "oa_authors": 0, "oa_venues": 0, "s2_authors": 0}
    oa_status = "complete"
    s2_status = "complete"

    pending_dois = [d for d in missing_dois if d not in cached_oa_papers][:OA_DOI_BATCH_SIZE]
    if pending_dois:
        allowed, _b = reserve_budget("openalex", cost=1, session=client)
        if not allowed:
            oa_status = BUDGET_EXHAUSTED_STATUS
        else:
            filt = "|".join(f"https://doi.org/{d}" for d in pending_dois)
            data, err = _oa_get(client, "https://api.openalex.org/works", {"filter": f"doi:{filt}", "per-page": len(pending_dois)})
            if data and isinstance(data.get("results"), list):
                returned: dict[str, dict[str, Any]] = {}
                for item in data["results"]:
                    d = _normalize_doi(item.get("doi"))
                    if d:
                        returned[d] = item
                for d in pending_dois:
                    item = returned.get(d)
                    if item:
                        rec = _extract_oa_paper_cache(item, d, now)
                        counts["oa_papers"] += 1
                        rows_to_save.append(build_cache_row(KIND_PAPER_OA, d, rec))
                        for raw_aid in rec["author_openalex_ids"]:
                            if aid := _oa_entity_id(raw_aid, "A"):
                                oa_aids.append(aid)
                        if vid := _oa_entity_id(rec.get("venue_id"), "S"):
                            oa_vids.append(vid)
                    else:
                        rows_to_save.append(build_cache_row(KIND_PAPER_OA, d, {"status": "NOT_FOUND", "doi": d, "retrieved_at": now}))
            elif err == RATE_LIMITED_STATUS:
                oa_status = RATE_LIMITED_STATUS
            elif err:
                oa_status = "unavailable"

    oa_aids = list(dict.fromkeys(oa_aids))
    oa_vids = list(dict.fromkeys(oa_vids))
    if oa_status == "complete":
        cached_oa_authors = _read_cached_map(KIND_AUTHOR_OA, oa_aids, client)
        pending_aids = [a for a in oa_aids if a not in cached_oa_authors][:OA_ID_BATCH_SIZE]
        if pending_aids:
            allowed, _b = reserve_budget("openalex", cost=1, session=client)
            if not allowed:
                oa_status = BUDGET_EXHAUSTED_STATUS
            else:
                data, err = _oa_get(client, "https://api.openalex.org/authors", {"filter": f"openalex_id:{'|'.join(pending_aids)}", "per-page": len(pending_aids)})
                if data and isinstance(data.get("results"), list):
                    returned = {_oa_entity_id(it.get("id"), "A"): it for it in data["results"] if _oa_entity_id(it.get("id"), "A")}
                    for aid in pending_aids:
                        if item := returned.get(aid):
                            obs = _author_observation_from_oa(aid, str(item.get("display_name") or aid), item.get("orcid"), item, now)
                            obs["status"] = "COMPLETE"
                            rows_to_save.append(build_cache_row(KIND_AUTHOR_OA, aid, obs))
                            counts["oa_authors"] += 1
                        else:
                            rows_to_save.append(build_cache_row(KIND_AUTHOR_OA, aid, {"status": "NOT_FOUND", "id": aid, "retrieved_at": now}))
                elif err == RATE_LIMITED_STATUS:
                    oa_status = RATE_LIMITED_STATUS
                elif err:
                    oa_status = "unavailable"

    if oa_status == "complete":
        cached_oa_venues = _read_cached_map(KIND_VENUE_OA, oa_vids, client)
        pending_vids = [v for v in oa_vids if v not in cached_oa_venues][:OA_ID_BATCH_SIZE]
        if pending_vids:
            allowed, _b = reserve_budget("openalex", cost=1, session=client)
            if not allowed:
                oa_status = BUDGET_EXHAUSTED_STATUS
            else:
                data, err = _oa_get(client, "https://api.openalex.org/sources", {"filter": f"openalex_id:{'|'.join(pending_vids)}", "per-page": len(pending_vids)})
                if data and isinstance(data.get("results"), list):
                    returned = {_oa_entity_id(it.get("id"), "S"): it for it in data["results"] if _oa_entity_id(it.get("id"), "S")}
                    for vid in pending_vids:
                        if item := returned.get(vid):
                            rows_to_save.append(build_cache_row(KIND_VENUE_OA, vid, _normalize_oa_venue(item, now)))
                            counts["oa_venues"] += 1
                        else:
                            rows_to_save.append(build_cache_row(KIND_VENUE_OA, vid, {"status": "NOT_FOUND", "id": vid, "retrieved_at": now}))
                elif err == RATE_LIMITED_STATUS:
                    oa_status = RATE_LIMITED_STATUS
                elif err:
                    oa_status = "unavailable"

    cached_s2_authors = _read_cached_map(KIND_AUTHOR_S2, s2_aids, client)
    pending_s2 = [
        s
        for s in s2_aids
        if s not in cached_s2_authors
        or (cached_s2_authors[s].get("status") == "COMPLETE" and not cached_s2_authors[s].get("papers_checked"))
    ][:S2_AUTHOR_BATCH_SIZE]
    if pending_s2:
        allowed, _b = reserve_budget("semantic_scholar", cost=1, session=client)
        if not allowed:
            s2_status = BUDGET_EXHAUSTED_STATUS
        else:
            headers = {"Accept": "application/json"}
            if key := os.getenv("SEMANTIC_SCHOLAR_API_KEY", "").strip():
                headers["x-api-key"] = key
            try:
                resp = client.post(
                    "https://api.semanticscholar.org/graph/v1/author/batch",
                    params={"fields": S2_AUTHOR_FIELDS},
                    headers=headers,
                    json={"ids": pending_s2},
                    timeout=S2_TIMEOUT_SECONDS,
                )
                if resp.status_code == OA_RATE_LIMIT_STATUS:
                    s2_status = RATE_LIMITED_STATUS
                elif resp.ok:
                    items = resp.json()
                    if isinstance(items, list) and len(items) == len(pending_s2):
                        for sid, item in zip(pending_s2, items, strict=True):
                            if isinstance(item, dict) and str(item.get("authorId") or "") == sid:
                                rows_to_save.append(build_cache_row(KIND_AUTHOR_S2, sid, _normalize_s2_author(item, now)))
                                counts["s2_authors"] += 1
                            else:
                                rows_to_save.append(build_cache_row(KIND_AUTHOR_S2, sid, {"status": "NOT_FOUND", "id": sid, "retrieved_at": now}))
                else:
                    s2_status = "unavailable"
            except (requests.RequestException, ValueError):
                LOGGER.warning("Semantic Scholar author/batch recovery failed", exc_info=True)
                s2_status = "unavailable"

    if rows_to_save:
        url, key = creds
        bulk_upsert_cache(url, _cache_headers(key), CACHE_TABLE, rows_to_save, session=client)

    if oa_status == BUDGET_EXHAUSTED_STATUS and s2_status == BUDGET_EXHAUSTED_STATUS:
        overall = BUDGET_EXHAUSTED_STATUS
    elif oa_status == "complete" and s2_status == "complete":
        overall = "pending" if len(missing_dois) > len(cached_oa_papers) + counts["oa_papers"] else "complete"
    elif oa_status == RATE_LIMITED_STATUS and s2_status == RATE_LIMITED_STATUS:
        overall = RATE_LIMITED_STATUS
    else:
        overall = "pending" if any(counts.values()) else (s2_status if s2_status != "complete" else oa_status)
    return {"status": overall, "openalex_status": oa_status, "semantic_scholar_status": s2_status, **counts}


def hydrate_identity_recovery(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, Any]:
    """Attach cached OpenAlex DOI/author/venue and Semantic Scholar author profiles onto a run copy."""
    from .citation_graph_enrichment import load_semantic_scholar_states

    client = session or pooled_session()
    try:
        s2_states = load_semantic_scholar_states(run, client)
    except (RuntimeError, requests.RequestException, ValueError):
        s2_states = {}
    all_dois = list(dict.fromkeys(_normalize_doi(p.get("doi")) for p in (run.get("papers") or []) if _normalize_doi(p.get("doi"))))
    oa_papers = _read_cached_map(KIND_PAPER_OA, all_dois, client)
    now = datetime.now(UTC).isoformat()
    for paper in run.get("papers") or []:
        doi = _normalize_doi(paper.get("doi"))
        rec = oa_papers.get(doi)
        if rec and rec.get("status") == "COMPLETE" and isinstance(rec.get("raw_item"), dict):
            _merge_openalex_work_item(paper, rec["raw_item"], str(rec.get("retrieved_at") or now))

    _miss, oa_aids, oa_vids, s2_aids = _collect_run_ids(run, s2_states)
    oa_authors = _read_cached_map(KIND_AUTHOR_OA, oa_aids, client)
    oa_venues = _read_cached_map(KIND_VENUE_OA, oa_vids, client)
    s2_authors = _read_cached_map(KIND_AUTHOR_S2, s2_aids, client)

    if oa_venues:
        enriched_venues: dict[str, dict[str, Any]] = {}
        for vid, v in oa_venues.items():
            if v.get("status") == "COMPLETE":
                normalized = v if v.get("venue_category") and v.get("name") else _normalize_oa_venue(v, str(v.get("retrieved_at") or now))
                enriched_venues[vid] = {**normalized, "venue_id": f"https://openalex.org/{vid}"}
        for paper in run.get("papers") or []:
            vid = _oa_entity_id((paper.get("source_metadata") or {}).get("venue_id"), "S")
            if vid and vid in enriched_venues:
                paper["venue_details"] = venue_observation(paper, now, enriched_venues)

    existing_obs = list(run.get("author_observations") or [])
    seen_obs = {
        (
            str(o.get("provider") or ""),
            str(o.get("id") or "").rsplit("/", 1)[-1].removeprefix("s2:").removeprefix("orcid:"),
        )
        for o in existing_obs
        if isinstance(o, dict)
    }
    for obs_map, prov in ((oa_authors, "openalex"), (s2_authors, "semantic_scholar")):
        for eid, obs in obs_map.items():
            if obs.get("status") == "COMPLETE" and obs.get("enrichment_status") == "AVAILABLE" and (prov, eid) not in seen_obs:
                existing_obs.append(obs)
                seen_obs.add((prov, eid))
    run["author_observations"] = existing_obs
    return run
