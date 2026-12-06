"""Cached O(1) venue aggregates and supplementary paper metric enrichment.

Avoids downloading entire venue histories when O(1) OpenAlex filter counts
provide exact i100-index, cited percentage, and uncited percentage. Also
caches PMID->iCite RCR, authorized Mendeley reader counts, and authorized
Altmetric scores in ``bibliometric_inventory_cache``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import requests

from .enrichment import enrich_icite_papers
from .inventory_enrichment import (
    CACHE_TABLE,
    ENTITY_RE,
    _cache_headers,
    _cache_key,
    _credentials,
    _opencitations_dois,
    _save_state,
)
from .provider_connectors import (
    fetch_altmetric_scores,
    fetch_mendeley_reader_counts,
    fetch_openalex_venue_aggregates,
    resolve_pmids_for_dois,
)

MAX_VENUE_AGG_PER_STEP = 5
MAX_CACHE_READ = 200
CACHE_TIMEOUT = 10


def _venue_source_ids(run: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for paper in run.get("papers") or []:
        venue = paper.get("venue_details") or {}
        sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
        if (
            venue.get("provider") == "openalex"
            and sid.startswith("S")
            and ENTITY_RE.fullmatch(sid)
            and venue.get("venue_category") in {"peer_reviewed_journal", "peer_reviewed_conference"}
            and sid not in seen
        ):
            seen.add(sid)
            ids.append(sid)
    return ids


def _read_cached_kind(
    kind: str,
    ids: list[str],
    session: requests.Session | None = None,
) -> dict[str, dict[str, Any]]:
    creds = _credentials()
    if not creds or not ids:
        return {}
    url, key = creds
    keys = [_cache_key(kind, eid) for eid in ids]
    resp = (session or requests.Session()).get(
        f"{url}/rest/v1/{CACHE_TABLE}",
        headers=_cache_headers(key),
        params={
            "cache_key": f"in.({','.join(keys)})",
            "select": "cache_key,response,expires_at",
            "limit": MAX_CACHE_READ,
        },
        timeout=CACHE_TIMEOUT,
    )
    resp.raise_for_status()
    now = datetime.now(UTC)
    by_key: dict[str, dict[str, Any]] = {}
    payload = resp.json()
    for row in payload if isinstance(payload, list) else []:
        try:
            expiry = datetime.fromisoformat(str(row.get("expires_at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if expiry > now and isinstance(row.get("response"), dict):
            by_key[row["cache_key"]] = row["response"]
    return {
        eid: by_key[_cache_key(kind, eid)]
        for eid in ids
        if _cache_key(kind, eid) in by_key
    }


def advance_venue_aggregates(
    run: dict[str, Any],
    session: requests.Session | None = None,
    max_venues: int = MAX_VENUE_AGG_PER_STEP,
) -> dict[str, Any]:
    """Fetch O(1) OpenAlex aggregate counts for venues without full history downloads."""
    client = session or requests.Session()
    sids = _venue_source_ids(run)
    if not sids:
        return {"status": "complete", "completed": 0, "total": 0}
    states = _read_cached_kind("venue_agg", sids, client)
    pending = [sid for sid in sids if (states.get(sid) or {}).get("status") != "COMPLETE"]
    if not pending:
        return {"status": "complete", "completed": len(sids), "total": len(sids)}

    processed = 0
    for sid in pending[: max(1, min(max_venues, MAX_VENUE_AGG_PER_STEP))]:
        result = fetch_openalex_venue_aggregates(sid, session=client)
        status = result.get("status")
        if status in {"BUDGET_EXHAUSTED", "PROVIDER_RATE_LIMITED", "PROVIDER_UNAVAILABLE"}:
            return {
                "status": str(status).lower(),
                "completed": sum(s.get("status") == "COMPLETE" for s in states.values()),
                "total": len(sids),
                "processed": processed,
            }
        if status == "COMPLETE":
            _save_state("venue_agg", sid, result, client)
            states[sid] = result
            processed += 1
    completed = sum(s.get("status") == "COMPLETE" for s in states.values())
    return {
        "status": "complete" if completed == len(sids) else "pending",
        "completed": completed,
        "total": len(sids),
        "processed": processed,
    }


def advance_paper_extras(
    run: dict[str, Any],
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Enrich DOIs with PMID->iCite RCR, Mendeley readers, and Altmetric scores."""
    client = session or requests.Session()
    dois = _opencitations_dois(run)
    if not dois:
        return {"status": "complete", "completed": 0, "total": 0}
    states = _read_cached_kind("paper_extras", dois, client)
    pending_dois = [d for d in dois if (states.get(d) or {}).get("status") != "COMPLETE"]
    if not pending_dois:
        return {"status": "complete", "completed": len(dois), "total": len(dois)}

    papers_by_doi: dict[str, dict[str, Any]] = {}
    for paper in run.get("papers") or []:
        doi = str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
        if doi in pending_dois and doi not in papers_by_doi:
            papers_by_doi[doi] = {
                "doi": doi,
                "identifiers": dict(paper.get("identifiers") or {}),
            }

    target_list = list(papers_by_doi.values())
    epmc = resolve_pmids_for_dois(target_list, session=client)
    icite = enrich_icite_papers(target_list, session=client)
    mendeley = fetch_mendeley_reader_counts(pending_dois, session=client)
    altmetric = fetch_altmetric_scores(pending_dois, session=client)

    now = datetime.now(UTC).isoformat()
    for doi in pending_dois:
        p_stub = papers_by_doi.get(doi) or {}
        state: dict[str, Any] = {
            "status": "COMPLETE",
            "doi": doi,
            "retrieved_at": now,
            "pubmed_id": (p_stub.get("identifiers") or {}).get("pubmed_id"),
            "icite_metrics": p_stub.get("icite_metrics"),
            "mendeley_status": mendeley.get("status"),
            "altmetric_status": altmetric.get("status"),
        }
        if doi in (mendeley.get("counts") or {}):
            state["mendeley_metrics"] = {
                "provider": "mendeley",
                "reader_count": mendeley["counts"][doi],
                "retrieved_at": now,
            }
        if doi in (altmetric.get("scores") or {}):
            state["altmetric_metrics"] = {
                "provider": "altmetric",
                "score": altmetric["scores"][doi],
                "retrieved_at": now,
            }
        _save_state("paper_extras", doi, state, client)
        states[doi] = state

    return {
        "status": "complete",
        "completed": len(states),
        "total": len(dois),
        "epmc": epmc,
        "icite": icite,
        "mendeley": mendeley.get("status"),
        "altmetric": altmetric.get("status"),
    }


