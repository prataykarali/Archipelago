"""Batched, cached, rate-limit-aware Stage-2 scholarly enrichment."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import os
import re
import threading
import time
from typing import Any

import requests

from archipelago.scholarly.discovery.resilient_http import reliability_client
from archipelago.scholarly.discovery.scholar_deeplink import generate_scholar_author_url

AUTHOR_ID = re.compile(r"^(?:https://openalex\.org/)?(A\d+)$")
SOURCE_ID = re.compile(r"^(?:https://openalex\.org/)?(S\d+)$")
ISSN_ID = re.compile(r"^\d{4}-\d{3}[\dXx]$")
ORCID_RE = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])")
BATCH_SIZE = 50
DEFAULT_AUTHOR_BATCHES = 4
DEFAULT_TIMEOUT_SECONDS = 8
FAST_ENRICH_WAIT_SECONDS = 12
MAX_RETRIES = 2
VENUE_ISSN_WORKERS = 6
DEFERRED_BACKGROUND_STATUS = "deferred_background"

_AUTHOR_CACHE: dict[str, dict[str, Any]] = {}
_S2_AUTHOR_CACHE: dict[str, dict[str, Any]] = {}
_ORCID_CACHE: dict[str, dict[str, Any]] = {}
_VENUE_CACHE: dict[str, dict[str, Any]] = {}
_ISSN_SOURCE_CACHE: dict[str, str | None] = {}
_CACHE_LOCK = threading.Lock()
_ISSN_CACHE_LOCK = threading.Lock()


def _get_json_with_retry(
    client: requests.Session,
    url: str,
    params: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[dict[str, Any] | None, str | None]:
    """Execute GET with rate-limit-aware backoff; return (payload, error_status)."""
    if url.startswith("https://api.openalex.org/"):
        extra: dict[str, Any] = {}
        if api_key := os.getenv("OPENALEX_API_KEY", "").strip():
            extra["api_key"] = api_key
        mailto = (
            os.getenv("OPENALEX_MAILTO", "").strip()
            or os.getenv("ARCHIPELAGO_CONTACT_EMAIL", "").strip()
        )
        if mailto:
            extra["mailto"] = mailto
        if extra:
            params = {**extra, **(params or {})}
    oa_key_fallback_tried = False
    for attempt in range(MAX_RETRIES + 1):
        try:
            resp = client.get(url, params=params, timeout=timeout)
            if (
                url.startswith("https://api.openalex.org/")
                and not oa_key_fallback_tried
                and params
                and "api_key" in params
                and resp.status_code in {401, 403, 429}
            ):
                oa_key_fallback_tried = True
                params = {k: v for k, v in params.items() if k != "api_key"}
                resp = client.get(url, params=params, timeout=timeout)
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < MAX_RETRIES:
                    retry_after = resp.headers.get("Retry-After", "").strip()
                    wait = 0.4 * (attempt + 1)
                    if retry_after.isdigit():
                        wait = min(3.0, max(0.4, float(retry_after)))
                    time.sleep(wait)
                    continue
                return (
                    None,
                    "PROVIDER_RATE_LIMITED" if resp.status_code == 429 else "PROVIDER_ERROR",
                )
            resp.raise_for_status()
            data = resp.json()
            return (data if isinstance(data, dict) else None), None
        except (requests.RequestException, ValueError):
            if attempt < MAX_RETRIES:
                time.sleep(0.3)
                continue
            return None, "PROVIDER_UNAVAILABLE"
    return None, "RETRY_EXHAUSTED"


def _author_observation_from_oa(
    author_id: str,
    fallback_name: str,
    fallback_orcid: str | None,
    data: dict[str, Any],
    observed_at: str,
) -> dict[str, Any]:
    stats = data.get("summary_stats") or {}
    counts = data.get("counts_by_year")
    years = [c.get("year") for c in (counts or []) if isinstance(c.get("year"), int)]
    affs = []
    current_affs = []
    latest_aff_year = -1
    for entry in data.get("affiliations") or []:
        inst = entry.get("institution") or {}
        if inst.get("display_name"):
            yrs = [y for y in (entry.get("years") or []) if isinstance(y, int)]
            aff_item = {
                "institution": inst.get("display_name"),
                "institution_id": inst.get("id"),
                "ror": inst.get("ror"),
                "country_code": inst.get("country_code"),
                "type": inst.get("type"),
                "years": yrs,
            }
            affs.append(aff_item)
            if yrs and max(yrs) > latest_aff_year:
                latest_aff_year = max(yrs)
                current_affs = [aff_item]
            elif yrs and max(yrs) == latest_aff_year:
                current_affs.append(aff_item)
    name = data.get("display_name") or fallback_name
    orcid_val = data.get("orcid") or fallback_orcid
    return {
        "id": author_id,
        "name": name,
        "aliases": data.get("display_name_alternatives") or [],
        "orcid": orcid_val,
        "identity_status": "provider_linked",
        "identity_confidence": "high_provider_id",
        "enrichment_status": "AVAILABLE",
        "provider": "openalex",
        "source_url": f"https://openalex.org/{author_id}",
        "google_scholar_search_url": generate_scholar_author_url(name),
        "google_scholar_profile_url": None,
        "google_scholar_status": "NOT_AVAILABLE",
        "retrieved_at": observed_at,
        "metrics": {
            "publication_count": data.get("works_count"),
            "citation_count": data.get("cited_by_count"),
            "h_index": stats.get("h_index"),
            "i10_index": stats.get("i10_index"),
            "2yr_mean_citedness": stats.get("2yr_mean_citedness"),
            "counts_by_year": sorted(
                (row for row in counts if isinstance(row.get("year"), int)),
                key=lambda row: row["year"],
                reverse=True,
            )[:10] if isinstance(counts, list) else None,
            "earliest_year": min(years) if years else None,
            "latest_year": max(years) if years else None,
            "definition": "OpenAlex indexed works and citations at retrieval time",
            "coverage": "OpenAlex corpus; may omit works and citations",
            "author_id": author_id,
        },
        "affiliations": affs,
        "current_affiliations": current_affs or affs[:1],
        "topics": [
            entry.get("display_name")
            for entry in data.get("topics") or []
            if entry.get("display_name")
        ][:10],
    }


def enrich_authors(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_batches: int = DEFAULT_AUTHOR_BATCHES,
) -> list[dict[str, Any]]:
    """Fetch OpenAlex metrics in bounded 50-ID batches for all eligible author IDs."""
    client = session or requests.Session()
    observations: list[dict[str, Any]] = []
    targets: dict[str, tuple[str, str | None]] = {}
    for paper in papers:
        provider_ids = paper.get("source_metadata", {}).get("author_openalex_ids") or []
        for index, author in enumerate(paper.get("authors") or []):
            candidate = provider_ids[index] if index < len(provider_ids) else None
            match = AUTHOR_ID.fullmatch(candidate) if isinstance(candidate, str) else None
            if match and match.group(1) not in targets:
                targets[match.group(1)] = (author.get("name") or "Unknown", author.get("orcid"))

    pending_ids: list[str] = []
    with _CACHE_LOCK:
        for aid in targets:
            if aid in _AUTHOR_CACHE:
                observations.append(_AUTHOR_CACHE[aid])
            else:
                pending_ids.append(aid)

    batches_used = 0
    for start in range(0, len(pending_ids), BATCH_SIZE):
        chunk = pending_ids[start : start + BATCH_SIZE]
        observed_at = datetime.now(UTC).isoformat()
        if batches_used >= max_batches:
            for aid in chunk:
                name, orcid = targets[aid]
                observations.append(
                    {
                        "id": aid,
                        "name": name,
                        "orcid": orcid,
                        "identity_status": "provider_linked",
                        "enrichment_status": "ENRICHMENT_PENDING",
                        "metrics": None,
                        "provider": "openalex",
                        "retrieved_at": observed_at,
                        "error": "ENRICHMENT_PENDING",
                    }
                )
            continue
        batches_used += 1
        data, err = _get_json_with_retry(
            client,
            "https://api.openalex.org/authors",
            params={"filter": f"openalex_id:{'|'.join(chunk)}", "per-page": len(chunk)},
        )
        if not data or not isinstance(data.get("results"), list):
            for aid in chunk:
                name, orcid = targets[aid]
                observations.append(
                    {
                        "id": aid,
                        "name": name,
                        "orcid": orcid,
                        "identity_status": "provider_linked",
                        "enrichment_status": err or "PROVIDER_UNAVAILABLE",
                        "metrics": None,
                        "provider": "openalex",
                        "retrieved_at": observed_at,
                        "error": err or "author_lookup_unavailable",
                    }
                )
            continue
        returned: dict[str, dict[str, Any]] = {
            str(item.get("id") or "").rsplit("/", 1)[-1]: item
            for item in data["results"]
            if item.get("id")
        }
        for aid in chunk:
            name, orcid = targets[aid]
            item = returned.get(aid)
            if item is None:
                observations.append(
                    {
                        "id": aid,
                        "name": name,
                        "orcid": orcid,
                        "identity_status": "provider_linked",
                        "enrichment_status": "PROVIDER_FIELD_ABSENT",
                        "metrics": None,
                        "provider": "openalex",
                        "retrieved_at": observed_at,
                        "error": "author_not_returned_in_batch",
                    }
                )
                continue
            obs = _author_observation_from_oa(aid, name, orcid, item, observed_at)
            with _CACHE_LOCK:
                _AUTHOR_CACHE[aid] = obs
            observations.append(obs)
    return observations


def enrich_venues(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
) -> dict[str, dict[str, Any]]:
    """Batch-enrich OpenAlex source/venue records without conflating licensed metrics."""
    client = session or requests.Session()
    by_id: dict[str, dict[str, Any]] = {}
    to_fetch: list[str] = []
    paper_candidates: list[tuple[dict[str, Any], dict[str, Any], list[str]]] = []
    missing_issns: list[str] = []
    seen_missing: set[str] = set()
    for paper in papers:
        metadata = paper.get("source_metadata") or {}
        if metadata.get("venue_id"):
            continue
        other_issns = metadata.get("venue_issn") or []
        if isinstance(other_issns, str):
            other_issns = [other_issns]
        valid_issns: list[str] = []
        for raw_issn in [metadata.get("venue_issn_l"), *other_issns]:
            issn = str(raw_issn or "").strip().upper()
            if not ISSN_ID.fullmatch(issn):
                continue
            valid_issns.append(issn)
            with _ISSN_CACHE_LOCK:
                is_cached = issn in _ISSN_SOURCE_CACHE
            if not is_cached and issn not in seen_missing:
                seen_missing.add(issn)
                missing_issns.append(issn)
        if valid_issns:
            paper_candidates.append((paper, metadata, valid_issns))

    if missing_issns:
        use_worker_session = session is None or (
            type(session) is requests.Session and "get" not in getattr(session, "__dict__", {})
        )

        def _lookup_issn(issn: str) -> tuple[str, str | None]:
            if use_worker_session:
                with requests.Session() as worker:
                    result, _error = _get_json_with_retry(
                        worker, f"https://api.openalex.org/sources/issn:{issn}"
                    )
            else:
                result, _error = _get_json_with_retry(
                    client, f"https://api.openalex.org/sources/issn:{issn}"
                )
            returned_issns = [str(item).upper() for item in (result or {}).get("issn") or []]
            matches = (
                issn == str((result or {}).get("issn_l") or "").upper()
                or issn in returned_issns
            )
            resolved_id = (
                str(result.get("id"))
                if result and matches and SOURCE_ID.fullmatch(str(result.get("id") or ""))
                else None
            )
            return issn, resolved_id

        with ThreadPoolExecutor(
            max_workers=min(VENUE_ISSN_WORKERS, len(missing_issns))
        ) as issn_pool:
            for issn, resolved_id in issn_pool.map(_lookup_issn, missing_issns):
                with _ISSN_CACHE_LOCK:
                    _ISSN_SOURCE_CACHE[issn] = resolved_id

    for paper, metadata, valid_issns in paper_candidates:
        for issn in valid_issns:
            with _ISSN_CACHE_LOCK:
                resolved = _ISSN_SOURCE_CACHE.get(issn)
            if resolved:
                metadata["venue_id"] = resolved
                metadata["venue_resolution_status"] = "verified_issn"
                paper["source_metadata"] = metadata
                break
    for paper in papers:
        vid = (paper.get("source_metadata") or {}).get("venue_id")
        match = SOURCE_ID.fullmatch(vid) if isinstance(vid, str) else None
        if not match:
            continue
        sid = match.group(1)
        with _CACHE_LOCK:
            cached_venue = _VENUE_CACHE.get(sid)
        if cached_venue is not None:
            by_id[sid] = cached_venue
        elif sid not in to_fetch:
            to_fetch.append(sid)

    for start in range(0, len(to_fetch), BATCH_SIZE):
        chunk = to_fetch[start : start + BATCH_SIZE]
        observed_at = datetime.now(UTC).isoformat()
        data, _err = _get_json_with_retry(
            client,
            "https://api.openalex.org/sources",
            params={"filter": f"openalex_id:{'|'.join(chunk)}", "per-page": len(chunk)},
        )
        if not data or not isinstance(data.get("results"), list):
            continue
        for item in data["results"]:
            sid = str(item.get("id") or "").rsplit("/", 1)[-1]
            if not sid:
                continue
            stats = item.get("summary_stats") or {}
            record = {
                "id": f"https://openalex.org/{sid}",
                "short_id": sid,
                "name": item.get("display_name"),
                "alternate_titles": item.get("alternate_titles") or [],
                "type": item.get("type"),
                "venue_category": classify_venue_category(
                    item.get("display_name"), item.get("type")
                ),
                "publisher": item.get("host_organization_name"),
                "issn": item.get("issn") or [],
                "issn_l": item.get("issn_l"),
                "url": item.get("homepage_url"),
                "source_metadata_url": f"https://openalex.org/{sid}",
                "open_access": item.get("is_oa"),
                "is_in_doaj": item.get("is_in_doaj"),
                "works_count": item.get("works_count"),
                "cited_by_count": item.get("cited_by_count"),
                "h_index": stats.get("h_index"),
                "i10_index": stats.get("i10_index"),
                "openalex_2yr_mean_citedness": stats.get("2yr_mean_citedness"),
                "counts_by_year": (item.get("counts_by_year") or [])[:10],
                "topics": [
                    t.get("display_name") for t in item.get("topics") or [] if t.get("display_name")
                ][:8],
                "provider": "openalex",
                "retrieved_at": observed_at,
                "impact_factor": None,
                "citescore": None,
                "sjr": None,
                "core_rank": None,
                "licensed_metrics_status": "LICENSE_RESTRICTED",
            }
            with _CACHE_LOCK:
                _VENUE_CACHE[sid] = record
            by_id[sid] = record
    return by_id


def classify_venue_category(name: str | None, venue_type: str | None = None) -> str:
    """Strictly distinguish peer-reviewed venues, workshops, preprint repositories, and institutional listings."""
    low_name = (name or "").casefold()
    low_type = (venue_type or "").casefold()
    if low_type == "repository" or any(
        repo in low_name
        for repo in ("arxiv", "biorxiv", "medrxiv", "ssrn", "preprint", "zenodo", "osf")
    ):
        return "preprint_repository"
    if "workshop" in low_name or low_type == "workshop":
        return "workshop"
    if "google research" in low_name or low_type == "institution":
        return "institutional_listing"
    if low_type == "journal":
        return "peer_reviewed_journal"
    if low_type == "conference" or any(
        tok in low_name for tok in ("conference", "proceedings", "symposium")
    ):
        return "peer_reviewed_conference"
    return "unknown"


def enrich_s2_authors(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_authors: int = 20,
) -> list[dict[str, Any]]:
    """Fetch Semantic Scholar author metrics for authors with S2 author IDs, bounded and cached."""
    client = session or requests.Session()
    targets: dict[str, str] = {}
    for paper in papers:
        s2_ids = (paper.get("source_metadata") or {}).get("author_s2_ids") or []
        for idx, author in enumerate(paper.get("authors") or []):
            s2_id = s2_ids[idx] if idx < len(s2_ids) else None
            if isinstance(s2_id, str) and s2_id.isdigit() and s2_id not in targets:
                targets[s2_id] = author.get("name") or "Unknown"
                if len(targets) >= max_authors:
                    break
        if len(targets) >= max_authors:
            break
    if not targets:
        return []

    observations: list[dict[str, Any]] = []
    pending: list[str] = []
    for sid in targets:
        if sid in _S2_AUTHOR_CACHE:
            observations.append(_S2_AUTHOR_CACHE[sid])
        else:
            pending.append(sid)

    if pending:
        headers = {"User-Agent": "Archipelago-Research/2.0"}
        if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
            headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
        observed_at = datetime.now(UTC).isoformat()
        ttl = 3600.0 if isinstance(client, requests.Session) else 0.0
        for sid in pending:
            resp, err = reliability_client().get(
                client,
                "semantic_scholar",
                f"https://api.semanticscholar.org/graph/v1/author/{sid}",
                params={
                    "fields": "name,aliases,affiliations,homepage,paperCount,citationCount,hIndex,url"
                },
                headers=headers,
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=1,
            )
            if resp is None or not resp.ok:
                status = (
                    "RATE_LIMITED"
                    if (resp is not None and resp.status_code == 429) or (err and "429" in err)
                    else "PROVIDER_UNAVAILABLE"
                )
                observations.append(
                    {
                        "id": f"s2:{sid}",
                        "s2_author_id": sid,
                        "name": targets[sid],
                        "identity_status": "provider_linked",
                        "enrichment_status": status,
                        "provider": "semantic_scholar",
                        "retrieved_at": observed_at,
                        "metrics": None,
                        "error": err
                        or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                    }
                )
                if status == "RATE_LIMITED":
                    break
                continue
            item = resp.json()
            name = item.get("name") or targets[sid]
            obs = {
                "id": f"s2:{sid}",
                "s2_author_id": sid,
                "name": name,
                "aliases": item.get("aliases") or [],
                "identity_status": "provider_linked",
                "identity_confidence": "high_provider_id",
                "enrichment_status": "AVAILABLE",
                "provider": "semantic_scholar",
                "source_url": item.get("url") or f"https://www.semanticscholar.org/author/{sid}",
                "google_scholar_search_url": generate_scholar_author_url(name),
                "google_scholar_profile_url": None,
                "google_scholar_status": "NOT_AVAILABLE",
                "retrieved_at": observed_at,
                "metrics": {
                    "publication_count": item.get("paperCount"),
                    "citation_count": item.get("citationCount"),
                    "h_index": item.get("hIndex"),
                    "i10_index": None,
                    "definition": "Semantic Scholar indexed papers, citations, and h-index",
                    "coverage": "Semantic Scholar corpus; may differ from OpenAlex",
                    "author_id": sid,
                },
                "affiliations": [
                    {"institution": aff, "years": []}
                    for aff in (item.get("affiliations") or [])
                    if isinstance(aff, str) and aff
                ],
                "current_affiliations": [
                    {"institution": aff, "years": []}
                    for aff in (item.get("affiliations") or [])
                    if isinstance(aff, str) and aff
                ],
                "topics": [],
            }
            _S2_AUTHOR_CACHE[sid] = obs
            observations.append(obs)
    return observations


def enrich_orcid_authors(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_authors: int = 15,
) -> dict[str, dict[str, Any]]:
    """Fetch public ORCID person, works count, and affiliation records for verified ORCID IDs."""
    client = session or requests.Session()
    orcids: list[str] = []
    for paper in papers:
        for author in paper.get("authors") or []:
            raw = str(author.get("orcid") or "")
            m = ORCID_RE.search(raw)
            if m and m.group(1) not in orcids:
                orcids.append(m.group(1))
                if len(orcids) >= max_authors:
                    break
        if len(orcids) >= max_authors:
            break
    out: dict[str, dict[str, Any]] = {}
    ttl = 3600.0 if isinstance(client, requests.Session) else 0.0
    for orcid_id in orcids:
        if orcid_id in _ORCID_CACHE:
            out[orcid_id] = _ORCID_CACHE[orcid_id]
            continue
        resp, _err = reliability_client().get(
            client,
            "orcid",
            f"https://pub.orcid.org/v3.0/{orcid_id}/record",
            headers={"Accept": "application/json", "User-Agent": "Archipelago-Research/2.0"},
            timeout=DEFAULT_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=1,
        )
        if resp is not None and resp.ok:
            data = resp.json()
            person = data.get("person") or data
            name_obj = person.get("name") or {}
            given = ((name_obj.get("given-names") or {}).get("value") or "").strip()
            family = ((name_obj.get("family-name") or {}).get("value") or "").strip()
            credit = ((name_obj.get("credit-name") or {}).get("value") or "").strip()
            activities = data.get("activities-summary") or {}
            works_groups = (activities.get("works") or {}).get("group") or []
            works_count = (
                len(works_groups)
                if isinstance(works_groups, list) and "works" in activities
                else None
            )
            affs: list[dict[str, Any]] = []
            emp_groups = ((activities.get("employments") or {}).get("affiliation-group")) or []
            for grp in emp_groups[:5]:
                for sum_item in grp.get("summaries") or []:
                    emp = sum_item.get("employment-summary") or {}
                    org = (emp.get("organization") or {}).get("name")
                    if org:
                        affs.append({"institution": org, "years": []})
            rec = {
                "orcid": orcid_id,
                "orcid_url": f"https://orcid.org/{orcid_id}",
                "verified": True,
                "display_name": credit or f"{given} {family}".strip() or None,
                "works_count": works_count,
                "affiliations": affs,
                "retrieved_at": datetime.now(UTC).isoformat(),
            }
            _ORCID_CACHE[orcid_id] = rec
            out[orcid_id] = rec
    return out


def orcid_author_observations(orcid_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Build separate provider='orcid' author observations from verified ORCID records."""
    obs_list: list[dict[str, Any]] = []
    for orcid_id, rec in orcid_map.items():
        name = rec.get("display_name") or orcid_id
        obs_list.append(
            {
                "id": f"orcid:{orcid_id}",
                "orcid": f"https://orcid.org/{orcid_id}",
                "name": name,
                "aliases": [],
                "identity_status": "orcid_verified",
                "identity_confidence": "high_orcid_verified",
                "enrichment_status": "AVAILABLE",
                "provider": "orcid",
                "source_url": rec.get("orcid_url") or f"https://orcid.org/{orcid_id}",
                "google_scholar_search_url": generate_scholar_author_url(name),
                "google_scholar_profile_url": None,
                "google_scholar_status": "NOT_AVAILABLE",
                "retrieved_at": rec.get("retrieved_at"),
                "orcid_verified": True,
                "orcid_url": rec.get("orcid_url"),
                "metrics": {
                    "publication_count": rec.get("works_count"),
                    "citation_count": None,
                    "h_index": None,
                    "i10_index": None,
                    "definition": "ORCID public record works groups (ORCID does not index citations or h-index)",
                    "coverage": "ORCID public profile; self-asserted or member-pushed works",
                    "author_id": orcid_id,
                },
                "affiliations": rec.get("affiliations") or [],
                "current_affiliations": (rec.get("affiliations") or [])[:1],
                "topics": [],
            }
        )
    return obs_list


