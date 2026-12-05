"""Semantic Scholar and ORCID author enrichment with >budget queueing."""

from __future__ import annotations

from datetime import UTC, datetime
import os
import re
from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.resilient_http import reliability_client
from archipelago.scholarly.discovery.scholar_deeplink import generate_scholar_author_url
from archipelago.scholarly.intelligence.enrichment_http import (
    _ORCID_CACHE,
    _S2_AUTHOR_CACHE,
    AUTHOR_CACHE_TTL_SECONDS,
    DEFAULT_TIMEOUT_SECONDS,
)

ORCID_RE = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])")
BATCH_SIZE = 50
DEFAULT_AUTHOR_BATCHES = 4
DEFAULT_AUTHOR_PASS_BUDGET = BATCH_SIZE * DEFAULT_AUTHOR_BATCHES
MAX_ORCID_EMPLOYMENTS = 5
HTTP_TOO_MANY_REQUESTS = 429


def queue_entry(
    *,
    provider: str,
    author_id: str,
    name: str,
    orcid: str | None,
    status: str,
    reason: str,
    queued_at: str,
) -> dict[str, Any]:
    """Build a structured enrichment queue item for pending/rate-limited authors."""
    return {
        "entity_type": "author",
        "provider": provider,
        "author_id": author_id,
        "name": name,
        "orcid": orcid,
        "status": status,
        "reason": reason,
        "queued_at": queued_at,
    }


def _s2_author_obs(
    sid: str, fallback_name: str, item: dict[str, Any], observed_at: str
) -> dict[str, Any]:
    name = item.get("name") or fallback_name
    affs = [
        {"institution": aff, "years": []}
        for aff in (item.get("affiliations") or [])
        if isinstance(aff, str) and aff
    ]
    return {
        "id": f"s2:{sid}",
        "s2_author_id": sid,
        "name": name,
        "aliases": item.get("aliases") or [],
        "identity_status": "provider_linked",
        "identity_confidence": "high_provider_id",
        "enrichment_status": "AVAILABLE",
        "field_status": FieldStatus.VERIFIED.value,
        "provider": "semantic_scholar",
        "source_url": item.get("url") or f"https://www.semanticscholar.org/author/{sid}",
        "google_scholar_search_url": generate_scholar_author_url(name),
        "google_scholar_profile_url": None,
        "google_scholar_status": FieldStatus.PROVIDER_UNSUPPORTED.value,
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
        "affiliations": affs,
        "current_affiliations": affs,
        "topics": [],
    }