def hydrate_supplementary(
    prepared: dict[str, Any],
    session: requests.Session | None = None,
) -> None:
    """Attach cached O(1) venue aggregates and paper extras onto a run copy."""
    sids = _venue_source_ids(prepared)
    if sids:
        try:
            agg_states = _read_cached_kind("venue_agg", sids, session)
        except (RuntimeError, requests.RequestException, ValueError):
            agg_states = {}
        for paper in prepared.get("papers") or []:
            venue = paper.get("venue_details") or {}
            sid = str(venue.get("id") or "").rsplit("/", 1)[-1]
            agg = agg_states.get(sid)
            if agg and agg.get("status") == "COMPLETE" and venue.get("provider") == "openalex":
                venue["openalex_aggregates"] = agg

    dois = _opencitations_dois(prepared)
    if dois:
        try:
            extra_states = _read_cached_kind("paper_extras", dois, session)
        except (RuntimeError, requests.RequestException, ValueError):
            extra_states = {}
        for paper in prepared.get("papers") or []:
            doi = str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
            st = extra_states.get(doi)
            if not st or st.get("status") != "COMPLETE":
                continue
            if st.get("pubmed_id"):
                paper.setdefault("identifiers", {}).setdefault("pubmed_id", st["pubmed_id"])
            if st.get("icite_metrics") and not paper.get("icite_metrics"):
                paper["icite_metrics"] = st["icite_metrics"]
            if st.get("mendeley_metrics") and not paper.get("mendeley_metrics"):
                paper["mendeley_metrics"] = st["mendeley_metrics"]
            if st.get("altmetric_metrics") and not paper.get("altmetric_metrics"):
                paper["altmetric_metrics"] = st["altmetric_metrics"]
