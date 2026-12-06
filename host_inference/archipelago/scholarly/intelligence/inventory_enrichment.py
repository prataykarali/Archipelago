"""Resumable OpenAlex work inventories for exact, provider-scoped indices.

The service-only Supabase bibliometric inventory table stores checkpoints. A
checkpoint is marked COMPLETE only after cursor exhaustion and a count check.
Search discovery limits are independent of these publication histories.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
import hashlib
import os
import re
from typing import Any

import requests

from .enrichment import _get_json_with_retry

ENTITY_RE = re.compile(r"^[AS]\d+$")
MAX_WORKS_PER_INVENTORY = 10_000
PAGE_SIZE = 100
CACHE_DAYS = 30
CACHE_TABLE = "bibliometric_inventory_cache"


def _identity(kind: str, entity_id: str) -> str:
    return f"bibliometric-inventory-v1:{kind}:{entity_id}"


def _cache_key(kind: str, entity_id: str) -> str:
    return hashlib.sha256(_identity(kind, entity_id).encode()).hexdigest()


def _credentials() -> tuple[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SECRET_KEY", "").strip()
           or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip())
    return (url, key) if url and key and key != "[SENSITIVE]" else None


def _cache_headers(key: str) -> dict[str, str]:
    return {"apikey": key, "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"}


def _targets(run: dict[str, Any]) -> list[tuple[str, str, int | None]]:
    targets: dict[tuple[str, str], int | None] = {}
    for obs in run.get("author_observations") or []:
        aid = str(obs.get("id") or "").rsplit("/", 1)[-1]
        if obs.get("provider") == "openalex" and aid.startswith("A") and ENTITY_RE.fullmatch(aid):
            count = (obs.get("metrics") or {}).get("publication_count")
            targets[("author", aid)] = count if isinstance(count, int) and count >= 0 else None
    for paper in run.get("papers") or []:
        venue = paper.get("venue_details") or {}
        sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
        if (venue.get("provider") == "openalex" and sid.startswith("S")
                and ENTITY_RE.fullmatch(sid)
                and venue.get("venue_category") in {"peer_reviewed_journal", "peer_reviewed_conference"}):
            count = venue.get("works_count")
            targets[("venue", sid)] = count if isinstance(count, int) and count >= 0 else None
    return [(kind, eid, count) for (kind, eid), count in targets.items()]


def load_states(run: dict[str, Any], session: requests.Session | None = None) -> dict[tuple[str, str], dict[str, Any]]:
    """Read only this run's author and venue checkpoints in one service-role query."""
    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    targets = _targets(run)
    if not targets:
        return {}
    url, key = creds
    keys = [_cache_key(kind, eid) for kind, eid, _ in targets]
    response = (session or requests.Session()).get(
        f"{url}/rest/v1/{CACHE_TABLE}",
        headers=_cache_headers(key),
        params={"cache_key": f"in.({','.join(keys)})", "select": "cache_key,response,expires_at", "limit": 200},
        timeout=10,
    )
    response.raise_for_status()
    now = datetime.now(UTC)
    rows = response.json()
    by_key = {}
    for row in rows if isinstance(rows, list) else []:
        try:
            expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if expiry > now and isinstance(row.get("response"), dict):
            by_key[row["cache_key"]] = row["response"]
    return {(kind, eid): by_key[_cache_key(kind, eid)]
            for kind, eid, _ in targets if _cache_key(kind, eid) in by_key}


def _save_state(kind: str, entity_id: str, state: dict[str, Any], session: requests.Session) -> None:
    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    url, key = creds
    identity = _identity(kind, entity_id)
    row = {
        "cache_key": _cache_key(kind, entity_id),
        "normalized_query": identity,
        "query_hash": hashlib.sha256(identity.encode()).hexdigest(),
        "response": state,
        "model_version": "bibliometric-inventory-v1",
        "expires_at": (datetime.now(UTC) + timedelta(days=CACHE_DAYS)).isoformat(),
    }
    response = session.post(
        f"{url}/rest/v1/{CACHE_TABLE}",
        headers={**_cache_headers(key), "Prefer": "resolution=merge-duplicates,return=minimal"},
        params={"on_conflict": "cache_key"}, json=row, timeout=12,
    )
    response.raise_for_status()


