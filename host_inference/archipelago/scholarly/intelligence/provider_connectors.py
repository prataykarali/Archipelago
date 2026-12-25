"""Authorized, budget-aware connectors for supplementary bibliometric providers.

All credentials are read strictly from server-side environment variables and
never written to logs, caches, responses, or exported workbooks.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import os
import re
from typing import Any

import requests

from .budget_guard import reserve_budget
from .enrichment import _get_json_with_retry
from .http_pool import pooled_session

SOURCE_ID_RE = re.compile(r"^S\d+$")
DOI_CLEAN_PREFIX = "https://doi.org/"
EPMC_BATCH_SIZE = 15
DEFAULT_TIMEOUT = 10
VENUE_AGG_COST = 3
VENUE_AGG_WORKERS = 3
MENDELEY_TOKEN_URL = "https://api.mendeley.com/oauth/token"
MENDELEY_CATALOG_URL = "https://api.mendeley.com/catalog"
ALTMETRIC_DOI_URL = "https://api.altmetric.com/v1/doi"
EPMC_SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
OPENALEX_WORKS_URL = "https://api.openalex.org/works"


def _norm_doi(raw: Any) -> str:
    return str(raw or "").strip().lower().removeprefix(DOI_CLEAN_PREFIX)


def fetch_openalex_venue_aggregates(
    source_id: str,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Fetch exact O(1) venue counts (uncited, i100) without downloading histories."""
    sid = str(source_id or "").rsplit("/", 1)[-1]
    if not SOURCE_ID_RE.fullmatch(sid):
        return {"status": "INVALID_ID", "source_id": sid}
    client = session or pooled_session()
    allowed, budget = reserve_budget("openalex", cost=VENUE_AGG_COST, session=client)
    if not allowed:
        return {"status": "BUDGET_EXHAUSTED", "source_id": sid, "budget": budget}

    queries = (
        ("total_works", f"primary_location.source.id:{sid}"),
        ("uncited_works", f"primary_location.source.id:{sid},cited_by_count:0"),
        ("i100_count", f"primary_location.source.id:{sid},cited_by_count:>99"),
    )

    def _fetch_count(filt: str) -> tuple[dict[str, Any] | None, str | None]:
        return _get_json_with_retry(
            client,
            OPENALEX_WORKS_URL,
            params={"filter": filt, "per_page": 1, "select": "id"},
            timeout=DEFAULT_TIMEOUT,
        )

    counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=VENUE_AGG_WORKERS) as executor:
        futures = [(field, executor.submit(_fetch_count, filt)) for field, filt in queries]
        results = [(field, fut.result()) for field, fut in futures]

    for field, (data, err) in results:
        if not data or not isinstance(data.get("meta"), dict):
            return {"status": err or "PROVIDER_UNAVAILABLE", "source_id": sid}
        val = data["meta"].get("count")
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            return {"status": "INVALID_RESPONSE", "source_id": sid}
        counts[field] = val

    total = counts["total_works"]
    uncited = min(counts["uncited_works"], total)
    cited = max(0, total - uncited)
    return {
        "status": "COMPLETE",
        "provider": "openalex",
        "source_id": sid,
        "total_works": total,
        "uncited_works": uncited,
        "cited_works": cited,
        "i100_count": counts["i100_count"],
        "retrieved_at": datetime.now(UTC).isoformat(),
    }


