"""OpenAlex batched author enrichment, collision detection, and >200 retry continuation."""

from __future__ import annotations

from datetime import UTC, datetime
import re
from typing import Any

import requests

from archipelago.scholarly.contracts.field_status import FieldStatus
from archipelago.scholarly.discovery.scholar_deeplink import generate_scholar_author_url
from archipelago.scholarly.intelligence.enrichment_author_providers import (
    BATCH_SIZE,
    DEFAULT_AUTHOR_BATCHES,
    DEFAULT_AUTHOR_PASS_BUDGET,
    ORCID_RE,
    enrich_orcid_authors,
    enrich_s2_authors,
    orcid_author_observations,
    queue_entry,
)
from archipelago.scholarly.intelligence.enrichment_http import (
    _AUTHOR_CACHE,
    _get_json_with_retry,
)

AUTHOR_ID = re.compile(r"^(?:https://openalex\.org/)?(A\d+)$")
MAX_COUNTS_BY_YEAR = 10
MAX_AUTHOR_TOPICS = 10


def _author_observation_from_oa(
    author_id: str,
    fallback_name: str,
    fallback_orcid: str | None,
    data: dict[str, Any],
    observed_at: str,
) -> dict[str, Any]:
    stats = data.get("summary_stats") or {}
    counts = data.get("counts_by_year") or []
    years = [c.get("year") for c in counts if isinstance(c.get("year"), int)]
    affs: list[dict[str, Any]] = []
    current_affs: list[dict[str, Any]] = []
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
        "field_status": FieldStatus.VERIFIED.value,
        "provider": "openalex",
        "source_url": f"https://openalex.org/{author_id}",
        "google_scholar_search_url": generate_scholar_author_url(name),
        "google_scholar_profile_url": None,
        "google_scholar_status": FieldStatus.PROVIDER_UNSUPPORTED.value,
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
            )[:MAX_COUNTS_BY_YEAR],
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
        ][:MAX_AUTHOR_TOPICS],
    }