def detect_author_collisions(papers: list[dict[str, Any]]) -> list[str]:
    """Flag normalized author names that appear with distinct or missing provider IDs."""
    seen: dict[str, set[str]] = {}
    for paper in papers:
        oa_ids = (paper.get("source_metadata") or {}).get("author_openalex_ids") or []
        s2_ids = (paper.get("source_metadata") or {}).get("author_s2_ids") or []
        for idx, author in enumerate(paper.get("authors") or []):
            name = " ".join(str(author.get("name") or "").casefold().split())
            if not name:
                continue
            oa_id = oa_ids[idx] if idx < len(oa_ids) else None
            s2_id = s2_ids[idx] if idx < len(s2_ids) else None
            ident = str(
                oa_id or author.get("orcid") or s2_id or f"unverified:{paper['paper_id']}:{idx}"
            )
            seen.setdefault(name, set()).add(ident)
    return sorted(name for name, idents in seen.items() if len(idents) > 1)


def venue_observation(
    paper: dict[str, Any],
    retrieved_at: str,
    enriched_venues: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Retain provider-supplied venue facts and mark licensed metrics explicitly restricted."""
    metadata = paper.get("source_metadata") or {}
    name = paper.get("venue")
    if not name:
        return None
    venue_id = metadata.get("venue_id")
    short = venue_id.rsplit("/", 1)[-1] if isinstance(venue_id, str) else None
    if short and enriched_venues and short in enriched_venues:
        rec = dict(enriched_venues[short])
        if not rec.get("publisher") and metadata.get("publisher"):
            rec["publisher"] = metadata["publisher"]
        if not rec.get("issn") and metadata.get("venue_issn"):
            rec["issn"] = metadata["venue_issn"]
        if metadata.get("venue_provider") and metadata["venue_provider"] != rec.get("provider"):
            rec["contributing_venue_providers"] = sorted(
                {p for p in (rec.get("provider"), metadata.get("venue_provider")) if p}
            )
        return rec
    provider = (
        "openalex"
        if venue_id
        else (
            metadata.get("venue_provider") or paper.get("source") or paper.get("citation_provider")
        )
    )
    vtype = metadata.get("venue_type")
    return {
        "id": venue_id,
        "name": name,
        "type": vtype,
        "venue_category": classify_venue_category(name, vtype),
        "publisher": metadata.get("publisher"),
        "issn": metadata.get("venue_issn"),
        "issn_l": metadata.get("venue_issn_l"),
        "url": metadata.get("venue_url"),
        "source_metadata_url": venue_id
        if isinstance(venue_id, str) and venue_id.startswith("http")
        else None,
        "open_access": metadata.get("venue_is_oa"),
        "provider": provider,
        "retrieved_at": retrieved_at,
        "impact_factor": None,
        "citescore": None,
        "sjr": None,
        "core_rank": None,
        "licensed_metrics_status": "LICENSE_RESTRICTED",
    }


def _attach_provenance(
    paper: dict[str, Any],
    provider: str,
    record_id: str | None,
    source_url: str | None,
    fetched_at: str,
    contribution_type: str = "stage2_enrichment",
) -> None:
    """Attach a verified Stage-2 provider provenance entry without duplicating."""
    prov_list = list(paper.get("provenance") or [])
    if not any(p.get("source_type") == provider for p in prov_list):
        prov_list.append(
            {
                "source_type": provider,
                "source_record_id": record_id,
                "source_url": source_url,
                "fetched_at": fetched_at,
                "contribution_type": contribution_type,
            }
        )
    paper["provenance"] = prov_list
    contribs = list(paper.get("contributing_providers") or [])
    if provider not in contribs:
        contribs.append(provider)
    paper["contributing_providers"] = contribs
    prec = dict(paper.get("provider_records") or {})
    prec.setdefault(
        provider,
        {
            "source": provider,
            "source_record_id": record_id,
            "source_url": source_url,
            "fetched_at": fetched_at,
            "contribution_type": contribution_type,
        },
    )
    paper["provider_records"] = prec


def _record_citation_obs(paper: dict[str, Any], provider: str, count: int | None) -> None:
    """Append a provider-specific citation observation and update primary if higher."""
    if not isinstance(count, int):
        return
    obs = list(paper.get("citation_observations") or [])
    if not any(o.get("provider") == provider for o in obs):
        obs.append({"provider": provider, "count": count})
    paper["citation_observations"] = obs
    best = max(obs, key=lambda o: o["count"])
    paper["citation_count"] = best["count"]
    paper["citation_provider"] = best["provider"]
    year = paper.get("year")
    if isinstance(year, int):
        current_yr = datetime.now(UTC).year
        paper["citations_per_year"] = round(best["count"] / max(1, current_yr - year + 1), 2)


def _safe_json(resp: Any) -> dict[str, Any]:
    """Parse JSON safely, returning an empty dict on truncated or non-JSON responses."""
    try:
        data = resp.json()
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def enrich_icite_papers(
    papers: list[dict[str, Any]], session: requests.Session | None = None
) -> dict[str, Any]:
    """Batch DOI-checked NIH iCite RCR and field citation rates for PMIDs.

    NIH's field citation rate is retained as provider metadata. It is not the
    Dimensions Field Citation Ratio (FCR) requested by the export schema.
    """
    by_pmid: dict[str, dict[str, Any]] = {}
    for paper in papers:
        raw = str((paper.get("identifiers") or {}).get("pubmed_id") or (paper.get("identifiers") or {}).get("pmid") or "").rsplit("/", 1)[-1]
        if raw.isdigit():
            by_pmid[raw] = paper
    if not by_pmid:
        return {"status": "no_pmid", "requested": 0, "matched": 0}
    data, error = _get_json_with_retry(
        session or requests.Session(),
        "https://icite.od.nih.gov/api/pubs",
        params={
            "pmids": ",".join(by_pmid),
            "fl": "pmid,doi,relative_citation_ratio,field_citation_rate",
        },
        timeout=12,
    )
    if not data or not isinstance(data.get("data"), list):
        return {"status": error or "provider_unavailable", "requested": len(by_pmid), "matched": 0}
    matched = 0
    observed_at = datetime.now(UTC).isoformat()
    for record in data["data"]:
        if not isinstance(record, dict):
            continue
        pmid = str(record.get("pmid") or "")
        paper = by_pmid.get(pmid)
        if not paper:
            continue
        doi = str(paper.get("doi") or "").casefold().removeprefix("https://doi.org/")
        returned_doi = str(record.get("doi") or "").casefold().removeprefix("https://doi.org/")
        if doi and returned_doi and doi != returned_doi:
            continue
        paper["icite_metrics"] = {
            "rcr": record.get("relative_citation_ratio"),
            "icite_field_citation_rate": record.get("field_citation_rate"),
            "provider": "nih_icite",
            "retrieved_at": observed_at,
            "pmid": pmid,
        }
        matched += 1
    return {"status": "available", "requested": len(by_pmid), "matched": matched}


def _merge_openalex_work_item(p: dict[str, Any], item: dict[str, Any], now: str) -> None:
    """Merge a matched OpenAlex work object onto a paper record without inventing metrics."""
    oa_id = item.get("id")
    ids = p.setdefault("identifiers", {})
    ids["openalex_id"] = ids.get("openalex_id") or oa_id
    pmid_raw = str((item.get("ids") or {}).get("pmid") or "").rsplit("/", 1)[-1]
    if pmid_raw.isdigit() and not ids.get("pubmed_id"):
        ids["pubmed_id"] = pmid_raw
    meta = p.setdefault("source_metadata", {})
    if item.get("fwci") is not None and p.get("fwci") is None:
        p["fwci"] = item.get("fwci")
    if (
        item.get("citation_normalized_percentile") is not None
        and p.get("citation_normalized_percentile") is None
    ):
        p["citation_normalized_percentile"] = item["citation_normalized_percentile"]
    if item.get("counts_by_year") is not None and not meta.get("counts_by_year"):
        meta["counts_by_year"] = item["counts_by_year"]
    if item.get("cited_by_percentile_year") is not None:
        meta["cited_by_percentile_year"] = item["cited_by_percentile_year"]
        p["cited_by_percentile_year"] = item["cited_by_percentile_year"]
    if isinstance(item.get("institutions_distinct_count"), int) and p.get("institutions_distinct_count") is None:
        p["institutions_distinct_count"] = item["institutions_distinct_count"]
    if isinstance(item.get("countries_distinct_count"), int) and p.get("countries_distinct_count") is None:
        p["countries_distinct_count"] = item["countries_distinct_count"]
    authorships = item.get("authorships") or []
    if authorships and not meta.get("corresponding_author_indices"):
        meta["corresponding_author_indices"] = [
            idx for idx, a in enumerate(authorships) if isinstance(a, dict) and a.get("is_corresponding")
        ]
    if p.get("institutions_distinct_count") is None and authorships:
        inst_ids = {
            str(inst.get("id"))
            for a in authorships
            if isinstance(a, dict)
            for inst in (a.get("institutions") or [])
            if isinstance(inst, dict) and inst.get("id")
        }
        if inst_ids:
            p["institutions_distinct_count"] = len(inst_ids)
    if p.get("countries_distinct_count") is None and authorships:
        c_codes = {
            str(code).upper()
            for a in authorships
            if isinstance(a, dict)
            for code in (a.get("countries") or [])
            if code
        }
        if c_codes:
            p["countries_distinct_count"] = len(c_codes)
    if isinstance(item.get("referenced_works"), list):
        p["reference_count"] = len(item["referenced_works"])
        if not p.get("references"):
            p["references"] = item["referenced_works"]
    prim_loc = item.get("primary_location") or {}
    src_obj = prim_loc.get("source") or {}
    if not meta.get("venue_id") and src_obj.get("id"):
        meta["venue_id"] = src_obj.get("id")
    if not meta.get("author_openalex_ids"):
        meta["author_openalex_ids"] = [(a.get("author") or {}).get("id") for a in authorships]
    if not p.get("topics"):
        p["topics"] = [
            t.get("display_name") for t in (item.get("topics") or [])[:5] if t.get("display_name")
        ]
    oa_info = item.get("open_access") or {}
    if not p.get("oa_url") and oa_info.get("oa_url"):
        p["oa_url"] = oa_info["oa_url"]
    _record_citation_obs(p, "openalex", item.get("cited_by_count"))
    _attach_provenance(p, "openalex", oa_id, oa_id, now)


def _merge_s2_work_item(
    p: dict[str, Any],
    item: Any,
    now: str,
    failures: list[dict[str, Any]],
) -> bool:
    """Verify DOI/arXiv identity and merge a Semantic Scholar batch item onto a paper."""
    if not isinstance(item, dict) or not item.get("paperId"):
        return False
    external = item.get("externalIds") or {}
    expected_doi = str(p.get("doi") or "").lower().removeprefix("https://doi.org/")
    returned_doi = str(external.get("DOI") or "").lower().removeprefix("https://doi.org/")
    expected_arxiv = str((p.get("identifiers") or {}).get("arxiv_id") or "").lower()
    returned_arxiv = str(external.get("ArXiv") or "").lower()
    if not (
        (expected_doi and expected_doi == returned_doi)
        or (not expected_doi and expected_arxiv and expected_arxiv == returned_arxiv)
    ):
        failures.append({"entity_id": p.get("paper_id"), "error": "identifier_mismatch"})
        return False
    ids = p.setdefault("identifiers", {})
    s2_pid = item["paperId"]
    ids["semantic_scholar_id"] = ids.get("semantic_scholar_id") or s2_pid
    meta = p.setdefault("source_metadata", {})
    if not meta.get("author_s2_ids"):
        meta["author_s2_ids"] = [a.get("authorId") for a in (item.get("authors") or [])]
    if item.get("influentialCitationCount") is not None:
        p["influential_citations"] = item["influentialCitationCount"]
    if p.get("reference_count") is None and isinstance(item.get("referenceCount"), int):
        p["reference_count"] = item["referenceCount"]
    pdf = item.get("openAccessPdf") or {}
    if not p.get("oa_url") and pdf.get("url"):
        p["oa_url"] = pdf["url"]
    _record_citation_obs(p, "semantic_scholar", item.get("citationCount"))
    _attach_provenance(p, "semantic_scholar", s2_pid, item.get("url"), now)
    return True


def _index_oa_by_doi(results: Any) -> dict[str, dict[str, Any]]:
    """Index OpenAlex work objects by primary DOI, location DOIs, and canonical arXiv DOI."""
    by_doi: dict[str, dict[str, Any]] = {}
    for item in results or []:
        if not isinstance(item, dict):
            continue
        top_doi = str(item.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
        if top_doi:
            by_doi[top_doi] = item
        arxiv_url = str((item.get("ids") or {}).get("arxiv") or "").strip().lower()
        if "arxiv.org/abs/" in arxiv_url:
            base_arxiv = re.sub(r"v\d+$", "", arxiv_url.split("arxiv.org/abs/", 1)[1].strip("/"))
            if base_arxiv:
                by_doi.setdefault(f"10.48550/arxiv.{base_arxiv}", item)
        for loc in item.get("locations") or []:
            if not isinstance(loc, dict):
                continue
            loc_doi = str(loc.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
            if loc_doi:
                by_doi.setdefault(loc_doi, item)
            lp = str(loc.get("landing_page_url") or "").strip().lower()
            if "arxiv.org/abs/" in lp:
                base_arxiv = re.sub(r"v\d+$", "", lp.split("arxiv.org/abs/", 1)[1].strip("/"))
                if base_arxiv:
                    by_doi.setdefault(f"10.48550/arxiv.{base_arxiv}", item)
    return by_doi


def _oa_lookup_doi(paper: dict[str, Any]) -> str | None:
    """Return normalized DOI or canonical arXiv DataCite DOI for OpenAlex batch lookups."""
    raw_doi = str(paper.get("doi") or "").strip().lower().removeprefix("https://doi.org/")
    if raw_doi:
        return raw_doi
    arxiv_raw = str((paper.get("identifiers") or {}).get("arxiv_id") or "").strip().lower()
    if arxiv_raw:
        base_arxiv = re.sub(r"v\d+$", "", arxiv_raw)
        if base_arxiv:
            return f"10.48550/arxiv.{base_arxiv}"
    return None


def enrich_papers_multi_provider(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_per_provider: int = 12,
    fast_mode: bool = False,
) -> dict[str, Any]:
    """Perform bounded Stage-2 cross-provider enrichment for selected papers.

    Enriches DOIs / arXiv IDs across Crossref, OpenAlex (for non-OpenAlex papers),
    Semantic Scholar, OpenAIRE, arXiv, and DataCite without fabricating metrics.
    When fast_mode is True, runs only batched OpenAlex and Semantic Scholar calls
    and marks slower per-paper providers as deferred_background.
    """
    client = session or requests.Session()
    ttl = 900.0 if isinstance(client, requests.Session) else 0.0
    email = os.getenv("ARCHIPELAGO_CONTACT_EMAIL", "researcher@archipelago.local")
    headers = {"User-Agent": f"Archipelago-Research/2.0 (mailto:{email})"}

    audit: dict[str, dict[str, Any]] = {
        prov: {"attempts": 0, "successes": 0, "failures": []}
        for prov in ("openalex", "crossref", "semantic_scholar", "openaire", "arxiv", "datacite")
    }
    secondary_matches: dict[str, int] = dict.fromkeys(audit, 0)

    def _has_prov(paper: dict[str, Any], prov: str) -> bool:
        return any(p.get("source_type") == prov for p in (paper.get("provenance") or []))

    # 1. Batched OpenAlex DOI enrichment & 3. Semantic Scholar batch run concurrently
    # when fast_mode=True with a real requests.Session (sequential for mocked sessions).
    if fast_mode:
        oa_targets = [p for p in papers if _oa_lookup_doi(p) and not _has_prov(p, "openalex")][
            : max(max_per_provider, BATCH_SIZE)
        ]
        s2_targets = [
            p
            for p in papers
            if not _has_prov(p, "semantic_scholar")
            and (p.get("doi") or (p.get("identifiers") or {}).get("arxiv_id"))
        ][:max_per_provider]
        s2_headers = {"User-Agent": "Archipelago-Research/2.0"}
        if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
            s2_headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
        oa_params_fast: dict[str, Any] = {}
        if oa_targets:
            dois_filter = "|".join(
                f"https://doi.org/{lookup_doi}"
                for p in oa_targets
                if (lookup_doi := _oa_lookup_doi(p))
            )
            oa_params_fast = {"filter": f"doi:{dois_filter}", "per-page": len(oa_targets)}
            if oa_key := os.getenv("OPENALEX_API_KEY", "").strip():
                oa_params_fast["api_key"] = oa_key
            if oa_mailto := (os.getenv("OPENALEX_MAILTO", "").strip() or email):
                oa_params_fast["mailto"] = oa_mailto
        lookup_ids_fast = [
            f"DOI:{p['doi']}" if p.get("doi")
            else f"ARXIV:{(p.get('identifiers') or {})['arxiv_id']}"
            for p in s2_targets
        ]
        use_parallel_fast = (
            bool(oa_targets)
            and bool(s2_targets)
            and type(client) is requests.Session
            and "get" not in getattr(client, "__dict__", {})
            and "post" not in getattr(client, "__dict__", {})
        )

        def _fetch_oa_fast() -> tuple[Any, str | None]:
            if use_parallel_fast:
                with requests.Session() as worker:
                    return reliability_client().get(
                        worker,
                        "openalex",
                        "https://api.openalex.org/works",
                        params=oa_params_fast,
                        headers=headers,
                        timeout=DEFAULT_TIMEOUT_SECONDS,
                        ttl_seconds=ttl,
                        max_retries=1,
                        max_retry_after=1.5,
                    )
            return reliability_client().get(
                client,
                "openalex",
                "https://api.openalex.org/works",
                params=oa_params_fast,
                headers=headers,
                timeout=DEFAULT_TIMEOUT_SECONDS,
                ttl_seconds=ttl,
                max_retries=1,
                max_retry_after=1.5,
            )

        def _fetch_s2_fast() -> tuple[Any, str | None]:
            try:
                s2_sess = requests.Session() if use_parallel_fast else client
                try:
                    r = s2_sess.post(
                        "https://api.semanticscholar.org/graph/v1/paper/batch",
                        params={
                            "fields": "paperId,externalIds,citationCount,influentialCitationCount,referenceCount,fieldsOfStudy,isOpenAccess,openAccessPdf,authors.authorId,authors.name,url,year"
                        },
                        headers=s2_headers,
                        json={"ids": lookup_ids_fast},
                        timeout=12,
                    )
                    return r, None
                finally:
                    if use_parallel_fast:
                        s2_sess.close()
            except (requests.RequestException, ValueError) as exc:
                return None, type(exc).__name__

        oa_res: tuple[Any, str | None] = (None, None)
        s2_res: tuple[Any, str | None] = (None, None)
        if use_parallel_fast:
            from concurrent.futures import wait as futures_wait

            fast_pool = ThreadPoolExecutor(max_workers=2)
            f_oa = fast_pool.submit(_fetch_oa_fast)
            f_s2 = fast_pool.submit(_fetch_s2_fast)
            done_fast, _not_done_fast = futures_wait((f_oa, f_s2), timeout=FAST_ENRICH_WAIT_SECONDS)
            oa_res = f_oa.result() if f_oa in done_fast else (None, "timeout_partial")
            s2_res = f_s2.result() if f_s2 in done_fast else (None, "timeout_partial")
            fast_pool.shutdown(wait=False, cancel_futures=True)
        else:
            if oa_targets:
                oa_res = _fetch_oa_fast()
            if s2_targets:
                s2_res = _fetch_s2_fast()

        if oa_targets:
            resp, err = oa_res
            audit["openalex"]["attempts"] += len(oa_targets)
            now = datetime.now(UTC).isoformat()
            if resp is not None and resp.ok:
                by_doi = _index_oa_by_doi(_safe_json(resp).get("results"))
                for p in oa_targets:
                    lookup_doi = _oa_lookup_doi(p)
                    item = by_doi.get(lookup_doi) if lookup_doi else None
                    if item:
                        _merge_openalex_work_item(p, item, now)
                        audit["openalex"]["successes"] += 1
                        secondary_matches["openalex"] += 1
            else:
                audit["openalex"]["failures"].append(
                    {
                        "entity_id": "batch_doi",
                        "error": err or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                    }
                )

        if s2_targets:
            resp, err = s2_res
            audit["semantic_scholar"]["attempts"] = len(s2_targets)
            batch: Any = None
            if resp is not None and resp.status_code == 200:
                try:
                    batch = resp.json()
                except (requests.RequestException, ValueError) as exc:
                    err = type(exc).__name__
            if isinstance(batch, list):
                if len(batch) == len(s2_targets):
                    now = datetime.now(UTC).isoformat()
                    for p, item in zip(s2_targets, batch, strict=True):
                        if _merge_s2_work_item(p, item, now, audit["semantic_scholar"]["failures"]):
                            audit["semantic_scholar"]["successes"] += 1
                            secondary_matches["semantic_scholar"] += 1
                else:
                    audit["semantic_scholar"]["failures"].append(
                        {"entity_id": "batch", "error": "semantic_scholar_batch_length_mismatch"}
                    )
            else:
                audit["semantic_scholar"]["failures"].append(
                    {
                        "entity_id": "batch",
                        "error": err or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                    }
                )
        audit["crossref"]["status"] = DEFERRED_BACKGROUND_STATUS
        audit["openaire"]["status"] = "detail_endpoint_unsupported_http_405"
        audit["arxiv"]["status"] = DEFERRED_BACKGROUND_STATUS
        audit["datacite"]["status"] = DEFERRED_BACKGROUND_STATUS
        return {"providers": audit, "secondary_matches": secondary_matches}

    # 1. Batched OpenAlex DOI enrichment for papers NOT already from OpenAlex
    oa_targets = [p for p in papers if _oa_lookup_doi(p) and not _has_prov(p, "openalex")][
        : max(max_per_provider, BATCH_SIZE)
    ]
    if oa_targets:
        dois_filter = "|".join(
            f"https://doi.org/{lookup_doi}"
            for p in oa_targets
            if (lookup_doi := _oa_lookup_doi(p))
        )
        audit["openalex"]["attempts"] += len(oa_targets)
        oa_params: dict[str, Any] = {"filter": f"doi:{dois_filter}", "per-page": len(oa_targets)}
        if oa_key := os.getenv("OPENALEX_API_KEY", "").strip():
            oa_params["api_key"] = oa_key
        if oa_mailto := (os.getenv("OPENALEX_MAILTO", "").strip() or email):
            oa_params["mailto"] = oa_mailto
        resp, err = reliability_client().get(
            client,
            "openalex",
            "https://api.openalex.org/works",
            params=oa_params,
            headers=headers,
            timeout=DEFAULT_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=1,
        )
        now = datetime.now(UTC).isoformat()
        if resp is not None and resp.ok:
            by_doi = _index_oa_by_doi(_safe_json(resp).get("results"))
            for p in oa_targets:
                d = _oa_lookup_doi(p) or ""
                item = by_doi.get(d)
                if item:
                    oa_id = item.get("id")
                    ids = p.setdefault("identifiers", {})
                    ids["openalex_id"] = ids.get("openalex_id") or oa_id
                    pmid_raw = str((item.get("ids") or {}).get("pmid") or "").rsplit("/", 1)[-1]
                    if pmid_raw.isdigit() and not ids.get("pubmed_id"):
                        ids["pubmed_id"] = pmid_raw
                    meta = p.setdefault("source_metadata", {})
                    if item.get("fwci") is not None and p.get("fwci") is None:
                        p["fwci"] = item.get("fwci")
                    if (
                        item.get("citation_normalized_percentile") is not None
                        and p.get("citation_normalized_percentile") is None
                    ):
                        p["citation_normalized_percentile"] = item["citation_normalized_percentile"]
                    if item.get("counts_by_year") is not None and not meta.get("counts_by_year"):
                        meta["counts_by_year"] = item["counts_by_year"]
                    if item.get("cited_by_percentile_year") is not None:
                        meta["cited_by_percentile_year"] = item["cited_by_percentile_year"]
                        p["cited_by_percentile_year"] = item["cited_by_percentile_year"]
                    if isinstance(item.get("institutions_distinct_count"), int) and p.get("institutions_distinct_count") is None:
                        p["institutions_distinct_count"] = item["institutions_distinct_count"]
                    if isinstance(item.get("countries_distinct_count"), int) and p.get("countries_distinct_count") is None:
                        p["countries_distinct_count"] = item["countries_distinct_count"]
                    authorships = item.get("authorships") or []
                    if p.get("institutions_distinct_count") is None and authorships:
                        inst_ids = {
                            str(inst.get("id"))
                            for a in authorships
                            if isinstance(a, dict)
                            for inst in (a.get("institutions") or [])
                            if isinstance(inst, dict) and inst.get("id")
                        }
                        if inst_ids:
                            p["institutions_distinct_count"] = len(inst_ids)
                    if p.get("countries_distinct_count") is None and authorships:
                        c_codes = {
                            str(code).upper()
                            for a in authorships
                            if isinstance(a, dict)
                            for code in (a.get("countries") or [])
                            if code
                        }
                        if c_codes:
                            p["countries_distinct_count"] = len(c_codes)
                    if isinstance(item.get("referenced_works"), list):
                        p["reference_count"] = len(item["referenced_works"])
                        if not p.get("references"):
                            p["references"] = item["referenced_works"]
                    prim_loc = item.get("primary_location") or {}
                    src_obj = prim_loc.get("source") or {}
                    if not meta.get("venue_id") and src_obj.get("id"):
                        meta["venue_id"] = src_obj.get("id")
                    if not meta.get("author_openalex_ids"):
                        meta["author_openalex_ids"] = [
                            (a.get("author") or {}).get("id")
                            for a in authorships
                        ]
                    if not p.get("topics"):
                        p["topics"] = [
                            t.get("display_name")
                            for t in (item.get("topics") or [])[:5]
                            if t.get("display_name")
                        ]
                    _record_citation_obs(p, "openalex", item.get("cited_by_count"))
                    _attach_provenance(p, "openalex", oa_id, oa_id, now)
                    audit["openalex"]["successes"] += 1
                    secondary_matches["openalex"] += 1
        else:
            audit["openalex"]["failures"].append(
                {
                    "entity_id": "batch_doi",
                    "error": err
                    or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                }
            )

    # 2. Crossref DOI enrichment for papers not yet from Crossref
    if fast_mode:
        audit["crossref"]["status"] = DEFERRED_BACKGROUND_STATUS
    else:
        cr_targets = [p for p in papers if p.get("doi") and not _has_prov(p, "crossref")][
            :max_per_provider
        ]

        def _crossref_response(paper: dict[str, Any]) -> tuple[Any, str | None]:
            # A Session must not be shared across worker threads. The reliability
            # limiter is process-safe and still enforces the Crossref budget.
            with requests.Session() as worker:
                return reliability_client().get(
                    worker,
                    "crossref",
                    f"https://api.crossref.org/works/{paper['doi'].strip()}",
                    headers=headers,
                    timeout=DEFAULT_TIMEOUT_SECONDS,
                    ttl_seconds=ttl,
                    max_retries=1,
                )

        with ThreadPoolExecutor(max_workers=min(4, max(1, len(cr_targets)))) as pool:
            cr_responses = list(pool.map(_crossref_response, cr_targets))
        for p, (resp, err) in zip(cr_targets, cr_responses, strict=True):
            doi = p["doi"].strip()
            audit["crossref"]["attempts"] += 1
            now = datetime.now(UTC).isoformat()
            if resp is not None and resp.ok:
                msg = _safe_json(resp).get("message") or {}
                meta = p.setdefault("source_metadata", {})
                if not meta.get("publisher") and msg.get("publisher"):
                    meta["publisher"] = msg.get("publisher")
                    p["publisher"] = p.get("publisher") or msg.get("publisher")
                if not meta.get("venue_issn") and msg.get("ISSN"):
                    meta["venue_issn"] = msg.get("ISSN")
                if not meta.get("venue_provider"):
                    meta["venue_provider"] = "crossref"
                if not p.get("venue") and msg.get("container-title"):
                    p["venue"] = msg["container-title"][0]
                if not p.get("license") and msg.get("license"):
                    p["license"] = (msg["license"][0] or {}).get("URL")
                if msg.get("funder"):
                    grants = list(p.get("grants") or [])
                    for f in msg["funder"]:
                        if isinstance(f, dict) and f.get("name"):
                            grants.append(
                                {
                                    "funder_name": f.get("name"),
                                    "funder_id": f.get("DOI"),
                                    "award_id": "; ".join(f.get("award") or []) or None,
                                    "provider": "crossref",
                                }
                            )
                    p["grants"] = grants
                if msg.get("reference") and not p.get("references"):
                    refs = [
                        r.get("DOI") for r in msg["reference"] if isinstance(r, dict) and r.get("DOI")
                    ]
                    if refs:
                        p["references"] = refs[:50]
                if p.get("reference_count") is None and isinstance(msg.get("reference-count"), int):
                    p["reference_count"] = msg["reference-count"]
                # Merge author ORCIDs from Crossref
                cr_authors = msg.get("author") or []
                for idx, ba in enumerate(p.get("authors") or []):
                    if idx < len(cr_authors) and not ba.get("orcid") and cr_authors[idx].get("ORCID"):
                        ba["orcid"] = cr_authors[idx]["ORCID"]
                _record_citation_obs(p, "crossref", msg.get("is-referenced-by-count"))
                _attach_provenance(p, "crossref", doi, f"https://doi.org/{doi}", now)
                audit["crossref"]["successes"] += 1
                secondary_matches["crossref"] += 1
            elif resp is None or resp.status_code != 404:
                audit["crossref"]["failures"].append(
                    {
                        "entity_id": p["paper_id"],
                        "error": err
                        or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                    }
                )

    # 3. Resolve all eligible identifiers in one Semantic Scholar batch.  A
    # response position is never treated as proof of identity: verify its DOI
    # or arXiv identifier before attaching any metric to a paper.
    s2_headers = {"User-Agent": "Archipelago-Research/2.0"}
    if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
        s2_headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
    s2_targets = [
        p
        for p in papers
        if not _has_prov(p, "semantic_scholar")
        and (p.get("doi") or (p.get("identifiers") or {}).get("arxiv_id"))
    ][:max_per_provider]
    if s2_targets:
        lookup_ids = [
            f"DOI:{p['doi']}" if p.get("doi")
            else f"ARXIV:{(p.get('identifiers') or {})['arxiv_id']}"
            for p in s2_targets
        ]
        audit["semantic_scholar"]["attempts"] = len(s2_targets)
        try:
            resp = client.post(
                "https://api.semanticscholar.org/graph/v1/paper/batch",
                params={"fields": "paperId,externalIds,citationCount,influentialCitationCount,referenceCount,fieldsOfStudy,isOpenAccess,openAccessPdf,authors.authorId,authors.name,url,year"},
                headers=s2_headers,
                json={"ids": lookup_ids},
                timeout=15,
            )
            if resp.status_code == 200 and isinstance(resp.json(), list):
                batch = resp.json()
                if len(batch) != len(s2_targets):
                    raise ValueError("semantic_scholar_batch_length_mismatch")
                now = datetime.now(UTC).isoformat()
                for p, item in zip(s2_targets, batch, strict=True):
                    if not isinstance(item, dict) or not item.get("paperId"):
                        continue
                    external = item.get("externalIds") or {}
                    expected_doi = str(p.get("doi") or "").lower().removeprefix("https://doi.org/")
                    returned_doi = str(external.get("DOI") or "").lower().removeprefix("https://doi.org/")
                    expected_arxiv = str((p.get("identifiers") or {}).get("arxiv_id") or "").lower()
                    returned_arxiv = str(external.get("ArXiv") or "").lower()
                    if not ((expected_doi and expected_doi == returned_doi)
                            or (not expected_doi and expected_arxiv and expected_arxiv == returned_arxiv)):
                        audit["semantic_scholar"]["failures"].append(
                            {"entity_id": p.get("paper_id"), "error": "identifier_mismatch"}
                        )
                        continue
                    ids = p.setdefault("identifiers", {})
                    s2_pid = item["paperId"]
                    ids["semantic_scholar_id"] = ids.get("semantic_scholar_id") or s2_pid
                    meta = p.setdefault("source_metadata", {})
                    if not meta.get("author_s2_ids"):
                        meta["author_s2_ids"] = [a.get("authorId") for a in (item.get("authors") or [])]
                    if item.get("influentialCitationCount") is not None:
                        p["influential_citations"] = item["influentialCitationCount"]
                    if p.get("reference_count") is None and isinstance(item.get("referenceCount"), int):
                        p["reference_count"] = item["referenceCount"]
                    pdf = item.get("openAccessPdf") or {}
                    if not p.get("oa_url") and pdf.get("url"):
                        p["oa_url"] = pdf["url"]
                    _record_citation_obs(p, "semantic_scholar", item.get("citationCount"))
                    _attach_provenance(p, "semantic_scholar", s2_pid, item.get("url"), now)
                    audit["semantic_scholar"]["successes"] += 1
                    secondary_matches["semantic_scholar"] += 1
            else:
                audit["semantic_scholar"]["failures"].append(
                    {"entity_id": "batch", "error": f"HTTP {resp.status_code}"}
                )
        except (requests.RequestException, ValueError) as exc:
            audit["semantic_scholar"]["failures"].append(
                {"entity_id": "batch", "error": type(exc).__name__}
            )

    # The former researchProducts detail URL returns HTTP 405. OpenAIRE
    # discovery remains active; avoid repeated invalid detail requests.
    audit["openaire"]["status"] = "detail_endpoint_unsupported_http_405"

    # 5. arXiv enrichment for papers with arxiv_id not yet carrying arXiv provenance
    if fast_mode:
        audit["arxiv"]["status"] = DEFERRED_BACKGROUND_STATUS
        audit["datacite"]["status"] = DEFERRED_BACKGROUND_STATUS
        return {"providers": audit, "secondary_matches": secondary_matches}

    arx_targets = [
        p
        for p in papers
        if (p.get("identifiers") or {}).get("arxiv_id") and not _has_prov(p, "arxiv")
    ][:max_per_provider]
    for p in arx_targets:
        arx_id = str(p["identifiers"]["arxiv_id"]).strip().removeprefix("https://arxiv.org/abs/")
        audit["arxiv"]["attempts"] += 1
        resp, err = reliability_client().get(
            client,
            "arxiv",
            "https://export.arxiv.org/api/query",
            params={"id_list": arx_id},
            headers=headers,
            timeout=DEFAULT_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=1,
        )
        now = datetime.now(UTC).isoformat()
        if resp is not None and resp.ok and b"<entry>" in resp.content:
            _attach_provenance(p, "arxiv", arx_id, f"https://arxiv.org/abs/{arx_id}", now)
            audit["arxiv"]["successes"] += 1
            secondary_matches["arxiv"] += 1
        elif resp is None or not resp.ok:
            audit["arxiv"]["failures"].append(
                {
                    "entity_id": p["paper_id"],
                    "error": err
                    or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                }
            )

    # 6. DataCite enrichment only if DOI is actually registered in DataCite (404 = not a DataCite DOI, not an error)
    dc_targets = [
        p
        for p in papers
        if p.get("doi")
        and not _has_prov(p, "datacite")
        and (
            p["doi"].startswith("10.5281/")
            or p["doi"].startswith("10.48550/")
            or (p.get("identifiers") or {}).get("datacite_doi")
        )
    ][:max_per_provider]
    for p in dc_targets:
        doi = p["doi"].strip()
        audit["datacite"]["attempts"] += 1
        resp, err = reliability_client().get(
            client,
            "datacite",
            f"https://api.datacite.org/dois/{doi}",
            headers={"Accept": "application/json"},
            timeout=DEFAULT_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=1,
        )
        now = datetime.now(UTC).isoformat()
        if resp is not None and resp.ok:
            attrs = (_safe_json(resp).get("data") or {}).get("attributes") or {}
            views = attrs.get("viewsCount")
            downloads = attrs.get("downloadsCount")
            usage = p.setdefault("usage_metrics", {})
            if isinstance(views, int) and not isinstance(views, bool) and views >= 0:
                usage["views"] = views
                usage["provider"] = "datacite"
            if isinstance(downloads, int) and not isinstance(downloads, bool) and downloads >= 0:
                usage["downloads"] = downloads
                usage["provider"] = "datacite"
            _attach_provenance(p, "datacite", doi, f"https://doi.org/{doi}", now)
            audit["datacite"]["successes"] += 1
            secondary_matches["datacite"] += 1
        elif resp is None or (resp.status_code not in (200, 404)):
            audit["datacite"]["failures"].append(
                {
                    "entity_id": p["paper_id"],
                    "error": err
                    or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                }
            )

    return {"providers": audit, "secondary_matches": secondary_matches}