def resolve_pmids_for_dois(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Resolve missing PMIDs from DOIs via Europe PMC so NIH iCite can supply RCR."""
    by_doi: dict[str, dict[str, Any]] = {}
    for paper in papers:
        ids = paper.get("identifiers") or {}
        if str(ids.get("pubmed_id") or ids.get("pmid") or "").rsplit("/", 1)[-1].isdigit():
            continue
        doi = _norm_doi(paper.get("doi"))
        if doi:
            by_doi[doi] = paper
    if not by_doi:
        return {"status": "complete", "resolved": 0, "requested": 0}

    client = session or pooled_session()
    resolved = 0
    dois = list(by_doi)
    for start in range(0, len(dois), EPMC_BATCH_SIZE):
        chunk = dois[start : start + EPMC_BATCH_SIZE]
        allowed, budget = reserve_budget("europe_pmc", cost=1, session=client)
        if not allowed:
            return {
                "status": "BUDGET_EXHAUSTED",
                "resolved": resolved,
                "requested": len(dois),
                "budget": budget,
            }
        query = " OR ".join(
            f'DOI:"{doi.replace(chr(92), "").replace(chr(34), "")}"' for doi in chunk
        )
        try:
            resp = client.get(
                EPMC_SEARCH_URL,
                params={"query": query, "format": "json", "pageSize": len(chunk)},
                timeout=DEFAULT_TIMEOUT,
            )
            if resp.status_code == 429:
                return {"status": "rate_limited", "resolved": resolved, "requested": len(dois)}
            resp.raise_for_status()
            payload = resp.json()
        except (requests.RequestException, ValueError):
            return {"status": "provider_unavailable", "resolved": resolved, "requested": len(dois)}

        results = (payload.get("resultList") or {}).get("result") or []
        for item in results if isinstance(results, list) else []:
            if not isinstance(item, dict):
                continue
            doi = _norm_doi(item.get("doi"))
            pmid = str(item.get("pmid") or "").strip()
            if doi in by_doi and pmid.isdigit():
                by_doi[doi].setdefault("identifiers", {})["pubmed_id"] = pmid
                resolved += 1
    return {"status": "complete", "resolved": resolved, "requested": len(dois)}


def _mendeley_access_token(client: requests.Session) -> str | None:
    client_id = os.getenv("MENDELEY_CLIENT_ID", "").strip()
    client_secret = os.getenv("MENDELEY_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return None
    try:
        resp = client.post(
            MENDELEY_TOKEN_URL,
            data={"grant_type": "client_credentials", "scope": "all"},
            auth=(client_id, client_secret),
            timeout=DEFAULT_TIMEOUT,
        )
        if not resp.ok:
            return None
        token = resp.json().get("access_token")
        return str(token) if token else None
    except (requests.RequestException, ValueError):
        return None


def fetch_mendeley_reader_counts(
    dois: list[str],
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Fetch authorized Mendeley catalog reader counts via server-side OAuth."""
    if not (os.getenv("MENDELEY_CLIENT_ID", "").strip() and os.getenv("MENDELEY_CLIENT_SECRET", "").strip()):
        return {"status": "CREDENTIALS_REQUIRED", "counts": {}}
    client = session or pooled_session()
    token = _mendeley_access_token(client)
    if not token:
        return {"status": "AUTH_FAILED", "counts": {}}

    counts: dict[str, int] = {}
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.mendeley-document.1+json"}
    for raw_doi in dois:
        doi = _norm_doi(raw_doi)
        if not doi:
            continue
        allowed, _budget = reserve_budget("mendeley", cost=1, session=client)
        if not allowed:
            return {"status": "BUDGET_EXHAUSTED", "counts": counts}
        try:
            resp = client.get(
                MENDELEY_CATALOG_URL,
                params={"doi": doi, "view": "stats"},
                headers=headers,
                timeout=DEFAULT_TIMEOUT,
            )
            if resp.status_code == 429:
                return {"status": "rate_limited", "counts": counts}
            if not resp.ok:
                continue
            items = resp.json()
            if isinstance(items, list) and items and isinstance(items[0], dict):
                readers = items[0].get("reader_count")
                if isinstance(readers, int) and not isinstance(readers, bool) and readers >= 0:
                    counts[doi] = readers
        except (requests.RequestException, ValueError):
            continue
    return {"status": "COMPLETE", "counts": counts}


def fetch_altmetric_scores(
    dois: list[str],
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Fetch authorized Altmetric Attention Scores when ALTMETRIC_API_KEY is set."""
    api_key = os.getenv("ALTMETRIC_API_KEY", "").strip()
    if not api_key:
        return {"status": "LICENSE_REQUIRED", "scores": {}}
    client = session or pooled_session()
    scores: dict[str, float] = {}
    for raw_doi in dois:
        doi = _norm_doi(raw_doi)
        if not doi:
            continue
        allowed, _budget = reserve_budget("altmetric", cost=1, session=client)
        if not allowed:
            return {"status": "BUDGET_EXHAUSTED", "scores": scores}
        try:
            from urllib.parse import quote

            if not doi.startswith("10.") or any(ch in doi for ch in ("..", "?", "#")):
                continue
            resp = client.get(
                f"{ALTMETRIC_DOI_URL}/{quote(doi, safe='')}",
                params={"key": api_key},
                timeout=DEFAULT_TIMEOUT,
            )
            if resp.status_code == 429:
                return {"status": "rate_limited", "scores": scores}
            if not resp.ok:
                continue
            payload = resp.json()
            score = payload.get("score") if isinstance(payload, dict) else None
            if isinstance(score, (int, float)) and not isinstance(score, bool) and score >= 0:
                scores[doi] = float(score)
        except (requests.RequestException, ValueError):
            continue
    return {"status": "COMPLETE", "scores": scores}