def enrich_s2_authors(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_authors: int | None = None,
    queue_out: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Fetch Semantic Scholar author metrics for all resolvable S2 IDs; queue >budget pending."""
    client = session or requests.Session()
    targets: dict[str, str] = {}
    for paper in papers:
        s2_ids = (paper.get("source_metadata") or {}).get("author_s2_ids") or []
        for idx, author in enumerate(paper.get("authors") or []):
            s2_id = s2_ids[idx] if idx < len(s2_ids) else None
            if isinstance(s2_id, str) and s2_id.isdigit() and s2_id not in targets:
                targets[s2_id] = author.get("name") or "Unknown"
    if not targets:
        return []

    budget = max_authors if max_authors is not None else DEFAULT_AUTHOR_PASS_BUDGET
    observations: list[dict[str, Any]] = []
    pending: list[str] = []
    for sid in targets:
        cached = _S2_AUTHOR_CACHE.get(sid)
        if cached is not None:
            observations.append(cached)
        else:
            pending.append(sid)

    observed_at = datetime.now(UTC).isoformat()
    to_fetch = pending[:budget]
    for sid in pending[budget:]:
        observations.append(
            {
                "id": f"s2:{sid}",
                "s2_author_id": sid,
                "name": targets[sid],
                "identity_status": "provider_linked",
                "enrichment_status": FieldStatus.ENRICHMENT_PENDING.value,
                "field_status": FieldStatus.ENRICHMENT_PENDING.value,
                "provider": "semantic_scholar",
                "retrieved_at": observed_at,
                "metrics": None,
                "error": "ENRICHMENT_PENDING",
            }
        )
        if queue_out is not None:
            queue_out.append(
                queue_entry(
                    provider="semantic_scholar",
                    author_id=sid,
                    name=targets[sid],
                    orcid=None,
                    status=FieldStatus.ENRICHMENT_PENDING.value,
                    reason="author_pass_budget_exceeded",
                    queued_at=observed_at,
                )
            )

    if to_fetch:
        headers: dict[str, str] = {"User-Agent": "Archipelago-Research/2.0"}
        if os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
            headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
        is_real = isinstance(client, requests.Session)
        ttl = AUTHOR_CACHE_TTL_SECONDS if is_real else 0.0
        rate_limited_from: int | None = None
        for idx, sid in enumerate(to_fetch):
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
                max_retries=1 if is_real else 0,
                use_circuit_breaker=is_real,
            )
            if resp is None or not getattr(resp, "ok", False):
                is_rl = bool(
                    (resp is not None and getattr(resp, "status_code", 0) == HTTP_TOO_MANY_REQUESTS)
                    or (err and "429" in err)
                )
                status = FieldStatus.RATE_LIMITED.value if is_rl else FieldStatus.FETCH_FAILED.value
                observations.append(
                    {
                        "id": f"s2:{sid}",
                        "s2_author_id": sid,
                        "name": targets[sid],
                        "identity_status": "provider_linked",
                        "enrichment_status": status,
                        "field_status": status,
                        "provider": "semantic_scholar",
                        "retrieved_at": observed_at,
                        "metrics": None,
                        "error": err
                        or (f"HTTP {resp.status_code}" if resp is not None else "unavailable"),
                    }
                )
                if queue_out is not None:
                    queue_out.append(
                        queue_entry(
                            provider="semantic_scholar",
                            author_id=sid,
                            name=targets[sid],
                            orcid=None,
                            status=status,
                            reason=err or "s2_author_fetch_failed",
                            queued_at=observed_at,
                        )
                    )
                if is_rl:
                    rate_limited_from = idx + 1
                    break
                continue
            obs = _s2_author_obs(sid, targets[sid], resp.json(), observed_at)
            _S2_AUTHOR_CACHE.set(sid, obs)
            observations.append(obs)
        if rate_limited_from is not None and queue_out is not None:
            for sid in to_fetch[rate_limited_from:]:
                queue_out.append(
                    queue_entry(
                        provider="semantic_scholar",
                        author_id=sid,
                        name=targets[sid],
                        orcid=None,
                        status=FieldStatus.ENRICHMENT_PENDING.value,
                        reason="rate_limited_deferred",
                        queued_at=observed_at,
                    )
                )
    return observations


def enrich_orcid_authors(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_authors: int | None = None,
    queue_out: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Fetch public ORCID person, works count, and affiliation records for all verified ORCIDs."""
    client = session or requests.Session()
    orcids: list[str] = []
    orcid_names: dict[str, str] = {}
    for paper in papers:
        for author in paper.get("authors") or []:
            raw = str(author.get("orcid") or "")
            match = ORCID_RE.search(raw)
            if match:
                oid = match.group(1)
                if oid not in orcids:
                    orcids.append(oid)
                    orcid_names[oid] = str(author.get("name") or oid)
    budget = max_authors if max_authors is not None else DEFAULT_AUTHOR_PASS_BUDGET
    out: dict[str, dict[str, Any]] = {}
    is_real = isinstance(client, requests.Session)
    ttl = AUTHOR_CACHE_TTL_SECONDS if is_real else 0.0
    now = datetime.now(UTC).isoformat()

    for idx, orcid_id in enumerate(orcids):
        if idx >= budget:
            if queue_out is not None:
                queue_out.append(
                    queue_entry(
                        provider="orcid",
                        author_id=orcid_id,
                        name=orcid_names.get(orcid_id, orcid_id),
                        orcid=orcid_id,
                        status=FieldStatus.ENRICHMENT_PENDING.value,
                        reason="orcid_pass_budget_exceeded",
                        queued_at=now,
                    )
                )
            continue
        cached = _ORCID_CACHE.get(orcid_id)
        if cached is not None:
            out[orcid_id] = cached
            continue
        resp, err = reliability_client().get(
            client,
            "orcid",
            f"https://pub.orcid.org/v3.0/{orcid_id}/record",
            headers={"Accept": "application/json", "User-Agent": "Archipelago-Research/2.0"},
            timeout=DEFAULT_TIMEOUT_SECONDS,
            ttl_seconds=ttl,
            max_retries=1 if is_real else 0,
            use_circuit_breaker=is_real,
        )
        if resp is not None and getattr(resp, "ok", False):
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
            for grp in emp_groups[:MAX_ORCID_EMPLOYMENTS]:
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
            _ORCID_CACHE.set(orcid_id, rec)
            out[orcid_id] = rec
        elif queue_out is not None:
            is_rl = bool(
                (resp is not None and getattr(resp, "status_code", 0) == HTTP_TOO_MANY_REQUESTS)
                or (err and "429" in err)
            )
            queue_out.append(
                queue_entry(
                    provider="orcid",
                    author_id=orcid_id,
                    name=orcid_names.get(orcid_id, orcid_id),
                    orcid=orcid_id,
                    status=(
                        FieldStatus.RATE_LIMITED.value if is_rl else FieldStatus.FETCH_FAILED.value
                    ),
                    reason=err or "orcid_fetch_failed",
                    queued_at=now,
                )
            )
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
                "field_status": FieldStatus.VERIFIED.value,
                "provider": "orcid",
                "source_url": rec.get("orcid_url") or f"https://orcid.org/{orcid_id}",
                "google_scholar_search_url": generate_scholar_author_url(name),
                "google_scholar_profile_url": None,
                "google_scholar_status": FieldStatus.PROVIDER_UNSUPPORTED.value,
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