def _fetch_page(kind: str, entity_id: str, cursor: str, page: int, session: requests.Session, page_size: int = PAGE_SIZE) -> tuple[dict[str, Any] | None, str | None]:
    field = "authorships.author.id" if kind == "author" else "primary_location.source.id"
    paging = ({"cursor": cursor} if os.getenv("OPENALEX_API_KEY", "").strip()
              else {"page": page})
    return _get_json_with_retry(
        session, "https://api.openalex.org/works",
        params={"filter": f"{field}:{entity_id}", "per_page": page_size,
                **paging, "select": "id,cited_by_count,publication_year"},
        timeout=12,
    )


def advance_inventory(
    run: dict[str, Any],
    session: requests.Session | None = None,
    max_pages: int = 2,
    kinds: set[str] | None = None,
) -> dict[str, Any]:
    """Advance one inventory, preserving the cursor and all deduplicated works.

    ``kinds`` lets the durable queue run author and venue inventories as
    separate jobs without either job claiming the other's work.
    """
    client = session or requests.Session()
    states = load_states(run, client)
    targets = [item for item in _targets(run) if kinds is None or item[0] in kinds]
    pending = [(kind, eid, count) for kind, eid, count in targets
               if (states.get((kind, eid)) or {}).get("status") not in {"COMPLETE", "BULK_REQUIRED", "PARTIAL"}]
    scoped_states = {(kind, eid): states.get((kind, eid))
                     for kind, eid, _count in targets}
    if not pending:
        return {"status": "complete",
                "completed": sum(s.get("status") == "COMPLETE" for s in scoped_states.values()),
                "bulk_required": sum(s.get("status") == "BULK_REQUIRED" for s in scoped_states.values()),
                "partial": sum(s.get("status") == "PARTIAL" for s in scoped_states.values()),
                "total": len(targets)}
    # Small inventories give useful exact indices first, without altering paper order.
    kind, entity_id, expected = min(pending, key=lambda item: (item[2] is None, item[2] or 0))
    state = states.get((kind, entity_id)) or {
        "provider": "openalex", "kind": kind, "entity_id": entity_id,
        "expected_count": expected, "cursor": "*", "next_page": 1, "works": [], "pages": 0,
        "page_size": PAGE_SIZE,
        "status": "IN_PROGRESS",
    }
    if expected is not None and expected > MAX_WORKS_PER_INVENTORY:
        state["status"] = "BULK_REQUIRED"
        state["reason"] = "inventory_exceeds_on_demand_limit"
        _save_state(kind, entity_id, state, client)
    else:
        for _ in range(max(1, min(max_pages, 4))):
            page = int(state.get("next_page") or (int(state.get("pages") or 0) + 1))
            # Checkpoints made before the supported 100-record page size retain
            # their original offset until complete, preventing skipped works.
            page_size = int(state.get("page_size") or 200)
            data, error = _fetch_page(kind, entity_id, str(state.get("cursor") or "*"), page, client, page_size)
            if not data or not isinstance(data.get("results"), list):
                state["status"] = "PROVIDER_UNAVAILABLE"
                state["error"] = error or "invalid_provider_response"
                break
            meta = data.get("meta") or {}
            count = meta.get("count")
            if isinstance(count, int) and count >= 0:
                state["expected_count"] = count
            works = {str(row["id"]): row for row in state.get("works") or []
                     if isinstance(row, dict) and row.get("id")}
            for item in data["results"]:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                cites = item.get("cited_by_count")
                year = item.get("publication_year")
                if not isinstance(cites, int) or cites < 0:
                    state["invalid_work_count"] = state.get("invalid_work_count", 0) + 1
                    continue
                works[str(item["id"])] = {"id": item["id"], "cited_by_count": cites,
                                          "publication_year": year if isinstance(year, int) else None}
            state["works"] = list(works.values())
            state["pages"] = int(state.get("pages") or 0) + 1
            state["cursor"] = meta.get("next_cursor")
            state["next_page"] = page + 1
            if len(works) > MAX_WORKS_PER_INVENTORY:
                state["status"] = "BULK_REQUIRED"
                state["reason"] = "inventory_exceeds_on_demand_limit"
                break
            more = (bool(state["cursor"]) if os.getenv("OPENALEX_API_KEY", "").strip()
                    else len(data["results"]) == page_size
                    and page * page_size < int(state.get("expected_count") or 0))
            if not more:
                expected_count = state.get("expected_count")
                state["status"] = "COMPLETE" if expected_count == len(works) and not state.get("invalid_work_count") else "PARTIAL"
                break
        state["retrieved_at"] = datetime.now(UTC).isoformat()
        _save_state(kind, entity_id, state, client)
    states[(kind, entity_id)] = state
    scoped_states[(kind, entity_id)] = state
    completed = sum(s.get("status") == "COMPLETE" for s in scoped_states.values())
    return {"status": state["status"], "kind": kind, "entity_id": entity_id,
            "works_fetched": len(state.get("works") or []), "expected_count": state.get("expected_count"),
            "pages": state.get("pages"), "completed": int(completed), "total": len(targets)}