def enrich_authors(
    papers: list[dict[str, Any]],
    session: requests.Session | None = None,
    max_batches: int = DEFAULT_AUTHOR_BATCHES,
    queue_out: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Fetch OpenAlex metrics in 50-ID batches; queue >200 distinct authors as ENRICHMENT_PENDING."""
    client = session or requests.Session()
    observations: list[dict[str, Any]] = []
    targets: dict[str, tuple[str, str | None]] = {}
    for paper in papers:
        provider_ids = (paper.get("source_metadata") or {}).get("author_openalex_ids") or []
        for index, author in enumerate(paper.get("authors") or []):
            candidate = provider_ids[index] if index < len(provider_ids) else None
            match = AUTHOR_ID.fullmatch(candidate) if isinstance(candidate, str) else None
            if match and match.group(1) not in targets:
                targets[match.group(1)] = (author.get("name") or "Unknown", author.get("orcid"))

    pending_ids: list[str] = []
    for aid in targets:
        cached = _AUTHOR_CACHE.get(aid)
        if cached is not None:
            observations.append(cached)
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
                        "enrichment_status": FieldStatus.ENRICHMENT_PENDING.value,
                        "field_status": FieldStatus.ENRICHMENT_PENDING.value,
                        "metrics": None,
                        "provider": "openalex",
                        "retrieved_at": observed_at,
                        "error": "ENRICHMENT_PENDING",
                    }
                )
                if queue_out is not None:
                    queue_out.append(
                        queue_entry(
                            provider="openalex",
                            author_id=aid,
                            name=name,
                            orcid=orcid,
                            status=FieldStatus.ENRICHMENT_PENDING.value,
                            reason="author_batch_budget_exceeded",
                            queued_at=observed_at,
                        )
                    )
            continue
        batches_used += 1
        if len(chunk) == 1:
            data, err = _get_json_with_retry(
                client,
                f"https://api.openalex.org/authors/{chunk[0]}",
                params=None,
            )
            results_list: list[dict[str, Any]] | None = None
            if isinstance(data, dict):
                if isinstance(data.get("results"), list):
                    results_list = data["results"]
                elif data.get("id"):
                    results_list = [data]
        else:
            data, err = _get_json_with_retry(
                client,
                "https://api.openalex.org/authors",
                params={"filter": f"openalex_id:{'|'.join(chunk)}", "per-page": len(chunk)},
            )
            results_list = (
                data["results"]
                if isinstance(data, dict) and isinstance(data.get("results"), list)
                else None
            )

        if results_list is None:
            fail_status = err or FieldStatus.FETCH_FAILED.value
            for aid in chunk:
                name, orcid = targets[aid]
                observations.append(
                    {
                        "id": aid,
                        "name": name,
                        "orcid": orcid,
                        "identity_status": "provider_linked",
                        "enrichment_status": fail_status,
                        "field_status": fail_status,
                        "metrics": None,
                        "provider": "openalex",
                        "retrieved_at": observed_at,
                        "error": err or "author_lookup_unavailable",
                    }
                )
                if queue_out is not None:
                    queue_out.append(
                        queue_entry(
                            provider="openalex",
                            author_id=aid,
                            name=name,
                            orcid=orcid,
                            status=fail_status,
                            reason=err or "author_lookup_unavailable",
                            queued_at=observed_at,
                        )
                    )
            continue

        returned: dict[str, dict[str, Any]] = {
            str(item.get("id") or "").rsplit("/", 1)[-1]: item
            for item in results_list
            if isinstance(item, dict) and item.get("id")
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
                        "enrichment_status": FieldStatus.NOT_REPORTED.value,
                        "field_status": FieldStatus.NOT_REPORTED.value,
                        "metrics": None,
                        "provider": "openalex",
                        "retrieved_at": observed_at,
                        "error": "author_not_returned_in_batch",
                    }
                )
                continue
            obs = _author_observation_from_oa(aid, name, orcid, item, observed_at)
            _AUTHOR_CACHE.set(aid, obs)
            observations.append(obs)
    return observations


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


def apply_author_collision_statuses(
    author_obs: list[dict[str, Any]], collisions: list[str]
) -> None:
    """Tag colliding author observations with IDENTITY_AMBIGUOUS status."""
    if not collisions:
        return
    collision_set = set(collisions)
    for obs in author_obs:
        norm = " ".join(str(obs.get("name") or "").casefold().split())
        if norm in collision_set:
            obs["identity_review_status"] = "IDENTITY_REVIEW_REQUIRED"
            obs["field_status"] = FieldStatus.IDENTITY_AMBIGUOUS.value


def retry_enrichment_queue(
    run: dict[str, Any],
    session: requests.Session | None = None,
    max_items: int = DEFAULT_AUTHOR_PASS_BUDGET,
) -> dict[str, Any]:
    """Resume ENRICHMENT_PENDING / RATE_LIMITED authors from run['enrichment_queue']."""
    queue = list(run.get("enrichment_queue") or [])
    if not queue:
        return {"processed": 0, "resolved": 0, "remaining_pending": 0}
    to_process = queue[:max_items]
    untouched = queue[max_items:]

    oa_items = [
        item for item in to_process if item.get("provider") == "openalex" and item.get("author_id")
    ]
    s2_items = [
        item
        for item in to_process
        if item.get("provider") == "semantic_scholar" and item.get("author_id")
    ]
    orcid_items = [
        item for item in to_process if item.get("provider") == "orcid" and item.get("author_id")
    ]

    synthetic_papers: list[dict[str, Any]] = []
    if oa_items:
        synthetic_papers.append(
            {
                "authors": [
                    {"name": item.get("name") or "Queued Author", "orcid": item.get("orcid")}
                    for item in oa_items
                ],
                "source_metadata": {
                    "author_openalex_ids": [item["author_id"] for item in oa_items]
                },
            }
        )
    if s2_items:
        synthetic_papers.append(
            {
                "authors": [
                    {"name": item.get("name") or "Queued Author", "orcid": item.get("orcid")}
                    for item in s2_items
                ],
                "source_metadata": {"author_s2_ids": [item["author_id"] for item in s2_items]},
            }
        )
    if orcid_items:
        synthetic_papers.append(
            {
                "authors": [
                    {"name": item.get("name") or "Queued Author", "orcid": item["author_id"]}
                    for item in orcid_items
                ],
                "source_metadata": {},
            }
        )

    new_queue: list[dict[str, Any]] = []
    new_obs: list[dict[str, Any]] = []
    if oa_items:
        new_obs.extend(
            enrich_authors(
                synthetic_papers,
                session=session,
                max_batches=DEFAULT_AUTHOR_BATCHES,
                queue_out=new_queue,
            )
        )
    if s2_items:
        new_obs.extend(
            enrich_s2_authors(
                synthetic_papers, session=session, max_authors=max_items, queue_out=new_queue
            )
        )
    if orcid_items:
        omap = enrich_orcid_authors(
            synthetic_papers, session=session, max_authors=max_items, queue_out=new_queue
        )
        new_obs.extend(orcid_author_observations(omap))

    existing_obs = list(run.get("author_observations") or [])
    by_key = {(o.get("provider"), o.get("id")): o for o in existing_obs}
    resolved = 0
    for obs in new_obs:
        key = (obs.get("provider"), obs.get("id"))
        if obs.get("enrichment_status") == "AVAILABLE":
            resolved += 1
        by_key[key] = obs
    run["author_observations"] = list(by_key.values())
    run["enrichment_queue"] = new_queue + untouched
    return {
        "processed": len(to_process),
        "resolved": resolved,
        "remaining_pending": len(run["enrichment_queue"]),
    }


__all__ = [
    "AUTHOR_ID",
    "BATCH_SIZE",
    "DEFAULT_AUTHOR_BATCHES",
    "DEFAULT_AUTHOR_PASS_BUDGET",
    "ORCID_RE",
    "apply_author_collision_statuses",
    "detect_author_collisions",
    "enrich_authors",
    "enrich_orcid_authors",
    "enrich_s2_authors",
    "orcid_author_observations",
    "retry_enrichment_queue",
]