def hydrate_run(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, Any]:
    """Attach only complete cached inventories to a copy of a saved run."""
    prepared = deepcopy(run)
    try:
        states = load_states(prepared, session)
    except (RuntimeError, requests.RequestException, ValueError):
        return prepared
    for obs in prepared.get("author_observations") or []:
        aid = str(obs.get("id") or "").rsplit("/", 1)[-1]
        state = states.get(("author", aid))
        if state and state.get("status") == "COMPLETE" and obs.get("provider") == "openalex":
            if not isinstance(obs.get("metrics"), dict):
                obs["metrics"] = {}
            metrics = obs["metrics"]
            metrics["inventory_status"] = "COMPLETE"
            metrics["works_inventory"] = state["works"]
            metrics["inventory_provider"] = "openalex"
            metrics["inventory_retrieved_at"] = state.get("retrieved_at")
    for paper in prepared.get("papers") or []:
        venue = paper.get("venue_details") or {}
        sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
        state = states.get(("venue", sid))
        if state and state.get("status") == "COMPLETE" and venue.get("provider") == "openalex":
            venue["inventory_status"] = "COMPLETE"
            venue["works_inventory"] = state["works"]
            venue["inventory_provider"] = "openalex"
            venue["inventory_retrieved_at"] = state.get("retrieved_at")
    try:
        from .venue_metric_registry import load_openalex_venue_metrics
        venue_metrics = load_openalex_venue_metrics(prepared, session)
    except (RuntimeError, requests.RequestException, ValueError):
        venue_metrics = {}
    try:
        from .venue_metric_registry import load_registry_venue_metrics, normalize_issn
        registry_metrics = load_registry_venue_metrics(prepared, session)
    except (RuntimeError, requests.RequestException, ValueError):
        registry_metrics = {}
        normalize_issn = None  # type: ignore[assignment]
    if registry_metrics and normalize_issn is not None:
        for paper in prepared.get("papers") or []:
            venue = paper.get("venue_details") or {}
            for key in ("issn_l", "issn"):
                raw = venue.get(key)
                candidates = raw if isinstance(raw, list) else [raw]
                matched = next(
                    (registry_metrics[issn] for issn in map(normalize_issn, candidates)
                     if issn in registry_metrics),
                    None,
                )
                if matched:
                    venue["registry_metrics"] = matched
                    break
    for paper in prepared.get("papers") or []:
        venue = paper.get("venue_details") or {}
        sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
        metric = venue_metrics.get(sid)
        if metric and venue.get("provider") == "openalex":
            venue["openalex_2yr_mean_citedness"] = metric["metric_value"]
            venue["metric_registry_source"] = "supabase.venue_metric_registry"
            venue["metric_registry_version"] = metric.get("dataset_version")
            venue["metric_registry_hash"] = metric.get("dataset_hash")
    try:
        oc_states = load_opencitations_states(prepared, session)
    except (RuntimeError, requests.RequestException, ValueError):
        oc_states = {}
    for paper in prepared.get("papers") or []:
        doi = str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
        state = oc_states.get(doi)
        if state and state.get("status") == "COMPLETE":
            paper["opencitations_metrics"] = state
    try:
        s2_states = load_semantic_scholar_states(prepared, session)
    except (RuntimeError, requests.RequestException, ValueError):
        s2_states = {}
    for paper in prepared.get("papers") or []:
        doi = str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
        state = s2_states.get(doi)
        if not state or state.get("status") != "COMPLETE":
            continue
        if paper.get("influential_citations") is None:
            paper["influential_citations"] = state.get("influential_citations")
        if paper.get("reference_count") is None:
            paper["reference_count"] = state.get("reference_count")
        ids = paper.setdefault("identifiers", {})
        if state.get("paper_id"):
            ids["semantic_scholar_id"] = ids.get("semantic_scholar_id") or state["paper_id"]
        if state.get("citation_count") is not None:
            observations = paper.setdefault("citation_observations", [])
            if not any(o.get("provider") == "semantic_scholar" for o in observations):
                observations.append({"provider": "semantic_scholar", "count": state["citation_count"]})
    return prepared


def _opencitations_dois(run: dict[str, Any]) -> list[str]:
    return list(dict.fromkeys(
        doi for paper in run.get("papers") or []
        if (doi := str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/"))
    ))


def load_opencitations_states(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, dict[str, Any]]:
    """Read provider-scoped DOI citation classifications from the shared cache."""
    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    dois = _opencitations_dois(run)
    if not dois:
        return {}
    url, key = creds
    keys = [_cache_key("paper_oc", doi) for doi in dois]
    response = (session or requests.Session()).get(
        f"{url}/rest/v1/{CACHE_TABLE}", headers=_cache_headers(key),
        params={"cache_key": f"in.({','.join(keys)})", "select": "cache_key,response,expires_at", "limit": 100},
        timeout=10,
    )
    response.raise_for_status()
    now = datetime.now(UTC)
    by_key: dict[str, dict[str, Any]] = {}
    payload = response.json()
    for row in payload if isinstance(payload, list) else []:
        try:
            expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if expiry > now and isinstance(row.get("response"), dict):
            by_key[row["cache_key"]] = row["response"]
    return {doi: by_key[_cache_key("paper_oc", doi)] for doi in dois
            if _cache_key("paper_oc", doi) in by_key}


def load_semantic_scholar_states(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, dict[str, Any]]:
    """Read identifier-verified batch observations without changing saved runs."""
    creds = _credentials()
    if not creds:
        raise RuntimeError("metric_cache_not_configured")
    dois = _opencitations_dois(run)
    if not dois:
        return {}
    url, key = creds
    keys = [_cache_key("paper_s2", doi) for doi in dois]
    response = (session or requests.Session()).get(
        f"{url}/rest/v1/{CACHE_TABLE}", headers=_cache_headers(key),
        params={"cache_key": f"in.({','.join(keys)})", "select": "cache_key,response,expires_at", "limit": 100},
        timeout=10,
    )
    response.raise_for_status()
    now = datetime.now(UTC)
    payload = response.json()
    by_key: dict[str, dict[str, Any]] = {}
    for row in payload if isinstance(payload, list) else []:
        try:
            expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if expiry > now and isinstance(row.get("response"), dict):
            by_key[row["cache_key"]] = row["response"]
    return {doi: by_key[_cache_key("paper_s2", doi)] for doi in dois
            if _cache_key("paper_s2", doi) in by_key}


def advance_semantic_scholar(run: dict[str, Any], session: requests.Session | None = None) -> dict[str, Any]:
    """Retry all still-unresolved DOI IDs through the official 500-ID batch API."""
    client = session or requests.Session()
    target_dois = _opencitations_dois(run)
    states = load_semantic_scholar_states(run, client)
    pending = [doi for doi in target_dois if (states.get(doi) or {}).get("status")
               not in {"COMPLETE", "NOT_FOUND", "IDENTITY_MISMATCH"}]
    if not pending:
        return {"status": "complete", "completed": len(states), "total": len(target_dois),
                "identity_mismatches": sum(s.get("status") == "IDENTITY_MISMATCH"
                                           for s in states.values())}
    headers = {"Accept": "application/json"}
    if key := os.getenv("SEMANTIC_SCHOLAR_API_KEY", "").strip():
        headers["x-api-key"] = key
    try:
        response = client.post(
            "https://api.semanticscholar.org/graph/v1/paper/batch",
            params={"fields": "paperId,externalIds,citationCount,influentialCitationCount,referenceCount,url"},
            headers=headers, json={"ids": [f"DOI:{doi}" for doi in pending[:100]]}, timeout=20,
        )
        if response.status_code == 429:
            return {"status": "rate_limited", "http_status": 429,
                    "completed": len(states), "total": len(target_dois)}
        response.raise_for_status()
        items = response.json()
        if not isinstance(items, list) or len(items) != min(len(pending), 100):
            raise ValueError("invalid_semantic_scholar_batch")
    except (requests.RequestException, ValueError) as exc:
        return {"status": "provider_unavailable", "error": type(exc).__name__,
                "completed": len(states), "total": len(target_dois)}
    for doi, item in zip(pending[:100], items, strict=True):
        state: dict[str, Any] = {"provider": "semantic_scholar", "doi": doi,
                                 "retrieved_at": datetime.now(UTC).isoformat(),
                                 "http_status": response.status_code}
        if isinstance(item, dict) and item.get("paperId"):
            returned = str((item.get("externalIds") or {}).get("DOI") or "").lower().removeprefix("https://doi.org/")
            if returned != doi:
                state.update({"status": "IDENTITY_MISMATCH", "returned_doi": returned})
            else:
                state.update({"status": "COMPLETE", "paper_id": item["paperId"],
                              "citation_count": item.get("citationCount"),
                              "influential_citations": item.get("influentialCitationCount"),
                              "reference_count": item.get("referenceCount"),
                              "source_url": item.get("url")})
        else:
            state["status"] = "NOT_FOUND"
        _save_state("paper_s2", doi, state, client)
        states[doi] = state
    return {"status": "pending", "completed": sum(
        state.get("status") in {"COMPLETE", "NOT_FOUND", "IDENTITY_MISMATCH"} for state in states.values()),
        "total": len(target_dois)}


def advance_opencitations(run: dict[str, Any], session: requests.Session | None = None,
                          max_papers: int = 3) -> dict[str, Any]:
    """Fetch bounded incoming edges; do not mix OpenCitations counts with OpenAlex."""
    client = session or requests.Session()
    dois = _opencitations_dois(run)
    states = load_opencitations_states(run, client)
    pending = [doi for doi in dois if (states.get(doi) or {}).get("status")
               not in {"COMPLETE", "NOT_FOUND"}]
    if not pending:
        return {"status": "complete", "completed": sum(
            state.get("status") == "COMPLETE" for state in states.values()),
            "total": len(dois)}
    processed = 0
    for doi in pending[:max(1, min(max_papers, 5))]:
        state: dict[str, Any] = {"provider": "opencitations", "doi": doi,
                                 "retrieved_at": datetime.now(UTC).isoformat()}
        try:
            response = client.get(
                f"https://api.opencitations.net/index/v2/citations/doi:{doi}",
                headers={"Accept": "application/json"}, timeout=15,
            )
            state["http_status"] = response.status_code
            state["response_sha256"] = hashlib.sha256(response.content).hexdigest()
            if response.status_code == 429:
                return {"status": "rate_limited", "completed": len(states),
                        "total": len(dois), "processed": processed}
            if response.status_code == 404:
                state["status"] = "NOT_FOUND"
            else:
                response.raise_for_status()
                edges = response.json()
                if not isinstance(edges, list):
                    raise ValueError("invalid_opencitations_response")
                classes = [str(edge.get("author_sc") or "").lower()
                           for edge in edges if isinstance(edge, dict)]
                state.update({
                    "status": "COMPLETE", "incoming_citation_count": len(edges),
                    "author_self_count": classes.count("yes"),
                    "author_nonself_count": classes.count("no"),
                    "classification_complete": len(classes) == len(edges)
                    and all(value in {"yes", "no"} for value in classes),
                    "scope": "OpenCitations indexed incoming edges only",
                })
        except (requests.RequestException, ValueError) as exc:
            return {"status": "provider_unavailable", "error": type(exc).__name__,
                    "completed": len(states), "total": len(dois), "processed": processed}
        _save_state("paper_oc", doi, state, client)
        states[doi] = state
        processed += 1
    return {"status": "pending", "completed": sum(
        state.get("status") == "COMPLETE" for state in states.values()),
        "total": len(dois), "processed": processed}
